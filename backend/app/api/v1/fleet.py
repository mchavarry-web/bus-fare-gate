"""Fleet CRUD — Buses, Drivers, Routes, Stops, Fare Rules."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.models import Bus, Driver, FareRule, Route, Shift, Stop, TelemetryPoint
from app.schemas.schemas import (
    BusCreate,
    BusOut,
    BusUpdate,
    DriverCreate,
    DriverOut,
    DriverUpdate,
    RouteCreate,
    RouteOut,
    RouteUpdate,
)

router = APIRouter(tags=["fleet"])


# ----- Buses ---------------------------------------------------------------


@router.get("/buses", response_model=list[BusOut])
async def list_buses(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await db.execute(
        select(Bus).where(Bus.org_id == user.org_id).order_by(Bus.plate)
    )
    return result.scalars().all()


@router.post("/buses", response_model=BusOut, status_code=status.HTTP_201_CREATED)
async def create_bus(
    body: BusCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    bus = Bus(org_id=user.org_id, **body.model_dump())
    db.add(bus)
    await db.commit()
    await db.refresh(bus)
    return bus


@router.get("/buses/{bus_id}", response_model=BusOut)
async def get_bus(bus_id: str, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    bus = await db.get(Bus, bus_id)
    if not bus or bus.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Bus not found")
    return bus


@router.patch("/buses/{bus_id}", response_model=BusOut)
async def update_bus(
    bus_id: str,
    body: BusUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    bus = await db.get(Bus, bus_id)
    if not bus or bus.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Bus not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(bus, k, v)
    await db.commit()
    await db.refresh(bus)
    return bus


# ----- Drivers -------------------------------------------------------------


@router.get("/drivers", response_model=list[DriverOut])
async def list_drivers(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    result = await db.execute(
        select(Driver).where(Driver.org_id == user.org_id).order_by(Driver.full_name)
    )
    return result.scalars().all()


@router.post("/drivers", response_model=DriverOut, status_code=status.HTTP_201_CREATED)
async def create_driver(
    body: DriverCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    driver = Driver(org_id=user.org_id, **body.model_dump())
    db.add(driver)
    await db.commit()
    await db.refresh(driver)
    return driver


@router.patch("/drivers/{driver_id}", response_model=DriverOut)
async def update_driver(
    driver_id: str,
    body: DriverUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    driver = await db.get(Driver, driver_id)
    if not driver or driver.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Driver not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(driver, k, v)
    await db.commit()
    await db.refresh(driver)
    return driver


# ----- Routes --------------------------------------------------------------


@router.get("/routes", response_model=list[RouteOut])
async def list_routes(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    result = await db.execute(
        select(Route)
        .where(Route.org_id == user.org_id)
        .options(selectinload(Route.stops), selectinload(Route.fare_rules))
        .order_by(Route.code)
    )
    return result.scalars().unique().all()


@router.post("/routes", response_model=RouteOut, status_code=status.HTTP_201_CREATED)
async def create_route(
    body: RouteCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    route = Route(
        org_id=user.org_id,
        code=body.code,
        name=body.name,
        description=body.description,
        fare_mode=body.fare_mode,
        flat_rate_cents=body.flat_rate_cents,
        distance_km=body.distance_km,
        estimated_minutes=body.estimated_minutes,
    )
    db.add(route)
    await db.flush()

    for s in body.stops:
        db.add(Stop(route_id=route.id, **s.model_dump()))
    for f in body.fare_rules:
        db.add(FareRule(route_id=route.id, **f.model_dump()))

    await db.commit()
    # Reload with relationships
    result = await db.execute(
        select(Route)
        .where(Route.id == route.id)
        .options(selectinload(Route.stops), selectinload(Route.fare_rules))
    )
    return result.scalar_one()


@router.patch("/routes/{route_id}", response_model=RouteOut)
async def update_route(
    route_id: str,
    body: RouteUpdate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    result = await db.execute(
        select(Route)
        .where(Route.id == route_id, Route.org_id == user.org_id)
        .options(selectinload(Route.stops), selectinload(Route.fare_rules))
    )
    route = result.scalar_one_or_none()
    if not route:
        raise HTTPException(status_code=404, detail="Route not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(route, k, v)
    await db.commit()
    await db.refresh(route)
    return route


@router.get("/buses/{bus_id}/telemetry")
async def get_bus_telemetry(
    bus_id: str,
    limit: int = 500,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Return recent GPS telemetry points for a bus (via its active/recent shifts)."""
    # Get recent shifts for this bus
    shifts_result = await db.execute(
        select(Shift.id)
        .where(Shift.bus_id == bus_id, Shift.org_id == user.org_id)
        .order_by(Shift.started_at.desc())
        .limit(5)
    )
    shift_ids = [r[0] for r in shifts_result.fetchall()]
    if not shift_ids:
        return []

    points_result = await db.execute(
        select(TelemetryPoint)
        .where(TelemetryPoint.shift_id.in_(shift_ids))
        .order_by(TelemetryPoint.timestamp.asc())
        .limit(limit)
    )
    points = points_result.scalars().all()
    return [
        {
            "lat": p.lat,
            "lng": p.lng,
            "speed_kmh": p.speed_kmh,
            "heading_deg": p.heading_deg,
            "odometer_km": p.odometer_km,
            "recorded_at": p.timestamp.isoformat(),
        }
        for p in points
    ]
