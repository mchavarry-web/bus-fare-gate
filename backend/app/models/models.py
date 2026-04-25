"""SQLAlchemy ORM models — the full fleet data model.

Hierarchy:
  Organization → Routes, Buses, Drivers, Users, Stops
  Route → Stops (ordered), Fares (per zone)
  Bus → Device (tablet) → Shifts → Transactions → PassengerEvents
  Shift = a driver driving a bus on a route for a period of time
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class UserRole(str, enum.Enum):
    SUPERADMIN = "superadmin"      # SaaS operator
    OWNER = "owner"                # Fleet owner
    DISPATCHER = "dispatcher"      # Operations
    DRIVER = "driver"              # Driver
    AUDITOR = "auditor"            # Read-only finance
    PASSENGER = "PASSENGER"        # End user (wallet portal)

    # Ensure SQLAlchemy uses the .value not the .name for PG enum
    @classmethod
    def _missing_(cls, value):
        for member in cls:
            if member.value == value or member.name == value:
                return member
        return None


class FareMode(str, enum.Enum):
    FLAT_RATE = "FLAT_RATE"
    ZONE_BASED = "ZONE_BASED"
    DISTANCE_BASED = "DISTANCE_BASED"
    MANUAL = "MANUAL"


class PaymentMethod(str, enum.Enum):
    NFC_CARD = "NFC_CARD"
    CASH_COIN = "CASH_COIN"
    CASH_BILL = "CASH_BILL"
    QR_CODE = "QR_CODE"


class DeviceStatus(str, enum.Enum):
    PROVISIONED = "provisioned"
    ACTIVE = "active"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"
    DECOMMISSIONED = "decommissioned"


class ShiftStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class BusStatus(str, enum.Enum):
    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    OUT_OF_SERVICE = "out_of_service"
    RETIRED = "retired"


# ----- Org / Users ---------------------------------------------------------


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="PEN")
    country: Mapped[str] = mapped_column(String(2), default="PE")
    timezone: Mapped[str] = mapped_column(String(64), default="America/Lima")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    users: Mapped[list[User]] = relationship(back_populates="organization", cascade="all, delete")
    buses: Mapped[list[Bus]] = relationship(back_populates="organization", cascade="all, delete")
    routes: Mapped[list[Route]] = relationship(back_populates="organization", cascade="all, delete")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), default=UserRole.DISPATCHER)
    phone: Mapped[str | None] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    organization: Mapped[Organization] = relationship(back_populates="users")
    driver_profile: Mapped[Driver | None] = relationship(back_populates="user", uselist=False)


class Driver(Base):
    __tablename__ = "drivers"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    full_name: Mapped[str] = mapped_column(String(200))
    license_number: Mapped[str] = mapped_column(String(64), index=True)
    license_expiry: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone: Mapped[str | None] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User | None] = relationship(back_populates="driver_profile")
    shifts: Mapped[list[Shift]] = relationship(back_populates="driver")


# ----- Fleet ---------------------------------------------------------------


class Bus(Base):
    __tablename__ = "buses"
    __table_args__ = (UniqueConstraint("org_id", "plate", name="uq_bus_plate_per_org"),)

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    plate: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    fleet_number: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(100))
    year: Mapped[int | None] = mapped_column(Integer)
    capacity: Mapped[int] = mapped_column(Integer, default=40)
    odometer_km: Mapped[float] = mapped_column(Float, default=0)
    fuel_type: Mapped[str] = mapped_column(String(16), default="diesel")  # diesel/gas/electric
    fuel_efficiency_km_l: Mapped[float | None] = mapped_column(Float)
    status: Mapped[BusStatus] = mapped_column(Enum(BusStatus), default=BusStatus.ACTIVE)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    organization: Mapped[Organization] = relationship(back_populates="buses")
    device: Mapped[Device | None] = relationship(back_populates="bus", uselist=False)
    shifts: Mapped[list[Shift]] = relationship(back_populates="bus")
    maintenance: Mapped[list[MaintenanceRecord]] = relationship(back_populates="bus")


class Device(Base):
    """Android tablet installed on a bus."""

    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    bus_id: Mapped[str | None] = mapped_column(ForeignKey("buses.id", ondelete="SET NULL"))
    serial_number: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    device_token: Mapped[str] = mapped_column(String(128), unique=True, index=True)  # API auth
    android_version: Mapped[str | None] = mapped_column(String(32))
    app_version: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[DeviceStatus] = mapped_column(Enum(DeviceStatus), default=DeviceStatus.PROVISIONED)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_battery_pct: Mapped[int | None] = mapped_column(Integer)
    last_location_lat: Mapped[float | None] = mapped_column(Float)
    last_location_lng: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    bus: Mapped[Bus | None] = relationship(back_populates="device")


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    bus_id: Mapped[str] = mapped_column(ForeignKey("buses.id", ondelete="CASCADE"))
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    odometer_km: Mapped[float] = mapped_column(Float)
    category: Mapped[str] = mapped_column(String(64))  # oil, tires, brakes, inspection
    description: Mapped[str] = mapped_column(Text)
    cost_cents: Mapped[int] = mapped_column(Integer, default=0)
    next_due_km: Mapped[float | None] = mapped_column(Float)
    next_due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    bus: Mapped[Bus] = relationship(back_populates="maintenance")


# ----- Routes / Stops / Fares ----------------------------------------------


class Route(Base):
    __tablename__ = "routes"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    fare_mode: Mapped[FareMode] = mapped_column(Enum(FareMode), default=FareMode.FLAT_RATE)
    flat_rate_cents: Mapped[int] = mapped_column(Integer, default=150)
    distance_km: Mapped[float | None] = mapped_column(Float)
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    fuel_per_trip_gallons: Mapped[float | None] = mapped_column(Float)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    organization: Mapped[Organization] = relationship(back_populates="routes")
    stops: Mapped[list[Stop]] = relationship(
        back_populates="route", cascade="all, delete", order_by="Stop.sequence"
    )
    fare_rules: Mapped[list[FareRule]] = relationship(back_populates="route", cascade="all, delete")
    shifts: Mapped[list[Shift]] = relationship(back_populates="route")


class Stop(Base):
    __tablename__ = "stops"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    route_id: Mapped[str] = mapped_column(ForeignKey("routes.id", ondelete="CASCADE"))
    sequence: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(200))
    zone_code: Mapped[str | None] = mapped_column(String(32))
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    scheduled_minute_offset: Mapped[int | None] = mapped_column(Integer)

    route: Mapped[Route] = relationship(back_populates="stops")


class FareRule(Base):
    """Zone-pair or distance-based fare overrides for a route."""

    __tablename__ = "fare_rules"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    route_id: Mapped[str] = mapped_column(ForeignKey("routes.id", ondelete="CASCADE"))
    zone_from: Mapped[str | None] = mapped_column(String(32))
    zone_to: Mapped[str | None] = mapped_column(String(32))
    min_distance_km: Mapped[float | None] = mapped_column(Float)
    max_distance_km: Mapped[float | None] = mapped_column(Float)
    fare_cents: Mapped[int] = mapped_column(Integer)

    route: Mapped[Route] = relationship(back_populates="fare_rules")


# ----- Shifts / Transactions ----------------------------------------------


class Shift(Base):
    __tablename__ = "shifts"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    bus_id: Mapped[str] = mapped_column(ForeignKey("buses.id", ondelete="CASCADE"))
    driver_id: Mapped[str | None] = mapped_column(ForeignKey("drivers.id", ondelete="SET NULL"))
    route_id: Mapped[str | None] = mapped_column(ForeignKey("routes.id", ondelete="SET NULL"))
    status: Mapped[ShiftStatus] = mapped_column(Enum(ShiftStatus), default=ShiftStatus.SCHEDULED)
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_odometer_km: Mapped[float | None] = mapped_column(Float)
    end_odometer_km: Mapped[float | None] = mapped_column(Float)
    passenger_total: Mapped[int] = mapped_column(Integer, default=0)
    revenue_cents: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)

    bus: Mapped[Bus] = relationship(back_populates="shifts")
    driver: Mapped[Driver | None] = relationship(back_populates="shifts")
    route: Mapped[Route | None] = relationship(back_populates="shifts")
    transactions: Mapped[list[Transaction]] = relationship(back_populates="shift")

    @property
    def km_driven(self) -> float | None:
        if self.start_odometer_km is not None and self.end_odometer_km is not None:
            return max(0.0, self.end_odometer_km - self.start_odometer_km)
        return None


class Transaction(Base):
    """Single fare payment — uploaded from tablet."""

    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # UUID from device
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    bus_id: Mapped[str | None] = mapped_column(ForeignKey("buses.id", ondelete="SET NULL"), index=True)
    shift_id: Mapped[str | None] = mapped_column(ForeignKey("shifts.id", ondelete="SET NULL"), index=True)
    route_id: Mapped[str | None] = mapped_column(ForeignKey("routes.id", ondelete="SET NULL"))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fare_amount_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="PEN")
    payment_method: Mapped[PaymentMethod] = mapped_column(Enum(PaymentMethod))
    fare_mode: Mapped[FareMode] = mapped_column(Enum(FareMode))
    zone_from: Mapped[str | None] = mapped_column(String(32))
    zone_to: Mapped[str | None] = mapped_column(String(32))
    nfc_card_id: Mapped[str | None] = mapped_column(String(64), index=True)
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    shift: Mapped[Shift | None] = relationship(back_populates="transactions")


class PassengerEvent(Base):
    """Boarding/alighting events from GPS + gate logic."""

    __tablename__ = "passenger_events"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    shift_id: Mapped[str] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    stop_id: Mapped[str | None] = mapped_column(ForeignKey("stops.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(16))  # boarding, alighting
    count: Mapped[int] = mapped_column(Integer, default=1)
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)


class TelemetryPoint(Base):
    """GPS breadcrumbs during a shift — for km verification + route heatmaps."""

    __tablename__ = "telemetry_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shift_id: Mapped[str] = mapped_column(ForeignKey("shifts.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    speed_kmh: Mapped[float | None] = mapped_column(Float)
    heading_deg: Mapped[float | None] = mapped_column(Float)
    odometer_km: Mapped[float | None] = mapped_column(Float)


class DeviceHeartbeat(Base):
    __tablename__ = "device_heartbeats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    battery_pct: Mapped[int | None] = mapped_column(Integer)
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    app_version: Mapped[str | None] = mapped_column(String(32))
    extra: Mapped[dict | None] = mapped_column(JSONB)


# ----- Schedule / Planning ------------------------------------------------


class ScheduleAssignment(Base):
    """Planned bus + driver + route assignment — generates Shifts."""

    __tablename__ = "schedule_assignments"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    route_id: Mapped[str] = mapped_column(ForeignKey("routes.id", ondelete="CASCADE"))
    bus_id: Mapped[str] = mapped_column(ForeignKey("buses.id", ondelete="CASCADE"))
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id", ondelete="CASCADE"))
    day_of_week: Mapped[int | None] = mapped_column(Integer)  # 0=Mon, 6=Sun; null = one-off
    start_time: Mapped[str | None] = mapped_column(String(8))  # "06:30"
    end_time: Mapped[str | None] = mapped_column(String(8))
    specific_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class FuelLog(Base):
    __tablename__ = "fuel_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    bus_id: Mapped[str] = mapped_column(ForeignKey("buses.id", ondelete="CASCADE"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    liters: Mapped[float] = mapped_column(Float)
    price_per_liter_cents: Mapped[int] = mapped_column(Integer)
    total_cost_cents: Mapped[int] = mapped_column(Integer)
    odometer_km: Mapped[float] = mapped_column(Float)
    station_name: Mapped[str | None] = mapped_column(String(200))


# ----- Wallets -------------------------------------------------------------


class WalletType(str, enum.Enum):
    USER = "user"
    COMPANY = "company"


class WalletTxType(str, enum.Enum):
    TOPUP_MANUAL = "topup_manual"
    TOPUP_STRIPE = "topup_stripe"
    FARE_PAYMENT = "fare_payment"
    SETTLEMENT = "settlement"


class Wallet(Base):
    __tablename__ = "wallets"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    wallet_type: Mapped[WalletType] = mapped_column(Enum(WalletType))
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    label: Mapped[str] = mapped_column(String(200))
    balance_cents: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="PEN")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    transactions: Mapped[list["WalletTransaction"]] = relationship(back_populates="wallet", cascade="all, delete")


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=_uuid)
    wallet_id: Mapped[str] = mapped_column(ForeignKey("wallets.id", ondelete="CASCADE"), index=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    tx_type: Mapped[WalletTxType] = mapped_column(Enum(WalletTxType))
    amount_cents: Mapped[int] = mapped_column(Integer)
    balance_after_cents: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(String(500))
    reference_id: Mapped[str | None] = mapped_column(String(128))
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    wallet: Mapped["Wallet"] = relationship(back_populates="transactions")
