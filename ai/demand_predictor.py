"""AI & Analytics layer: Scikit-learn + Pandas demand prediction & advisory scheduling."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sqlalchemy import select

from database.engine import DatabaseManager
from database.orm_models import BookingORM, DemandPredictionORM, ScheduleORM
from domain.analytics import ScheduleRecommendation


@dataclass
class DemandForecastReport:
    model_mode: str  # "SCIKIT_LEARN_RF" or "BASELINE_MOVING_AVERAGE"
    data_source_label: str
    actual_booking_count: int
    sample_booking_count: int
    training_observations: int
    evaluation_metrics: Dict[str, Any]
    route_predictions: List[Dict[str, Any]]
    high_demand_routes: List[Dict[str, Any]]
    low_demand_routes: List[Dict[str, Any]]
    trend_series: Dict[str, List[Any]]
    recommendations: List[ScheduleRecommendation]


class DemandPredictor:
    """
    Practical AI-assisted passenger demand forecaster and advisory scheduler.

    - Strictly separates actual user bookings from generated sample history.
    - Uses RandomForestRegressor (Scikit-learn) when sufficient route/class observations exist,
      with real out-of-sample MAE / RMSE / R² metrics.
    - Falls back transparently to a day-of-week & route baseline when training data is sparse.
    - Advisory only: never modifies real train schedules automatically.
    """

    MIN_ML_OBSERVATIONS = 20

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _load_booking_dataframe(self) -> tuple[pd.DataFrame, int, int]:
        with self.db.session_scope() as session:
            bookings = session.scalars(select(BookingORM)).all()
            schedules = session.scalars(select(ScheduleORM)).all()

            records = []
            actual_cnt = 0
            sample_cnt = 0
            for b in bookings:
                if b.status == "FAILED":
                    continue
                if b.is_sample_data:
                    sample_cnt += 1
                else:
                    actual_cnt += 1
                sched = b.schedule
                train = sched.train
                src = train.source_station.code
                dst = train.destination_station.code
                jdate = sched.journey_date
                records.append(
                    {
                        "route": f"{src}->{dst}",
                        "source_code": src,
                        "destination_code": dst,
                        "journey_date": jdate,
                        "day_of_week": jdate.weekday(),
                        "day_name": jdate.strftime("%A"),
                        "is_weekend": int(jdate.weekday() >= 4),  # Fri-Sun travel surge
                        "travel_class": b.travel_class,
                        "is_sample": b.is_sample_data,
                        "booked": 1,
                    }
                )

            sched_rows = []
            for s in schedules:
                train = s.train
                src = train.source_station.code
                dst = train.destination_station.code
                cap_by_class: Dict[str, int] = {}
                for seat in s.seats:
                    cap_by_class[seat.travel_class] = cap_by_class.get(seat.travel_class, 0) + 1
                for tclass, cap in cap_by_class.items():
                    sched_rows.append(
                        {
                            "schedule_id": s.id,
                            "train_number": train.train_number,
                            "train_name": train.train_name,
                            "route": f"{src}->{dst}",
                            "source_code": src,
                            "destination_code": dst,
                            "source_name": train.source_station.city,
                            "destination_name": train.destination_station.city,
                            "journey_date": s.journey_date,
                            "day_of_week": s.journey_date.weekday(),
                            "day_name": s.journey_date.strftime("%A"),
                            "is_weekend": int(s.journey_date.weekday() >= 4),
                            "travel_class": tclass,
                            "capacity": cap,
                        }
                    )

        df_bookings = pd.DataFrame(records)
        df_schedules = pd.DataFrame(sched_rows)
        # Attach schedule capacity table as attrs so callers use one load
        df_bookings.attrs["schedules_df"] = df_schedules
        return df_bookings, actual_cnt, sample_cnt

    def generate_forecast_and_recommendations(
        self, horizon_days: int = 7, persist_predictions: bool = False
    ) -> DemandForecastReport:
        df_raw, actual_cnt, sample_cnt = self._load_booking_dataframe()
        df_schedules: pd.DataFrame = df_raw.attrs.get("schedules_df", pd.DataFrame())

        if actual_cnt > 0 and sample_cnt > 0:
            data_source_label = "Actual Historical + Generated Sample Data"
        elif actual_cnt > 0:
            data_source_label = "Actual Historical Bookings Only"
        elif sample_cnt > 0:
            data_source_label = "Generated Sample Historical Data Only"
        else:
            data_source_label = "Insufficient Data (Zero Bookings)"

        if df_raw.empty or df_schedules.empty:
            return DemandForecastReport(
                model_mode="BASELINE_MOVING_AVERAGE",
                data_source_label=data_source_label,
                actual_booking_count=actual_cnt,
                sample_booking_count=sample_cnt,
                training_observations=0,
                evaluation_metrics={
                    "available": False,
                    "reason": "No historical booking observations available for training.",
                },
                route_predictions=[],
                high_demand_routes=[],
                low_demand_routes=[],
                trend_series={"labels": [], "historical": [], "predicted": []},
                recommendations=[],
            )

        grouped = (
            df_raw.groupby(
                ["route", "source_code", "destination_code", "journey_date", "day_of_week", "is_weekend", "travel_class"],
                as_index=False,
            )["booked"]
            .sum()
            .rename(columns={"booked": "demand"})
        )
        n_obs = len(grouped)

        feature_cols = ["route", "travel_class", "day_of_week", "is_weekend"]
        eval_metrics: Dict[str, Any] = {"available": False}
        model_mode = "BASELINE_MOVING_AVERAGE"
        pipeline: Pipeline | None = None

        if n_obs >= self.MIN_ML_OBSERVATIONS and grouped["demand"].nunique() > 1:
            X = grouped[feature_cols]
            y = grouped["demand"].astype(float)
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.25, random_state=42
            )
            preprocessor = ColumnTransformer(
                transformers=[
                    ("cat", OneHotEncoder(handle_unknown="ignore"), ["route", "travel_class"]),
                    ("num", "passthrough", ["day_of_week", "is_weekend"]),
                ]
            )
            pipeline = Pipeline(
                steps=[
                    ("prep", preprocessor),
                    (
                        "regressor",
                        RandomForestRegressor(n_estimators=80, max_depth=8, random_state=42),
                    ),
                ]
            )
            pipeline.fit(X_train, y_train)
            preds_test = pipeline.predict(X_test)
            mae = float(mean_absolute_error(y_test, preds_test))
            rmse = float(np.sqrt(np.mean((y_test - preds_test) ** 2)))
            r2 = float(r2_score(y_test, preds_test)) if len(y_test) >= 2 and y_test.nunique() > 1 else 0.0
            # Refit on all observations for forward prediction
            pipeline.fit(X, y)
            model_mode = "SCIKIT_LEARN_RF"
            eval_metrics = {
                "available": True,
                "algorithm": "RandomForestRegressor",
                "train_size": int(len(X_train)),
                "test_size": int(len(X_test)),
                "mae": round(mae, 2),
                "rmse": round(rmse, 2),
                "r2": round(r2, 3),
            }
        else:
            eval_metrics = {
                "available": False,
                "reason": (
                    f"Only {n_obs} route-date-class observations available "
                    f"(minimum {self.MIN_ML_OBSERVATIONS} required for ML split). "
                    "Using transparent route & weekday average baseline."
                ),
            }

        # Predict for upcoming schedules within horizon_days
        today = date.today()
        horizon_end = today + timedelta(days=horizon_days)
        upcoming = df_schedules[
            (df_schedules["journey_date"] >= today) & (df_schedules["journey_date"] <= horizon_end)
        ].copy()

        if upcoming.empty:
            upcoming = df_schedules.head(20).copy()

        if pipeline is not None:
            upcoming["predicted_demand"] = np.clip(
                pipeline.predict(upcoming[feature_cols]), 0.0, None
            )
            confidence = "ML_RANDOM_FOREST"
        else:
            # Transparent baseline: route+class average * weekend factor
            route_cls_avg = grouped.groupby(["route", "travel_class"])["demand"].mean().to_dict()
            global_avg = float(grouped["demand"].mean())
            preds = []
            for _, row in upcoming.iterrows():
                base = route_cls_avg.get((row["route"], row["travel_class"]), global_avg)
                if row["is_weekend"]:
                    base *= 1.15
                preds.append(round(float(base), 2))
            upcoming["predicted_demand"] = preds
            confidence = "BASELINE_MOVING_AVERAGE"

        upcoming["predicted_demand"] = upcoming["predicted_demand"].round(1)
        upcoming["occupancy_pct"] = (
            (upcoming["predicted_demand"] / upcoming["capacity"].replace(0, 1)) * 100.0
        ).clip(0, 150).round(1)

        route_predictions: List[Dict[str, Any]] = []
        recommendations: List[ScheduleRecommendation] = []

        for _, row in upcoming.sort_values("occupancy_pct", ascending=False).iterrows():
            occ = float(row["occupancy_pct"])
            pred_val = float(row["predicted_demand"])
            cap = int(row["capacity"])
            route_lbl = f"{row['source_name']} ({row['source_code']}) to {row['destination_name']} ({row['destination_code']})"
            rec_item = {
                "route": row["route"],
                "route_label": route_lbl,
                "train_number": row["train_number"],
                "journey_date": row["journey_date"].isoformat(),
                "day_name": row["day_name"],
                "travel_class": row["travel_class"],
                "predicted_demand": pred_val,
                "capacity": cap,
                "occupancy_pct": occ,
                "confidence": confidence,
            }
            route_predictions.append(rec_item)

            if occ >= 75.0:
                advisory = (
                    f"High passenger demand predicted for {route_lbl} on {row['day_name']} "
                    f"({row['journey_date'].isoformat()}) in {row['travel_class']} "
                    f"(~{pred_val:.0f} projected bookings vs {cap} seats). "
                    "Consider reviewing available capacity."
                )
                recommendations.append(
                    ScheduleRecommendation(
                        route_label=route_lbl,
                        day_of_week=row["day_name"],
                        travel_class=row["travel_class"],
                        predicted_demand=pred_val,
                        current_capacity=cap,
                        occupancy_pct=occ,
                        priority="HIGH",
                        advisory_message=advisory,
                        is_advisory_only=True,
                    )
                )
            elif occ <= 25.0:
                advisory = (
                    f"Low demand forecast for {route_lbl} on {row['day_name']} "
                    f"({row['journey_date'].isoformat()}) in {row['travel_class']} "
                    f"({occ:.1f}% projected occupancy). Review off-peak coach allocation."
                )
                recommendations.append(
                    ScheduleRecommendation(
                        route_label=route_lbl,
                        day_of_week=row["day_name"],
                        travel_class=row["travel_class"],
                        predicted_demand=pred_val,
                        current_capacity=cap,
                        occupancy_pct=occ,
                        priority="LOW",
                        advisory_message=advisory,
                        is_advisory_only=True,
                    )
                )

        # Deduplicate top route insights
        high_routes = [r for r in route_predictions if r["occupancy_pct"] >= 65.0][:6]
        low_routes = sorted(route_predictions, key=lambda r: r["occupancy_pct"])[:6]

        # Build date trend series comparing historical avg vs upcoming forecast
        date_forecast = (
            upcoming.groupby("journey_date", as_index=False)["predicted_demand"]
            .sum()
            .sort_values("journey_date")
        )
        hist_by_day = (
            grouped.groupby("journey_date", as_index=False)["demand"]
            .sum()
            .sort_values("journey_date")
            .tail(7)
        )
        trend_labels = [d.isoformat() for d in hist_by_day["journey_date"]] + [
            d.isoformat() for d in date_forecast["journey_date"]
        ]
        hist_vals = [float(v) for v in hist_by_day["demand"]] + [None] * len(date_forecast)
        pred_vals = [None] * len(hist_by_day) + [round(float(v), 1) for v in date_forecast["predicted_demand"]]

        if persist_predictions and route_predictions:
            with self.db.session_scope() as session:
                for rp in route_predictions[:12]:
                    src_c, dst_c = rp["route"].split("->")
                    session.add(
                        DemandPredictionORM(
                            source_code=src_c,
                            destination_code=dst_c,
                            target_date=date.fromisoformat(rp["journey_date"]),
                            travel_class=rp["travel_class"],
                            predicted_bookings=rp["predicted_demand"],
                            confidence_level=confidence,
                            data_source_label=data_source_label,
                            recommendation_text=f"Projected {rp['occupancy_pct']}% occupancy for {rp['train_number']}",
                        )
                    )

        return DemandForecastReport(
            model_mode=model_mode,
            data_source_label=data_source_label,
            actual_booking_count=actual_cnt,
            sample_booking_count=sample_cnt,
            training_observations=n_obs,
            evaluation_metrics=eval_metrics,
            route_predictions=route_predictions[:25],
            high_demand_routes=high_routes,
            low_demand_routes=low_routes,
            trend_series={
                "labels": trend_labels,
                "historical": hist_vals,
                "predicted": pred_vals,
            },
            recommendations=recommendations[:10],
        )
