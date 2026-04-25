"""Auth endpoints — login, register, org bootstrap."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.models import Organization, User, UserRole
from app.schemas.schemas import (
    LoginRequest,
    OrgCreate,
    OrgOut,
    TokenResponse,
    UserCreate,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class BootstrapRequest(BaseModel):
    org: OrgCreate
    admin: UserCreate


@router.post("/bootstrap", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap_org(body: BootstrapRequest, db: AsyncSession = Depends(get_db)):
    org = body.org
    admin = body.admin
    """Create a new organization + its first admin user. One-time setup."""
    existing = await db.execute(select(User).where(User.email == admin.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    new_org = Organization(name=org.name, currency=org.currency, country=org.country, timezone=org.timezone)
    db.add(new_org)
    await db.flush()

    new_user = User(
        org_id=new_org.id,
        email=admin.email,
        hashed_password=hash_password(admin.password),
        full_name=admin.full_name,
        role=UserRole.OWNER,
        phone=admin.phone,
    )
    db.add(new_user)
    await db.commit()

    token = create_access_token(new_user.id, "owner", new_org.id)
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bad credentials")
    if not user.active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    token = create_access_token(user.id, user.role.value, user.org_id)
    return TokenResponse(access_token=token)


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreate,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(
        __import__("app.core.deps", fromlist=["require_role"]).require_role("owner", "superadmin")
    ),
):
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        org_id=current.org_id,
        email=body.email,
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
        role=UserRole(body.role),
        phone=body.phone,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user
