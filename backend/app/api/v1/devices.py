"""Device endpoints — provisioning, heartbeat, transaction sync, telemetry."""

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_device, get_current_user
from app.models.models import (
    Device,
    DeviceHeartbeat,
    DeviceStatus,
    Shift,
    TelemetryPoint,
    Transaction,
)
from app.schemas.schemas import (
    DeviceOut,
    DeviceProvision,
    HeartbeatRequest,
    SyncBatch,
    SyncResponse,
    TelemetryBatch,
)

router = APIRouter(tags=["devices"])


# ----- Admin: provision devices -------------------------------------------


@router.post("/devices", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
async def provision_device(
    body: DeviceProvision,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Register a new tablet. Returns a device_token the tablet uses for auth."""
    device = Device(
        org_id=user.org_id,
        bus_id=body.bus_id,
        serial_number=body.serial_number,
        device_token=secrets.token_urlsafe(48),
        status=DeviceStatus.PROVISIONED,
    )
    db.add(device)
    await db.commit()
    await db.refresh(device)
    return device


@router.get("/devices", response_model=list[DeviceOut])
async def list_devices(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    result = await db.execute(
        select(Device).where(Device.org_id == user.org_id).order_by(Device.serial_number)
    )
    return result.scalars().all()


# ----- Tablet-facing endpoints (device token auth) -------------------------


@router.post("/device/heartbeat")
async def device_heartbeat(
    body: HeartbeatRequest,
    db: AsyncSession = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    now = datetime.now(timezone.utc)
    device.last_heartbeat_at = now
    device.last_battery_pct = body.battery_pct
    device.last_location_lat = body.lat
    device.last_location_lng = body.lng
    device.app_version = body.app_version
    if device.status == DeviceStatus.PROVISIONED:
        device.status = DeviceStatus.ACTIVE

    hb = DeviceHeartbeat(
        device_id=device.id,
        battery_pct=body.battery_pct,
        lat=body.lat,
        lng=body.lng,
        app_version=body.app_version,
        extra=body.extra,
    )
    db.add(hb)
    await db.commit()
    return {"status": "ok"}


@router.post("/device/sync", response_model=SyncResponse)
async def sync_transactions(
    body: SyncBatch,
    db: AsyncSession = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Receive a batch of transactions from a tablet."""
    accepted = 0
    errors: list[str] = []

    for tx in body.transactions:
        # Idempotent — skip if already exists
        existing = await db.get(Transaction, tx.id)
        if existing:
            accepted += 1
            continue
        try:
            new_tx = Transaction(
                id=tx.id,
                org_id=device.org_id,
                device_id=device.id,
                bus_id=device.bus_id,
                shift_id=body.shift_id,
                route_id=tx.route_id,
                timestamp=tx.timestamp,
                fare_amount_cents=tx.fare_amount_cents,
                currency=tx.currency,
                payment_method=tx.payment_method,
                fare_mode=tx.fare_mode,
                zone_from=tx.zone_from,
                zone_to=tx.zone_to,
                nfc_card_id=tx.nfc_card_id,
                lat=tx.lat,
                lng=tx.lng,
            )
            db.add(new_tx)
            accepted += 1

            # Update shift running totals
            if body.shift_id:
                shift = await db.get(Shift, body.shift_id)
                if shift:
                    shift.passenger_total += 1
                    shift.revenue_cents += tx.fare_amount_cents

        except Exception as e:
            errors.append(f"{tx.id}: {e}")

    await db.commit()
    return SyncResponse(accepted=accepted, rejected=len(errors), errors=errors)


@router.post("/device/telemetry")
async def upload_telemetry(
    body: TelemetryBatch,
    db: AsyncSession = Depends(get_db),
    device: Device = Depends(get_current_device),
):
    """Receive GPS breadcrumbs from a tablet."""
    for pt in body.points:
        db.add(
            TelemetryPoint(
                shift_id=body.shift_id,
                timestamp=pt.timestamp,
                lat=pt.lat,
                lng=pt.lng,
                speed_kmh=pt.speed_kmh,
                heading_deg=pt.heading_deg,
                odometer_km=pt.odometer_km,
            )
        )
    await db.commit()
    return {"accepted": len(body.points)}
