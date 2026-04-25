"""Operations — fuel logs, maintenance, schedule assignments."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.models import (
    Bus,
    FuelLog as FuelLogModel,
    MaintenanceRecord,
    ScheduleAssignment,
)
from app.schemas.schemas import FuelLog, MaintenanceIn, ScheduleAssignmentIn

router = APIRouter(tags=["operations"])


# ----- Fuel ----------------------------------------------------------------


@router.post("/buses/{bus_id}/fuel", status_code=status.HTTP_201_CREATED)
async def log_fuel(
    bus_id: str,
    body: FuelLog,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    bus = await db.get(Bus, bus_id)
    if not bus or bus.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Bus not found")

    entry = FuelLogModel(
        bus_id=bus_id,
        liters=body.liters,
        price_per_liter_cents=body.price_per_liter_cents,
        total_cost_cents=body.total_cost_cents,
        odometer_km=body.odometer_km,
        station_name=body.station_name,
    )
    db.add(entry)

    # Update bus odometer if newer
    if body.odometer_km > bus.odometer_km:
        bus.odometer_km = body.odometer_km

    await db.commit()
    return {"id": entry.id}


@router.get("/buses/{bus_id}/fuel")
async def list_fuel_logs(
    bus_id: str,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    bus = await db.get(Bus, bus_id)
    if not bus or bus.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Bus not found")

    result = await db.execute(
        select(FuelLogModel)
        .where(FuelLogModel.bus_id == bus_id)
        .order_by(FuelLogModel.timestamp.desc())
        .limit(limit)
    )
    return result.scalars().all()


# ----- Maintenance ---------------------------------------------------------


@router.post("/buses/{bus_id}/maintenance", status_code=status.HTTP_201_CREATED)
async def log_maintenance(
    bus_id: str,
    body: MaintenanceIn,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    bus = await db.get(Bus, bus_id)
    if not bus or bus.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Bus not found")

    record = MaintenanceRecord(bus_id=bus_id, **body.model_dump())
    db.add(record)
    await db.commit()
    return {"id": record.id}


@router.get("/buses/{bus_id}/maintenance")
async def list_maintenance(
    bus_id: str,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    bus = await db.get(Bus, bus_id)
    if not bus or bus.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Bus not found")

    result = await db.execute(
        select(MaintenanceRecord)
        .where(MaintenanceRecord.bus_id == bus_id)
        .order_by(MaintenanceRecord.performed_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


# ----- Schedule Assignments ------------------------------------------------


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
async def create_schedule(
    body: ScheduleAssignmentIn,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    assignment = ScheduleAssignment(org_id=user.org_id, **body.model_dump())
    db.add(assignment)
    await db.commit()
    return {"id": assignment.id}


@router.get("/schedules")
async def list_schedules(
    active_only: bool = True,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    q = select(ScheduleAssignment).where(ScheduleAssignment.org_id == user.org_id)
    if active_only:
        q = q.where(ScheduleAssignment.active.is_(True))
    result = await db.execute(q)
    return result.scalars().all()


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_schedule(
    schedule_id: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    assignment = await db.get(ScheduleAssignment, schedule_id)
    if not assignment or assignment.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Schedule not found")
    await db.delete(assignment)
    await db.commit()
