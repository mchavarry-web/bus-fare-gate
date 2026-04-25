"""Bus Fare Gate — Fleet Management API."""

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.core.config import settings
from app.api.v1 import auth, fleet, devices, shifts, analytics, operations, wallets, wallet_auth


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Try to create tables and bootstrap — but don't crash if DB unavailable
    try:
        from app.core.database import AsyncSessionLocal, engine
        from app.core.security import hash_password
        from app.models.models import Base, Organization, User, UserRole
        from sqlalchemy import select

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncSessionLocal() as db:
            result = await db.execute(select(Organization))
            if not result.scalar_one_or_none():
                org = Organization(
                    name="Buses Miguel",
                    currency="PEN",
                    country="PE",
                    timezone="America/Lima",
                )
                db.add(org)
                await db.flush()
                user = User(
                    org_id=org.id,
                    email="admin@busesmiguel.com",
                    hashed_password=hash_password("Admin1234!"),
                    full_name="Miguel",
                    role=UserRole.OWNER,
                )
                db.add(user)
                await db.commit()
    except Exception as e:
        print(f"WARNING: DB init failed: {e} — continuing anyway")
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.api_prefix
app.include_router(auth.router, prefix=prefix)
app.include_router(fleet.router, prefix=prefix)
app.include_router(devices.router, prefix=prefix)
app.include_router(shifts.router, prefix=prefix)
app.include_router(analytics.router, prefix=prefix)
app.include_router(operations.router, prefix=prefix)
app.include_router(wallets.router, prefix=prefix)
app.include_router(wallet_auth.router, prefix=prefix)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "bus-fare-gate-api"}


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    html_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
    if os.path.exists(html_path):
        with open(html_path) as f:
            return f.read()
    return HTMLResponse("<h1>Dashboard not found</h1>", status_code=404)


@app.get("/bus", response_class=HTMLResponse)
async def bus_screen():
    html_path = os.path.join(os.path.dirname(__file__), "bus.html")
    if os.path.exists(html_path):
        with open(html_path) as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h1>Bus screen not found</h1>", status_code=404)


@app.get("/wallet", response_class=HTMLResponse)
async def wallet_portal():
    html_path = os.path.join(os.path.dirname(__file__), "wallet.html")
    if os.path.exists(html_path):
        with open(html_path) as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h1>Wallet portal not found</h1>", status_code=404)
