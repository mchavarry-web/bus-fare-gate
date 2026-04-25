"""Background tasks — device health monitoring, shift auto-close, alerts."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session
from app.models.models import Bus, BusStatus, Device, DeviceStatus, Shift, ShiftStatus


async def check_device_health():
    """Mark devices as offline if no heartbeat within threshold."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.gate_heartbeat_timeout_seconds)

    async with async_session() as db:
        await db.execute(
            update(Device)
            .where(
                Device.status == DeviceStatus.ACTIVE,
                Device.last_heartbeat_at < cutoff,
            )
            .values(status=DeviceStatus.OFFLINE)
        )
        await db.commit()


async def auto_close_stale_shifts(max_hours: int = 18):
    """Auto-complete shifts that have been active for too long (driver forgot to end)."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_hours)

    async with async_session() as db:
        result = await db.execute(
            select(Shift).where(
                Shift.status == ShiftStatus.ACTIVE,
                Shift.started_at < cutoff,
            )
        )
        stale = result.scalars().all()
        for shift in stale:
            shift.status = ShiftStatus.COMPLETED
            shift.ended_at = datetime.now(timezone.utc)
            shift.notes = (shift.notes or "") + " [auto-closed: exceeded max duration]"
        await db.commit()
        return len(stale)


async def compute_fleet_utilization(org_id: str, days: int = 7) -> dict:
    """Calculate fleet utilization rate — % of buses that ran shifts."""
    since = datetime.now(timezone.utc) - timedelta(days=days)

    async with async_session() as db:
        total_buses = (await db.execute(
            select(Bus).where(Bus.org_id == org_id, Bus.status != BusStatus.RETIRED)
        )).scalars().all()

        active_bus_ids = set()
        shifts = (await db.execute(
            select(Shift.bus_id).where(
                Shift.org_id == org_id,
                Shift.started_at >= since,
            ).distinct()
        )).scalars().all()
        active_bus_ids = set(shifts)

        total = len(total_buses)
        used = len(active_bus_ids)

        return {
            "total_buses": total,
            "buses_used": used,
            "utilization_pct": round(used / max(total, 1) * 100, 1),
            "idle_buses": [b.plate for b in total_buses if b.id not in active_bus_ids],
        }
