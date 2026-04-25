"""Pydantic schemas for API request/response serialization."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


# ----- Auth ----------------------------------------------------------------


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "dispatcher"
    phone: str | None = None


class UserOut(BaseModel):
    id: str
    org_id: str
    email: str
    full_name: str
    role: str
    phone: str | None
    active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Organization -------------------------------------------------------


class OrgCreate(BaseModel):
    name: str
    currency: str = "PEN"
    country: str = "PE"
    timezone: str = "America/Lima"


class OrgOut(BaseModel):
    id: str
    name: str
    currency: str
    country: str
    timezone: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Bus -----------------------------------------------------------------


class BusCreate(BaseModel):
    plate: str
    fleet_number: str | None = None
    model: str | None = None
    year: int | None = None
    capacity: int = 40
    fuel_type: str = "diesel"
    fuel_efficiency_km_l: float | None = None
    notes: str | None = None


class BusUpdate(BaseModel):
    plate: str | None = None
    fleet_number: str | None = None
    model: str | None = None
    year: int | None = None
    capacity: int | None = None
    fuel_type: str | None = None
    fuel_efficiency_km_l: float | None = None
    status: str | None = None
    odometer_km: float | None = None
    notes: str | None = None


class BusOut(BaseModel):
    id: str
    org_id: str
    plate: str
    fleet_number: str | None
    model: str | None
    year: int | None
    capacity: int
    odometer_km: float
    fuel_type: str
    fuel_efficiency_km_l: float | None
    status: str
    notes: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Driver --------------------------------------------------------------


class DriverCreate(BaseModel):
    full_name: str
    license_number: str
    license_expiry: datetime | None = None
    phone: str | None = None
    user_id: str | None = None


class DriverUpdate(BaseModel):
    full_name: str | None = None
    license_number: str | None = None
    license_expiry: datetime | None = None
    phone: str | None = None
    active: bool | None = None


class DriverOut(BaseModel):
    id: str
    org_id: str
    user_id: str | None
    full_name: str
    license_number: str
    license_expiry: datetime | None
    phone: str | None
    active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Route ---------------------------------------------------------------


class StopIn(BaseModel):
    sequence: int
    name: str
    zone_code: str | None = None
    lat: float
    lng: float
    scheduled_minute_offset: int | None = None


class StopOut(StopIn):
    id: str

    model_config = {"from_attributes": True}


class FareRuleIn(BaseModel):
    zone_from: str | None = None
    zone_to: str | None = None
    min_distance_km: float | None = None
    max_distance_km: float | None = None
    fare_cents: int


class FareRuleOut(FareRuleIn):
    id: str

    model_config = {"from_attributes": True}


class RouteCreate(BaseModel):
    code: str
    name: str
    description: str | None = None
    fare_mode: str = "FLAT_RATE"
    flat_rate_cents: int = 150
    distance_km: float | None = None
    estimated_minutes: int | None = None
    fuel_per_trip_gallons: float | None = None
    stops: list[StopIn] = []
    fare_rules: list[FareRuleIn] = []


class RouteUpdate(BaseModel):
    code: str | None = None
    name: str | None = None
    description: str | None = None
    fare_mode: str | None = None
    flat_rate_cents: int | None = None
    distance_km: float | None = None
    estimated_minutes: int | None = None
    fuel_per_trip_gallons: float | None = None
    active: bool | None = None


class RouteOut(BaseModel):
    id: str
    org_id: str
    code: str
    name: str
    description: str | None
    fare_mode: str
    flat_rate_cents: int
    distance_km: float | None
    estimated_minutes: int | None
    fuel_per_trip_gallons: float | None = None
    active: bool
    created_at: datetime
    stops: list[StopOut] = []
    fare_rules: list[FareRuleOut] = []

    model_config = {"from_attributes": True}


# ----- Shift ---------------------------------------------------------------


class ShiftCreate(BaseModel):
    bus_id: str
    driver_id: str | None = None
    route_id: str | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None


class ShiftStartRequest(BaseModel):
    start_odometer_km: float | None = None


class ShiftEndRequest(BaseModel):
    end_odometer_km: float | None = None
    notes: str | None = None


class ShiftOut(BaseModel):
    id: str
    org_id: str
    bus_id: str
    driver_id: str | None
    route_id: str | None
    status: str
    scheduled_start: datetime | None
    scheduled_end: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    start_odometer_km: float | None
    end_odometer_km: float | None
    passenger_total: int
    revenue_cents: int
    notes: str | None

    model_config = {"from_attributes": True}


# ----- Device (tablet) ----------------------------------------------------


class DeviceProvision(BaseModel):
    serial_number: str
    bus_id: str | None = None


class DeviceOut(BaseModel):
    id: str
    org_id: str
    bus_id: str | None
    serial_number: str
    device_token: str
    android_version: str | None
    app_version: str | None
    status: str
    last_heartbeat_at: datetime | None
    last_battery_pct: int | None
    last_location_lat: float | None
    last_location_lng: float | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Tablet sync payloads -----------------------------------------------


class TransactionSync(BaseModel):
    """Single transaction from the Android tablet."""

    id: str
    timestamp: datetime
    fare_amount_cents: int
    currency: str = "PEN"
    payment_method: str
    fare_mode: str
    route_id: str | None = None
    zone_from: str | None = None
    zone_to: str | None = None
    nfc_card_id: str | None = None
    lat: float | None = None
    lng: float | None = None


class SyncBatch(BaseModel):
    """Batch of transactions from a device."""

    transactions: list[TransactionSync]
    shift_id: str | None = None


class SyncResponse(BaseModel):
    accepted: int
    rejected: int
    errors: list[str] = []


class HeartbeatRequest(BaseModel):
    battery_pct: int | None = None
    lat: float | None = None
    lng: float | None = None
    app_version: str | None = None
    extra: dict[str, Any] | None = None


class TelemetryBatch(BaseModel):
    shift_id: str
    points: list[TelemetryPointIn]


class TelemetryPointIn(BaseModel):
    timestamp: datetime
    lat: float
    lng: float
    speed_kmh: float | None = None
    heading_deg: float | None = None
    odometer_km: float | None = None


# ----- Analytics -----------------------------------------------------------


class FleetDashboard(BaseModel):
    total_buses: int
    active_buses: int
    total_drivers: int
    active_shifts: int
    today_passengers: int
    today_revenue_cents: int
    today_km: float
    buses_in_maintenance: int
    devices_offline: int


class RoutePerformance(BaseModel):
    route_id: str
    route_code: str
    route_name: str
    total_shifts: int
    total_passengers: int
    total_revenue_cents: int
    total_km: float
    avg_passengers_per_shift: float
    avg_revenue_per_km_cents: float


class BusPerformance(BaseModel):
    bus_id: str
    plate: str
    total_shifts: int
    total_passengers: int
    total_revenue_cents: int
    total_km: float
    fuel_cost_cents: int
    maintenance_cost_cents: int
    net_revenue_cents: int


class PassengerFlowByHour(BaseModel):
    hour: int
    boardings: int
    avg_boardings: float


class FuelLog(BaseModel):
    bus_id: str
    timestamp: datetime
    liters: float
    price_per_liter_cents: int
    total_cost_cents: int
    odometer_km: float
    station_name: str | None = None


class MaintenanceIn(BaseModel):
    odometer_km: float
    category: str
    description: str
    cost_cents: int = 0
    next_due_km: float | None = None
    next_due_date: datetime | None = None


class ScheduleAssignmentIn(BaseModel):
    route_id: str
    bus_id: str
    driver_id: str
    day_of_week: int | None = None
    start_time: str | None = None
    end_time: str | None = None
    specific_date: datetime | None = None


# ----- Wallets -------------------------------------------------------------


class WalletCreate(BaseModel):
    label: str
    wallet_type: str = "user"
    owner_user_id: str | None = None
    currency: str = "PEN"


class WalletOut(BaseModel):
    id: str
    org_id: str
    wallet_type: str
    owner_user_id: str | None
    label: str
    balance_cents: int
    currency: str
    active: bool
    created_at: datetime
    model_config = {"from_attributes": True}


class TopupManual(BaseModel):
    amount_cents: int
    description: str | None = None


class TopupStripe(BaseModel):
    amount_cents: int
    stripe_payment_intent_id: str


class WalletPayFare(BaseModel):
    wallet_id: str
    shift_id: str | None = None
    route_id: str | None = None
    fare_cents: int
    description: str | None = None


class WalletTxOut(BaseModel):
    id: str
    wallet_id: str
    tx_type: str
    amount_cents: int
    balance_after_cents: int
    description: str | None
    reference_id: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class DailySettlementOut(BaseModel):
    date: str
    total_fare_cents: int
    total_topup_cents: int
    company_wallet_balance_cents: int
    pending_transfer_cents: int
    shifts_count: int
    transactions_count: int
