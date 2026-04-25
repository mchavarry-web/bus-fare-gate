# Bus Fare Gate — Fleet Management System 🚌

## Overview
End-to-end bus operations platform: Android tablet fare gates on each bus + centralized fleet management backend.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    FLEET DASHBOARD                       │
│         (Web UI — dispatchers, owners, auditors)         │
└──────────────────────┬──────────────────────────────────┘
                       │ REST API
┌──────────────────────▼──────────────────────────────────┐
│                  BACKEND (FastAPI)                        │
│                                                          │
│  Auth ─── Fleet CRUD ─── Shifts ─── Analytics            │
│  Devices ─── Operations ─── Scheduling                   │
│                                                          │
│  PostgreSQL (data) │ Redis (cache/queues)                 │
└──────────┬───────────────────────────────────────────────┘
           │ Device Token Auth
┌──────────▼───────────────────────────────────────────────┐
│              ANDROID TABLET (per bus)                      │
│                                                           │
│  NFC/Cash → Fare Gate → Ticket Print → Gate Unlock        │
│  Offline-first (Room DB) → Periodic sync → Backend        │
│  GPS telemetry → Heartbeats → Device health               │
└───────────────────────────────────────────────────────────┘
```

## Components

### `/app` — Android Tablet App (Kotlin)
On-bus fare collection + access control.
- NFC, cash (coin/bill), QR payment
- ESC/POS thermal ticket printing
- Solenoid gate control via USB relay
- Offline-first with background sync to backend
- GPS telemetry + device heartbeats

### `/backend` — Fleet Management API (Python/FastAPI)
Centralized operations platform.

**Core APIs:**
- `POST /api/v1/auth/bootstrap` — Create org + first admin
- `POST /api/v1/auth/login` — JWT login
- `GET/POST /api/v1/buses` — Fleet management
- `GET/POST /api/v1/drivers` — Driver management
- `GET/POST /api/v1/routes` — Route + stops + fare rules
- `GET/POST /api/v1/shifts` — Shift lifecycle (create → start → end)
- `POST /api/v1/devices` — Provision tablets
- `POST /api/v1/device/sync` — Receive transaction batches
- `POST /api/v1/device/heartbeat` — Device health pings
- `POST /api/v1/device/telemetry` — GPS breadcrumbs

**Analytics:**
- `GET /api/v1/analytics/dashboard` — Real-time fleet KPIs
- `GET /api/v1/analytics/routes` — Per-route performance
- `GET /api/v1/analytics/buses` — Per-bus profitability (revenue - fuel - maintenance)
- `GET /api/v1/analytics/passenger-flow` — Hourly boarding distribution

**Operations:**
- `POST /api/v1/buses/{id}/fuel` — Fuel logging
- `POST /api/v1/buses/{id}/maintenance` — Maintenance records
- `GET/POST /api/v1/schedules` — Bus + driver + route assignments

## Data Model

```
Organization
├── Users (owner, dispatcher, driver, auditor)
├── Drivers (license, phone, shifts)
├── Buses (plate, capacity, odometer, fuel type, status)
│   ├── Device (tablet — serial, token, heartbeat, GPS)
│   ├── Fuel Logs
│   └── Maintenance Records
├── Routes
│   ├── Stops (ordered, with zones + GPS)
│   └── Fare Rules (zone-pair or distance-based)
├── Shifts (bus + driver + route + time window)
│   ├── Transactions (individual fares)
│   ├── Passenger Events (boarding/alighting per stop)
│   └── Telemetry Points (GPS breadcrumbs)
└── Schedule Assignments (recurring bus/driver/route plans)
```

## Fleet Optimization Features

- **Passenger flow by hour** — optimize bus frequency per route
- **Route profitability** — revenue per km, passengers per shift
- **Bus profitability** — net revenue after fuel + maintenance costs
- **Fleet utilization** — % of buses running vs idle
- **Driver performance** — shifts, passengers, revenue per driver
- **Fuel efficiency** — km/L tracking per bus
- **Maintenance scheduling** — next-due alerts by km or date
- **Device health** — auto-detect offline tablets, battery monitoring
- **Stale shift detection** — auto-close forgotten shifts

## Quick Start

```bash
cd backend
docker compose up -d          # Postgres + Redis + API
# First run: create org
curl -X POST http://localhost:8000/api/v1/auth/bootstrap \
  -H "Content-Type: application/json" \
  -d '{"org": {"name": "Mi Flota"}, "admin": {"email": "[email]", "password": "[password]", "full_name": "[name]"}}'
```

## Tech Stack
- **Tablet:** Kotlin, Jetpack Compose, Room, Retrofit, USB Serial
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, asyncpg, Alembic
- **Infra:** PostgreSQL 16, Redis 7, Docker Compose

## Status: Prototype — Backend + Tablet Sync Built
