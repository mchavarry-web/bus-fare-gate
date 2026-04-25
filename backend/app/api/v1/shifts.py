"""Shift management — create, start, end, list."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.models import Bus, Shift, ShiftStatus
from app.schemas.schemas import ShiftCreate, ShiftEndRequest, ShiftOut, ShiftStartRequest

router = APIRouter(prefix="/shifts", tags=["shifts"])


@router.get("", response_model=list[ShiftOut])
async def list_shifts(
    bus_id: str | None = None,
    driver_id: str | None = None,
    route_id: str | None = None,
    active_only: bool = False,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    q = select(Shift).where(Shift.org_id == user.org_id)
    if bus_id:
        q = q.where(Shift.bus_id == bus_id)
    if driver_id:
        q = q.where(Shift.driver_id == driver_id)
    if route_id:
        q = q.where(Shift.route_id == route_id)
    if active_only:
        q = q.where(Shift.status == ShiftStatus.ACTIVE)
    q = q.order_by(Shift.scheduled_start.desc().nullslast()).limit(limit)
    result = await db.execute(q)
    return result.scalars().all()


@router.post("", response_model=ShiftOut, status_code=status.HTTP_201_CREATED)
async def create_shift(
    body: ShiftCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    shift = Shift(org_id=user.org_id, **body.model_dump())
    db.add(shift)
    await db.commit()
    await db.refresh(shift)
    return shift


@router.post("/{shift_id}/start", response_model=ShiftOut)
async def start_shift(
    shift_id: str,
    body: ShiftStartRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    shift = await db.get(Shift, shift_id)
    if not shift or shift.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Shift not found")
    if shift.status != ShiftStatus.SCHEDULED:
        raise HTTPException(status_code=400, detail=f"Cannot start shift in {shift.status.value} state")

    shift.status = ShiftStatus.ACTIVE
    shift.started_at = datetime.now(timezone.utc)
    shift.start_odometer_km = body.start_odometer_km
    await db.commit()
    await db.refresh(shift)
    return shift


@router.post("/{shift_id}/end", response_model=ShiftOut)
async def end_shift(
    shift_id: str,
    body: ShiftEndRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    shift = await db.get(Shift, shift_id)
    if not shift or shift.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Shift not found")
    if shift.status != ShiftStatus.ACTIVE:
        raise HTTPException(status_code=400, detail=f"Cannot end shift in {shift.status.value} state")

    shift.status = ShiftStatus.COMPLETED
    shift.ended_at = datetime.now(timezone.utc)
    shift.end_odometer_km = body.end_odometer_km
    shift.notes = body.notes

    # Update bus odometer
    if body.end_odometer_km:
        bus = await db.get(Bus, shift.bus_id)
        if bus and body.end_odometer_km > bus.odometer_km:
            bus.odometer_km = body.end_odometer_km

    await db.commit()
    await db.refresh(shift)
    return shift
