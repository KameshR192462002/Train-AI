"""Domain enums for RailReserve AI."""

from enum import Enum


class UserRole(str, Enum):
    PASSENGER = "PASSENGER"
    ADMIN = "ADMIN"


class AccountStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class TravelClass(str, Enum):
    SLEEPER = "Sleeper"
    AC_3_TIER = "AC 3 Tier"
    AC_2_TIER = "AC 2 Tier"
    AC_FIRST_CLASS = "AC First Class"
    CHAIR_CAR = "Chair Car"

    @property
    def code(self) -> str:
        mapping = {
            TravelClass.SLEEPER: "SL",
            TravelClass.AC_3_TIER: "3A",
            TravelClass.AC_2_TIER: "2A",
            TravelClass.AC_FIRST_CLASS: "1A",
            TravelClass.CHAIR_CAR: "CC",
        }
        return mapping[self]

    @property
    def default_multiplier(self) -> float:
        mapping = {
            TravelClass.SLEEPER: 1.0,
            TravelClass.AC_3_TIER: 2.1,
            TravelClass.AC_2_TIER: 3.0,
            TravelClass.AC_FIRST_CLASS: 4.6,
            TravelClass.CHAIR_CAR: 1.6,
        }
        return mapping[self]


class TrainStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    MAINTENANCE = "MAINTENANCE"


class ScheduleStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    DELAYED = "DELAYED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class SeatStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    BOOKED = "BOOKED"
    BLOCKED = "BLOCKED"


class BookingStatus(str, Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class TicketStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class PaymentStatus(str, Enum):
    PENDING = "PENDING"
    PAID = "PAID"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class RefundStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class NotificationType(str, Enum):
    REGISTRATION = "REGISTRATION"
    BOOKING_CONFIRMED = "BOOKING_CONFIRMED"
    TICKET_CANCELLED = "TICKET_CANCELLED"
    REFUND_UPDATE = "REFUND_UPDATE"
    JOURNEY_REMINDER = "JOURNEY_REMINDER"
    TRAIN_DELAY = "TRAIN_DELAY"
    SCHEDULE_CHANGE = "SCHEDULE_CHANGE"
    SYSTEM_ALERT = "SYSTEM_ALERT"


class DeliveryStatus(str, Enum):
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    MOCKED = "MOCKED"
    FAILED = "FAILED"
