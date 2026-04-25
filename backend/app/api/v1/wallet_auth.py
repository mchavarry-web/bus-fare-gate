"""Wallet auth — public endpoints for end-user passenger portal.

Uses the same JWT secret as fleet, but with role=passenger.
Bootstrap: auto-assigns new users to the first (default) Organization.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import create_access_token, decode_token, hash_password, verify_password
from app.models.models import (
    Organization,
    Route,
    User,
    UserRole,
    Wallet,
    WalletTransaction,
    WalletTxType,
    WalletType,
)


router = APIRouter(prefix="/wallet-auth", tags=["wallet-auth"])


# ----- Schemas -------------------------------------------------------------


class WalletRegisterIn(BaseModel):
    first_name: str
    last_name: str
    email: EmailStr
    password: str
    phone: str | None = None


class WalletLoginIn(BaseModel):
    email: EmailStr
    password: str


class WalletTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    wallet_id: str


class WalletProfileOut(BaseModel):
    id: str
    email: str
    full_name: str
    phone: str | None
    dni: str | None = None  # stored in phone-adjacent? we use "notes" in wallet label; keep None for now
    role: str

    model_config = {"from_attributes": True}


class WalletProfilePatch(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    dni: str | None = None


class WalletInfoOut(BaseModel):
    id: str
    label: str
    balance_cents: int
    currency: str
    active: bool

    model_config = {"from_attributes": True}


class WalletTxItemOut(BaseModel):
    id: str
    tx_type: str
    amount_cents: int
    balance_after_cents: int
    description: str | None
    reference_id: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class RouteUsageOut(BaseModel):
    route_id: str | None
    route_name: str | None
    route_code: str | None
    times_used: int
    last_used_at: datetime | None
    flat_rate_cents: int | None


class RoutesResponse(BaseModel):
    frequent: list[RouteUsageOut]
    available: list[dict]


# ----- Helpers -------------------------------------------------------------


async def _current_wallet_user(
    authorization: str = Header(...),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid auth header")
    token = authorization.removeprefix("Bearer ")
    try:
        payload = decode_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await db.get(User, payload.get("sub"))
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="User not found")
    return user


async def _get_or_create_user_wallet(db: AsyncSession, user: User) -> Wallet:
    result = await db.execute(
        select(Wallet).where(
            Wallet.org_id == user.org_id,
            Wallet.wallet_type == WalletType.USER,
            Wallet.owner_user_id == user.id,
        ).limit(1)
    )
    w = result.scalar_one_or_none()
    if w:
        return w
    w = Wallet(
        org_id=user.org_id,
        wallet_type=WalletType.USER,
        owner_user_id=user.id,
        label=f"Billetera de {user.full_name or user.email}",
        balance_cents=0,
        currency="PEN",
        active=True,
    )
    db.add(w)
    await db.flush()
    return w


async def _default_org(db: AsyncSession) -> Organization:
    """Default org for passenger signups (first org created)."""
    result = await db.execute(select(Organization).order_by(Organization.created_at.asc()).limit(1))
    org = result.scalar_one_or_none()
    if not org:
        org = Organization(name="Default", currency="PEN", country="PE", timezone="America/Lima")
        db.add(org)
        await db.flush()
    return org


# ----- Endpoints -----------------------------------------------------------


@router.post("/register", response_model=WalletTokenOut, status_code=status.HTTP_201_CREATED)
async def register(body: WalletRegisterIn, db: AsyncSession = Depends(get_db)):
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "Email already registered")

    org = await _default_org(db)
    full_name = f"{body.first_name} {body.last_name}".strip()
    user = User(
        org_id=org.id,
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=full_name or body.email,
        role=UserRole.PASSENGER,
        phone=body.phone,
        active=True,
    )
    db.add(user)
    await db.flush()

    wallet = await _get_or_create_user_wallet(db, user)
    await db.commit()
    await db.refresh(user)
    await db.refresh(wallet)

    token = create_access_token(user.id, user.role.value, user.org_id)
    return WalletTokenOut(access_token=token, user_id=user.id, wallet_id=wallet.id)


@router.post("/login", response_model=WalletTokenOut)
async def login(body: WalletLoginIn, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(401, "Credenciales incorrectas")
    if not user.active:
        raise HTTPException(403, "Cuenta desactivada")

    wallet = await _get_or_create_user_wallet(db, user)
    await db.commit()
    await db.refresh(wallet)

    token = create_access_token(user.id, user.role.value, user.org_id)
    return WalletTokenOut(access_token=token, user_id=user.id, wallet_id=wallet.id)


@router.get("/me", response_model=WalletProfileOut)
async def me(user: User = Depends(_current_wallet_user)):
    return WalletProfileOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name or "",
        phone=user.phone,
        dni=None,
        role=user.role.value,
    )


@router.patch("/me", response_model=WalletProfileOut)
async def update_me(
    body: WalletProfilePatch,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_current_wallet_user),
):
    if body.full_name is not None:
        user.full_name = body.full_name
    if body.phone is not None:
        user.phone = body.phone
    # DNI: we don't have a dedicated column; stash in phone if provided separately in future.
    # For now we ignore DNI silently to avoid schema migration.
    await db.commit()
    await db.refresh(user)
    return WalletProfileOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name or "",
        phone=user.phone,
        dni=None,
        role=user.role.value,
    )


@router.get("/me/wallet", response_model=WalletInfoOut)
async def my_wallet(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_current_wallet_user),
):
    wallet = await _get_or_create_user_wallet(db, user)
    await db.commit()
    await db.refresh(wallet)
    return wallet


@router.get("/me/transactions", response_model=list[WalletTxItemOut])
async def my_transactions(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    type: Optional[str] = Query(None, description="topup | fare | all"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_current_wallet_user),
):
    wallet = await _get_or_create_user_wallet(db, user)
    q = select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id)
    if type == "topup":
        q = q.where(WalletTransaction.tx_type.in_([WalletTxType.TOPUP_MANUAL, WalletTxType.TOPUP_STRIPE]))
    elif type == "fare":
        q = q.where(WalletTransaction.tx_type == WalletTxType.FARE_PAYMENT)
    q = q.order_by(WalletTransaction.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    await db.commit()
    return result.scalars().all()


@router.get("/me/routes", response_model=RoutesResponse)
async def my_routes(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(_current_wallet_user),
):
    wallet = await _get_or_create_user_wallet(db, user)

    # Frequent routes: group fare payments by reference_id (stored as uuid payment ref, not route)
    # Our WalletTransaction.reference_id is a per-payment uuid. We don't currently store route_id on the tx.
    # Fallback: return empty frequent list, but show available routes.
    # If the description contains a route name we could parse it — keep simple for now.
    frequent: list[RouteUsageOut] = []

    # Available routes: active routes from the user's org
    routes_res = await db.execute(
        select(Route).where(Route.org_id == user.org_id, Route.active.is_(True)).order_by(Route.code)
    )
    routes = routes_res.scalars().all()
    available = [
        {
            "id": r.id,
            "code": r.code,
            "name": r.name,
            "description": r.description,
            "flat_rate_cents": r.flat_rate_cents,
            "distance_km": r.distance_km,
        }
        for r in routes
    ]
    await db.commit()
    return RoutesResponse(frequent=frequent, available=available)
