"""Analytics & dashboard — fleet KPIs, route performance, passenger flow."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.models import (
    Bus,
    BusStatus,
    Device,
    DeviceStatus,
    Driver,
    FuelLog,
    MaintenanceRecord,
    PassengerEvent,
    Route,
    Shift,
    ShiftStatus,
    Transaction,
)
from app.schemas.schemas import (
    BusPerformance,
    FleetDashboard,
    PassengerFlowByHour,
    RoutePerformance,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/dashboard", response_model=FleetDashboard)
async def fleet_dashboard(
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Real-time fleet overview — the main control panel."""
    org = user.org_id
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    total_buses = (await db.execute(
        select(func.count()).select_from(Bus).where(Bus.org_id == org)
    )).scalar() or 0

    active_buses = (await db.execute(
        select(func.count()).select_from(Bus).where(Bus.org_id == org, Bus.status == BusStatus.ACTIVE)
    )).scalar() or 0

    total_drivers = (await db.execute(
        select(func.count()).select_from(Driver).where(Driver.org_id == org, Driver.active.is_(True))
    )).scalar() or 0

    active_shifts = (await db.execute(
        select(func.count()).select_from(Shift).where(
            Shift.org_id == org, Shift.status == ShiftStatus.ACTIVE
        )
    )).scalar() or 0

    today_stats = (await db.execute(
        select(
            func.coalesce(func.sum(Shift.passenger_total), 0),
            func.coalesce(func.sum(Shift.revenue_cents), 0),
        )
        .where(Shift.org_id == org, Shift.started_at >= today_start)
    )).one()

    today_km_result = (await db.execute(
        select(
            func.coalesce(
                func.sum(Shift.end_odometer_km - Shift.start_odometer_km), 0
            )
        ).where(
            Shift.org_id == org,
            Shift.started_at >= today_start,
            Shift.start_odometer_km.isnot(None),
            Shift.end_odometer_km.isnot(None),
        )
    )).scalar() or 0

    buses_maint = (await db.execute(
        select(func.count()).select_from(Bus).where(
            Bus.org_id == org, Bus.status == BusStatus.MAINTENANCE
        )
    )).scalar() or 0

    devices_offline = (await db.execute(
        select(func.count()).select_from(Device).where(
            Device.org_id == org, Device.status == DeviceStatus.OFFLINE
        )
    )).scalar() or 0

    return FleetDashboard(
        total_buses=total_buses,
        active_buses=active_buses,
        total_drivers=total_drivers,
        active_shifts=active_shifts,
        today_passengers=today_stats[0],
        today_revenue_cents=today_stats[1],
        today_km=float(today_km_result),
        buses_in_maintenance=buses_maint,
        devices_offline=devices_offline,
    )


@router.get("/routes", response_model=list[RoutePerformance])
async def route_performance(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Per-route KPIs over a time window."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    org = user.org_id

    result = await db.execute(
        select(
            Route.id,
            Route.code,
            Route.name,
            func.count(Shift.id).label("total_shifts"),
            func.coalesce(func.sum(Shift.passenger_total), 0).label("total_passengers"),
            func.coalesce(func.sum(Shift.revenue_cents), 0).label("total_revenue_cents"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Shift.end_odometer_km.isnot(None),
                            Shift.end_odometer_km - Shift.start_odometer_km,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("total_km"),
        )
        .join(Shift, Shift.route_id == Route.id, isouter=True)
        .where(Route.org_id == org, Shift.started_at >= since)
        .group_by(Route.id, Route.code, Route.name)
        .order_by(func.sum(Shift.revenue_cents).desc().nullslast())
    )

    rows = result.all()
    return [
        RoutePerformance(
            route_id=r.id,
            route_code=r.code,
            route_name=r.name,
            total_shifts=r.total_shifts,
            total_passengers=r.total_passengers,
            total_revenue_cents=r.total_revenue_cents,
            total_km=float(r.total_km),
            avg_passengers_per_shift=r.total_passengers / max(r.total_shifts, 1),
            avg_revenue_per_km_cents=r.total_revenue_cents / max(float(r.total_km), 0.1),
        )
        for r in rows
    ]


@router.get("/buses", response_model=list[BusPerformance])
async def bus_performance(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Per-bus profitability — revenue vs fuel + maintenance costs."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    org = user.org_id

    # Shift aggregates
    shift_stats = (await db.execute(
        select(
            Shift.bus_id,
            func.count(Shift.id).label("total_shifts"),
            func.coalesce(func.sum(Shift.passenger_total), 0).label("total_passengers"),
            func.coalesce(func.sum(Shift.revenue_cents), 0).label("total_revenue_cents"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            Shift.end_odometer_km.isnot(None),
                            Shift.end_odometer_km - Shift.start_odometer_km,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("total_km"),
        )
        .where(Shift.org_id == org, Shift.started_at >= since)
        .group_by(Shift.bus_id)
    )).all()
    shift_map = {r.bus_id: r for r in shift_stats}

    # Fuel costs
    fuel_costs = (await db.execute(
        select(
            FuelLog.bus_id,
            func.coalesce(func.sum(FuelLog.total_cost_cents), 0).label("fuel_cost"),
        )
        .join(Bus, Bus.id == FuelLog.bus_id)
        .where(Bus.org_id == org, FuelLog.timestamp >= since)
        .group_by(FuelLog.bus_id)
    )).all()
    fuel_map = {r.bus_id: r.fuel_cost for r in fuel_costs}

    # Maintenance costs
    maint_costs = (await db.execute(
        select(
            MaintenanceRecord.bus_id,
            func.coalesce(func.sum(MaintenanceRecord.cost_cents), 0).label("maint_cost"),
        )
        .join(Bus, Bus.id == MaintenanceRecord.bus_id)
        .where(Bus.org_id == org, MaintenanceRecord.performed_at >= since)
        .group_by(MaintenanceRecord.bus_id)
    )).all()
    maint_map = {r.bus_id: r.maint_cost for r in maint_costs}

    # All buses
    buses = (await db.execute(
        select(Bus).where(Bus.org_id == org).order_by(Bus.plate)
    )).scalars().all()

    out = []
    for bus in buses:
        s = shift_map.get(bus.id)
        fuel = fuel_map.get(bus.id, 0)
        maint = maint_map.get(bus.id, 0)
        revenue = s.total_revenue_cents if s else 0
        out.append(
            BusPerformance(
                bus_id=bus.id,
                plate=bus.plate,
                total_shifts=s.total_shifts if s else 0,
                total_passengers=s.total_passengers if s else 0,
                total_revenue_cents=revenue,
                total_km=float(s.total_km) if s else 0,
                fuel_cost_cents=fuel,
                maintenance_cost_cents=maint,
                net_revenue_cents=revenue - fuel - maint,
            )
        )
    return out


@router.get("/cobros")
async def cobros_breakdown(
    bus_id: str | None = Query(None),
    driver_id: str | None = Query(None),
    route_id: str | None = Query(None),
    date_from: str | None = Query(None, description="YYYY-MM-DD"),
    date_to: str | None = Query(None, description="YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Cobros por bus/conductor/ruta con filtros opcionales."""
    org = user.org_id

    # Parse dates
    start_dt = None
    end_dt = None
    if date_from:
        try:
            start_dt = datetime.strptime(date_from, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    if date_to:
        try:
            end_dt = (
                datetime.strptime(date_to, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                + timedelta(days=1)
            )
        except ValueError:
            pass

    q = (
        select(
            Shift.bus_id,
            Bus.plate,
            Bus.fleet_number,
            Shift.driver_id,
            Driver.full_name.label("driver_name"),
            Shift.route_id,
            Route.name.label("route_name"),
            Route.code.label("route_code"),
            func.count(Shift.id).label("shifts_count"),
            func.coalesce(func.sum(Shift.passenger_total), 0).label("passenger_total"),
            func.coalesce(func.sum(Shift.revenue_cents), 0).label("revenue_cents"),
        )
        .select_from(Shift)
        .join(Bus, Bus.id == Shift.bus_id, isouter=True)
        .join(Driver, Driver.id == Shift.driver_id, isouter=True)
        .join(Route, Route.id == Shift.route_id, isouter=True)
        .where(Shift.org_id == org)
    )
    if bus_id:
        q = q.where(Shift.bus_id == bus_id)
    if driver_id:
        q = q.where(Shift.driver_id == driver_id)
    if route_id:
        q = q.where(Shift.route_id == route_id)
    if start_dt is not None:
        q = q.where(Shift.started_at >= start_dt)
    if end_dt is not None:
        q = q.where(Shift.started_at < end_dt)

    q = q.group_by(
        Shift.bus_id, Bus.plate, Bus.fleet_number,
        Shift.driver_id, Driver.full_name,
        Shift.route_id, Route.name, Route.code,
    ).order_by(func.sum(Shift.revenue_cents).desc().nullslast())

    rows = (await db.execute(q)).all()

    out_rows = []
    total_revenue = 0
    total_passengers = 0
    total_shifts = 0
    bus_ids_seen = set()

    for r in rows:
        shifts_count = int(r.shifts_count or 0)
        revenue = int(r.revenue_cents or 0)
        passengers = int(r.passenger_total or 0)
        total_revenue += revenue
        total_passengers += passengers
        total_shifts += shifts_count
        if r.bus_id:
            bus_ids_seen.add(r.bus_id)
        out_rows.append({
            "bus_id": r.bus_id,
            "bus_plate": r.plate,
            "bus_fleet": r.fleet_number,
            "driver_id": r.driver_id,
            "driver_name": r.driver_name,
            "route_id": r.route_id,
            "route_code": r.route_code,
            "route_name": r.route_name,
            "shifts_count": shifts_count,
            "passenger_total": passengers,
            "revenue_cents": revenue,
            "avg_per_shift_cents": int(revenue / shifts_count) if shifts_count else 0,
        })

    avg_per_bus = int(total_revenue / len(bus_ids_seen)) if bus_ids_seen else 0

    return {
        "summary": {
            "total_revenue_cents": total_revenue,
            "total_passengers": total_passengers,
            "total_shifts": total_shifts,
            "avg_revenue_per_bus_cents": avg_per_bus,
            "buses_count": len(bus_ids_seen),
        },
        "rows": out_rows,
    }


@router.get("/passenger-flow", response_model=list[PassengerFlowByHour])
async def passenger_flow(
    route_id: str | None = None,
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Hourly passenger boarding distribution — helps optimize frequency."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    org = user.org_id

    q = (
        select(
            extract("hour", Transaction.timestamp).label("hour"),
            func.count().label("boardings"),
        )
        .where(Transaction.org_id == org, Transaction.timestamp >= since)
    )
    if route_id:
        q = q.where(Transaction.route_id == route_id)
    q = q.group_by("hour").order_by("hour")

    result = (await db.execute(q)).all()
    return [
        PassengerFlowByHour(
            hour=int(r.hour),
            boardings=r.boardings,
            avg_boardings=r.boardings / days,
        )
        for r in result
    ]
