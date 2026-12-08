"""Atomic ticket cancellation and simulated refund management service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, Optional, Sequence

from database.engine import DatabaseManager
from database.orm_models import BookingORM, CancellationORM, RefundORM
from database.repositories import (
    BookingRepository,
    CancellationRefundRepository,
    SeatRepository,
)
from domain.enums import (
    BookingStatus,
    NotificationType,
    PaymentStatus,
    RefundStatus,
    TicketStatus,
)
from domain.reservation import Cancellation
from notifications.notification_service import NotificationService
from services.exceptions import AuthorizationError, ConflictError, NotFoundError, ValidationError


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CancellationService:
    """Manages ticket cancellation preview, atomic cancellation, seat release, and refunds."""

    def __init__(self, db: DatabaseManager, notification_service: NotificationService) -> None:
        self.db = db
        self.notification_service = notification_service

    @staticmethod
    def _gen_cancel_code() -> str:
        return f"CNL-{uuid.uuid4().hex[:8].upper()}"

    @staticmethod
    def _gen_refund_ref() -> str:
        return f"RFD-{uuid.uuid4().hex[:10].upper()}"

    def preview_cancellation(
        self, booking_id: int, passenger_id: Optional[int] = None
    ) -> Dict[str, object]:
        """Compute cancellation charge and refund preview without mutating DB."""
        with self.db.session_scope() as session:
            booking = BookingRepository.get_by_id(session, booking_id)
            if not booking:
                raise NotFoundError("Booking not found.")
            if passenger_id is not None and booking.passenger_id != passenger_id:
                raise AuthorizationError("You are not authorized to access this booking.")
            if booking.status == BookingStatus.CANCELLED.value or booking.cancellation is not None:
                raise ConflictError("This ticket has already been cancelled.")
            if booking.status != BookingStatus.CONFIRMED.value or not booking.ticket:
                raise ValidationError("Only confirmed bookings can be cancelled.")

            now = _utc_now()
            hours_before = max(
                0.0, (booking.schedule.departure_datetime - now).total_seconds() / 3600.0
            )
            charge, refund_amt = Cancellation.calculate_charges(booking.total_fare, hours_before)
            return {
                "booking": booking,
                "ticket": booking.ticket,
                "hours_before_departure": round(hours_before, 1),
                "ticket_fare": booking.total_fare,
                "cancellation_charge": charge,
                "refund_amount": refund_amt,
            }

    def cancel_booking(
        self,
        *,
        booking_id: int,
        reason: str = "Passenger requested cancellation",
        passenger_id: Optional[int] = None,
        cancelled_by_user_id: Optional[int] = None,
        auto_process_refund: bool = False,
        simulate_failure: bool = False,
    ) -> CancellationORM:
        """
        Atomically cancel a confirmed booking, release the seat, and create a refund record.
        Prevents duplicate cancellations and never releases a seat if the transaction fails.
        """
        clean_reason = (reason or "Passenger requested cancellation").strip()[:255]

        with self.db.immediate_transaction() as session:
            booking: Optional[BookingORM] = BookingRepository.get_by_id(session, booking_id)
            if not booking:
                raise NotFoundError("Booking not found.")
            if passenger_id is not None and booking.passenger_id != passenger_id:
                raise AuthorizationError("You cannot cancel another passenger's ticket.")
            if booking.status == BookingStatus.CANCELLED.value or booking.cancellation is not None:
                raise ConflictError("Duplicate cancellation prevented: ticket is already cancelled.")
            if booking.status != BookingStatus.CONFIRMED.value or not booking.ticket:
                raise ValidationError("Only confirmed bookings are eligible for cancellation.")
            if booking.ticket.status == TicketStatus.CANCELLED.value:
                raise ConflictError("Ticket is already cancelled.")

            now = _utc_now()
            hours_before = max(
                0.0, (booking.schedule.departure_datetime - now).total_seconds() / 3600.0
            )
            charge, refund_amt = Cancellation.calculate_charges(booking.total_fare, hours_before)

            booking.status = BookingStatus.CANCELLED.value
            booking.ticket.status = TicketStatus.CANCELLED.value

            cancellation = CancellationORM(
                cancellation_code=self._gen_cancel_code(),
                booking_id=booking.id,
                ticket_id=booking.ticket.id,
                reason=clean_reason,
                cancellation_charge=charge,
                refund_amount=refund_amt,
                cancelled_by_user_id=cancelled_by_user_id,
                cancelled_at=now,
            )
            session.add(cancellation)
            session.flush()

            if simulate_failure:
                raise ValidationError("Simulated cancellation failure triggered rollback.")

            released = SeatRepository.release_seat(session, booking.ticket.seat_id)
            if not released:
                raise ConflictError("Unable to release seat inventory; cancellation rolled back.")

            refund_status = (
                RefundStatus.PROCESSED.value if auto_process_refund else RefundStatus.PENDING.value
            )
            refund = RefundORM(
                refund_reference=self._gen_refund_ref(),
                cancellation_id=cancellation.id,
                booking_id=booking.id,
                amount=refund_amt,
                status=refund_status,
                processed_at=now if auto_process_refund else None,
                notes="Auto-processed simulated refund" if auto_process_refund else "Queued for refund processing",
            )
            session.add(refund)

            if booking.payment and auto_process_refund:
                booking.payment.status = PaymentStatus.REFUNDED.value

            self.notification_service.create_in_session(
                session,
                notification_type=NotificationType.TICKET_CANCELLED,
                title=f"Ticket Cancelled · {booking.ticket.pnr_number}",
                message=(
                    f"Booking {booking.booking_code} has been cancelled. "
                    f"Cancellation fee: ₹{charge:.2f}. Refund of ₹{refund_amt:.2f} ({refund_status})."
                ),
                passenger_id=booking.passenger_id,
                user_id=booking.passenger.user_id if booking.passenger else None,
                recipient_contact=booking.passenger.email if booking.passenger else booking.contact_mobile,
            )
            cancel_id = cancellation.id

        with self.db.session_scope() as read_session:
            items = CancellationRefundRepository.list_cancellations(read_session)
            for item in items:
                if item.id == cancel_id:
                    return item
            raise NotFoundError("Cancellation record not found after commit.")

    def list_cancellations(self, refund_status: str = "") -> Sequence[CancellationORM]:
        with self.db.session_scope() as session:
            return CancellationRefundRepository.list_cancellations(session, status=refund_status)

    def update_refund_status(
        self, refund_id: int, target_status: str, notes: str = ""
    ) -> RefundORM:
        normalized = target_status.upper().strip()
        if normalized not in (RefundStatus.PROCESSED.value, RefundStatus.FAILED.value):
            raise ValidationError("Refund status can only be updated to PROCESSED or FAILED.")

        with self.db.immediate_transaction() as session:
            refund = session.get(RefundORM, refund_id)
            if not refund:
                raise NotFoundError("Refund record not found.")
            if refund.status == RefundStatus.PROCESSED.value:
                raise ConflictError("Duplicate refund prevented: this refund is already processed.")

            refund.status = normalized
            refund.processed_at = _utc_now() if normalized == RefundStatus.PROCESSED.value else None
            refund.notes = (notes or f"Marked {normalized} by administrator").strip()[:255]

            booking = BookingRepository.get_by_id(session, refund.booking_id)
            if booking and booking.payment and normalized == RefundStatus.PROCESSED.value:
                booking.payment.status = PaymentStatus.REFUNDED.value

            if booking:
                self.notification_service.create_in_session(
                    session,
                    notification_type=NotificationType.REFUND_UPDATE,
                    title=f"Refund {normalized.title()} · {refund.refund_reference}",
                    message=(
                        f"Your refund of ₹{refund.amount:.2f} for booking {booking.booking_code} "
                        f"is now {normalized}. {refund.notes}"
                    ),
                    passenger_id=booking.passenger_id,
                    user_id=booking.passenger.user_id if booking.passenger else None,
                    recipient_contact=booking.passenger.email if booking.passenger else booking.contact_mobile,
                )
            session.flush()
            return refund
