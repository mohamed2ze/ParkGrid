# Mini Smart Parking Management System — Project Report

## 1. Team Information

| Full Name | Student ID | Role Tier | Primary Area |
| --- | --- | --- | --- |
| **Mohamed Amin** | `202303372` | Core Architecture & Orchestration | Backend auth & concurrency-safe slot state transitions, DB pooling, Docker Compose & Kubernetes manifests |
| **Youssef Hamdy** | `202304065` | Data, Integration & Testing | PostgreSQL schema & seed data, Frontend API client & Nginx proxy, Frontend Dockerfile, automated API/concurrency tests |
| **Noureen Alaa** | `202200140` | UI Presentation & Report Structure | Frontend UI layout & styling, `.env.example` documentation, report structure & project overview |

- **Project Title:** Mini Smart Parking Management System
- **Architecture:** Three-Tier Containerized Web Application (React/Nginx Frontend + FastAPI Backend + PostgreSQL 17 Database)

---

## 2. Project Overview & Main Concept

The **Mini Smart Parking Management System** is a containerized web application that lets drivers inspect live parking slot availability, register or sign in, reserve an `Available` slot, and release that slot when leaving.

The core domain rule enforces deterministic, concurrency-safe state transitions on every parking slot:

- **Initial State:** 12 seeded slots across `Zone A` (`A-01`–`A-04`), `Zone B` (`B-01`–`B-04`), and `EV Bay` (`E-01`–`E-04`) begin in the `Available` state.
- **Reservation (`Available` → `Occupied`):** When an authenticated user reserves an `Available` slot, the backend atomically marks the slot `Occupied` and records an `Active` reservation linked to that user. Subsequent attempts by any user to reserve the same slot return HTTP `409 Conflict`.
- **Release (`Occupied` → `Available`):** Only the user who owns the active reservation (or an `admin` user) may release the slot. Releasing marks the reservation `Released` with a `released_at` timestamp and returns the slot to `Available`. Non-owners receive HTTP `403 Forbidden`, and unauthenticated callers receive HTTP `401 Unauthorized`.

---

## 3. Project Implementation

### 3.1 Main Development Steps

1. **System Design & Schema Modeling:** Defined the 3-tier component boundaries (`Frontend`, `Backend`, `Database`), state-transition rules, and relational schema (`users`, `parking_slots`, `reservations`) with a partial unique index to guarantee at most one `Active` reservation per slot.
2. **Database Setup & Seed Script:** Implemented idempotent SQL schema creation and 12 initial parking slot records in `db/init.sql`, mirrored by an advisory-locked startup initializer in `backend/app/schema.py` and `backend/app/db.py`.
3. **Backend API & Concurrency Control:** Built the FastAPI application (`backend/app/main.py`) with salted `scrypt` password hashing, HS256 JWT authentication (`backend/app/security.py`, `backend/app/routes/auth.py`), and row-locked reservation transactions (`SELECT ... FOR UPDATE`) in `backend/app/services/parking_service.py`.
4. **Frontend UI & Reverse Proxy:** Built the React + Vite interface (`frontend/src/App.jsx`, `AuthCard.jsx`, `ParkingGrid.jsx`, `ReservationsPanel.jsx`), typed HTTP client (`frontend/src/api/client.js`), and Nginx static/API proxy (`frontend/nginx.conf`).
5. **Containerization with Docker & Compose:** Created `backend/Dockerfile`, multi-stage `frontend/Dockerfile`, `.env.example`, and `docker-compose.yml` with isolated bridge networks, named persistent storage, and container healthchecks.
6. **Kubernetes Orchestration Manifests:** Authored `k8s/` manifests (`Namespace`, `ConfigMap`, `Secret` template, `PersistentVolumeClaim`, `Deployments`, `ClusterIP`/`NodePort` `Services`) for local deployment on Docker Desktop Kubernetes.
7. **Verification:** Executed unit tests, real PostgreSQL 17 integration and 8-thread concurrency race tests, Compose network-isolation and container-restart persistence tests, and live browser UI verification.

### 3.2 Component Descriptions

#### Frontend (`frontend/`)
- **Technology:** React 19 + Vite 6 bundled into static assets and served by `nginx:1.27-alpine`.
- **Responsibilities:**
  - Displays live occupancy counters (`Total Slots`, `Available Now`, `Occupied`, `Your Active Spots`) and API/database connection status.
  - Provides **Sign In** and **Register** tabs (`frontend/src/components/AuthCard.jsx`) with client-side validation and error banners.
  - Renders the filterable parking slot grid (`frontend/src/components/ParkingGrid.jsx`) by status (`Available`/`Occupied`) and zone (`Zone A`, `Zone B`, `EV Bay`), plus an optional vehicle plate input.
  - Shows a **My Reservations** history table (`frontend/src/components/ReservationsPanel.jsx`) listing active and released slots.
  - Communicates exclusively with the Backend via relative `/api/*` HTTP calls (`frontend/src/api/client.js`), routed internally by Nginx (`proxy_pass http://backend:8000/api/`).

#### Backend (`backend/`)
- **Technology:** Python 3.12 + FastAPI + Uvicorn + Psycopg 3 (`psycopg-pool`) + PyJWT.
- **Responsibilities:**
  - **Health & Readiness:** `GET /api/health` runs `SELECT 1` against PostgreSQL and returns HTTP `200` when ready or `503` if the database is unreachable.
  - **Authentication (`backend/app/routes/auth.py`):**
    - `POST /api/auth/register`: Normalizes email, hashes password using salted `hashlib.scrypt` (`N=16384, r=8, p=1`), inserts into `users`, and returns a signed JWT (`409` on duplicate email).
    - `POST /api/auth/login`: Verifies password hash in constant time via `hmac.compare_digest` and issues a Bearer JWT (`401` on invalid credentials).
    - `GET /api/auth/me`: Validates Bearer token and returns current user details.
  - **Parking & Reservations (`backend/app/routes/slots.py`, `backend/app/services/parking_service.py`):**
    - `GET /api/slots`: Returns slot totals and individual slot records, computing `reserved_by_current_user` when authenticated while hiding other drivers' plates and reservation IDs.
    - `POST /api/slots/{slot_id}/reserve`: Locks the target `parking_slots` row with `FOR UPDATE`, verifies `status == 'Available'`, updates the slot to `Occupied`, and inserts an `Active` row in `reservations` inside one transaction.
    - `POST /api/slots/{slot_id}/release`: Locks `parking_slots` (`FOR UPDATE`) then locks the `Active` `reservations` row (`FOR UPDATE`), verifies ownership (`user_id == current_user.id` or `admin`), marks the reservation `Released`, and sets the slot back to `Available`. Consistent lock order (`parking_slots` → `reservations`) prevents deadlocks.
    - `GET /api/reservations/my`: Returns the caller's reservations ordered with active entries first.

#### Database (`db/init.sql` & PostgreSQL 17)
- **Technology:** PostgreSQL 17 (`postgres:17-alpine`).
- **Tables & Constraints:**
  - `users (id, full_name, email UNIQUE, password_hash, role CHECK IN ('driver','admin'), created_at)`
  - `parking_slots (id, slot_code UNIQUE, zone, floor, slot_type CHECK IN ('Standard','EV','Accessible'), status CHECK IN ('Available','Occupied'), updated_at)`
  - `reservations (id, user_id FK -> users, slot_id FK -> parking_slots, vehicle_plate, status CHECK IN ('Active','Released'), reserved_at, released_at)`
  - **Partial Unique Index (`idx_reservations_one_active_per_slot`):** `ON reservations (slot_id) WHERE status = 'Active'` enforces single-occupancy at the database engine level even under concurrent transactions.

---

## 4. Dockerfiles, Docker Compose, and Runtime Configuration

### 4.1 Dockerfiles

- **Backend (`backend/Dockerfile`):** Uses `python:3.12-slim`, sets `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1`, installs pinned dependencies from `requirements.txt` with `--no-cache-dir`, creates and switches to a non-root user (`appuser`), exposes port `8000`, defines a Python `urllib.request` `HEALTHCHECK` against `/api/health`, and launches `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- **Frontend (`frontend/Dockerfile`):** Uses a two-stage build:
  1. `node:22-alpine` (`AS builder`) installs deterministic dependencies via `npm ci` and runs `npm run build` to produce static assets in `/app/dist`.
  2. `nginx:1.27-alpine` copies `nginx.conf` to `/etc/nginx/conf.d/default.conf`, copies only `/app/dist` into `/usr/share/nginx/html`, exposes port `80`, and runs a `HEALTHCHECK` against `/healthz`. This keeps Node/npm build tools out of the final runtime image.

### 4.2 Docker Compose (`docker-compose.yml`)

`docker-compose.yml` wires three services (`db`, `backend`, `frontend`) with dependency ordering (`condition: service_healthy`):

1. **Containers & Healthchecks:**

    - `smart-parking-db`: `postgres:17-alpine`, checked every 5s via `pg_isready`.
    - `smart-parking-backend`: built from `./backend`, starts only after `db` is healthy, checked every 10s on `http://127.0.0.1:8000/api/health`, bound to `127.0.0.1:8000:8000`.
    - `smart-parking-frontend`: built from `./frontend`, starts only after `backend` is healthy, checked every 10s inside the container on `http://127.0.0.1/healthz` (port `80`), bound to `127.0.0.1:3000:80`.

2. **Volumes:**

    - Named volume `smart_parking_postgres_data` mounted to `/var/lib/postgresql/data` preserves users, slot statuses, and reservation records across `docker compose down` and `docker compose up -d`.
    - Read-only bind mount `./db/init.sql:/docker-entrypoint-initdb.d/01-init.sql:ro` runs initial DDL and seed inserts on first cluster initialization.

3. **Networking:**

    - `smart_parking_frontend_net` (`driver: bridge`) connects `frontend` and `backend`.
    - `smart_parking_backend_net` (`driver: bridge`, `internal: true`) connects `backend` and `db`. Because `frontend` is not attached to `backend_net` and `db` publishes no host port, the frontend container cannot reach PostgreSQL directly (`nc -z db 5432` fails DNS resolution).

4. **Environment Variables:**

    - `.env.example` documents `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT`, `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES`, and `APP_ENV`.
    - `docker-compose.yml` reads `.env` values via `${VAR:-default}` syntax with safe local-development defaults and keeps real secrets out of version control.

---

## 5. Docker Desktop Kubernetes Deployment

The `k8s/` directory adapts the three-tier architecture for local orchestration on **Docker Desktop Kubernetes**:

| Manifest File | Resource Type | Key Configuration |
| --- | --- | --- |
| `k8s/00-namespace.yaml` | `Namespace` | Isolates all resources inside namespace `smart-parking` |
| `k8s/01-configmap.yaml` | `ConfigMap` | Non-secret runtime config (`POSTGRES_HOST=postgres`, `POSTGRES_PORT=5432`, `POSTGRES_DB=smart_parking`, `JWT_ALGORITHM=HS256`, `AUTO_MIGRATE=true`) |
| `k8s/templates/02-secret.example.yaml` | `Secret` (template) | Template for `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `JWT_SECRET` (kept outside auto-applied root so real credentials stay out of Git) |
| `k8s/03-postgres-pvc.yaml` | `PersistentVolumeClaim` | `ReadWriteOnce`, `1Gi` storage request bound by Docker Desktop's default storage provisioner |
| `k8s/04-postgres-deployment.yaml` | `Deployment` | `replicas: 1`, `strategy.type: Recreate` (avoids multi-pod lock on RWO PVC), `subPath: pgdata`, `pg_isready` probes |
| `k8s/05-postgres-service.yaml` | `Service` | `ClusterIP` on port `5432` exposing internal DNS `postgres` |
| `k8s/06-backend-deployment.yaml` | `Deployment` | `replicas: 2`, `imagePullPolicy: IfNotPresent` (`smart-parking-backend:1.0.0`), `envFrom` ConfigMap + Secret, HTTP probes on `/api/health` |
| `k8s/07-backend-service.yaml` | `Service` | `ClusterIP` on port `8000` exposing internal DNS `backend` to Nginx |
| `k8s/08-frontend-deployment.yaml` | `Deployment` | `replicas: 2`, `imagePullPolicy: IfNotPresent` (`smart-parking-frontend:1.0.0`), HTTP probes on `/healthz` |
| `k8s/09-frontend-service.yaml` | `Service` | `NodePort` mapping cluster port `80` to `http://localhost:30080` |

Running `replicas: 2` on `backend` demonstrates stateless horizontal scaling: JWT authentication requires no server session memory, startup DDL/seeding serializes via `pg_advisory_xact_lock`, and concurrent reservations serialize safely in PostgreSQL via `SELECT ... FOR UPDATE`.

---

## 6. Main Docker & Kubernetes Commands Used

### Docker & Docker Compose Commands
```bash
# Build images and start all 3 containers in detached mode
docker compose up --build -d

# Inspect container status and health checks
docker compose ps

# Follow service logs
docker compose logs -f backend

# Verify internal network isolation (frontend reaches backend, cannot reach db)
docker exec smart-parking-frontend wget -qO- http://backend:8000/api/health
docker exec smart-parking-frontend sh -c "nc -z -w 2 db 5432"

# Stop stack while preserving PostgreSQL named volume
docker compose down

# Restart stack and verify persisted data survived
docker compose up -d
```

### Kubernetes Commands (Docker Desktop)
```bash
# Build local images with tags referenced in k8s/ manifests
docker build -t smart-parking-backend:1.0.0 ./backend
docker build -t smart-parking-frontend:1.0.0 ./frontend

# Create namespace and Secret before applying Deployments
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-configmap.yaml
kubectl apply -f k8s/templates/02-secret.example.yaml

# Apply PVC, Deployments, and Services
kubectl apply -f k8s/

# Watch rollout and verify pods, services, and PVC binding
kubectl -n smart-parking rollout status deployment/postgres
kubectl -n smart-parking rollout status deployment/backend
kubectl -n smart-parking rollout status deployment/frontend
kubectl -n smart-parking get pods,svc,pvc

# Test live Kubernetes endpoint via NodePort
curl -s http://localhost:30080/api/health
```

---

## 7. Verification Results

- **Automated Backend Tests (`backend/tests/test_parking_api.py`):** Executed `pytest` against a live `postgres:17-alpine` container (`7 passed` in `2.33s`):
  - Password hashing/verification (`scrypt`) and JWT tamper rejection.
  - Seed parity between `db/init.sql` and `backend/app/schema.py` (12 slots).
  - `/api/health`, `/api/slots`, user registration, duplicate email (`409`), wrong password (`401`), and `/api/auth/me`.
  - Unauthenticated reserve/release rejection (`401`), `Available` → `Occupied` transition, double-reserve conflict (`409`), non-owner release rejection (`403`), owner release (`Occupied` → `Available`), and double-release rejection (`409`).
  - **Concurrency race test:** 8 concurrent threads attempting to reserve the same slot resulted in exactly `1` HTTP `200` and `7` HTTP `409` responses.
- **Docker Compose & Persistence Verification:**
  - `docker compose config --quiet` passed, and `docker compose up --build -d` built both images and brought `smart-parking-db`, `smart-parking-backend`, and `smart-parking-frontend` up with healthy status.
  - Verified Nginx reverse proxy (`/api/*` via `http://127.0.0.1:3000`), direct backend health (`http://127.0.0.1:8000/api/health`), and confirmed `smart-parking-frontend` reached `backend:8000` while `db:5432` remained isolated on `smart_parking_backend_net` (`nc -z -w 2 db 5432` failed DNS resolution).
  - Verified PostgreSQL persistence across `docker compose down` and `docker compose up -d`: registered user login, active `Occupied` slot status, and vehicle plate remained intact across restart.
- **Docker Desktop Kubernetes Verification:**
  - Verified static manifest validity (`kubectl apply --dry-run=client -f k8s/` and Python YAML reference checks across all 10 resources).
  - Verified live deployment in namespace `smart-parking` on Docker Desktop Kubernetes (`kubectl -n smart-parking rollout status` succeeded for `postgres` `1/1`, `backend` `2/2`, and `frontend` `2/2`; `postgres-pvc` `Bound` `1Gi` `RWO`; NodePort `30080` active).
  - Verified live NodePort endpoints (`http://localhost:30080/healthz` → `ok`, `http://localhost:30080/api/health` → `{"status":"ok","database":"connected","env":"kubernetes"}`, and `http://localhost:30080/api/slots` → `12` available slots).
- **Browser UI Verification:** Tested both Compose (`http://127.0.0.1:3000`) and live Kubernetes NodePort (`http://localhost:30080`) in headless Chromium across desktop (`1280×800`) and mobile (`375×812`) viewports with `0` console errors, `0` HTTP 4xx/5xx failures, and `0` horizontal overflow during UI registration, slot reservation (`A-02` → `Reserved by You`), and slot release (`A-02` → `Available`).

---

## 8. Individual Contributions

### Mohamed Amin (`202303372`) — Core Architecture, Backend Security & Container/Kubernetes Orchestration
- Designed the three-tier system architecture, REST API contracts, and concurrency-safe slot state transition model (`Available` ↔ `Occupied`).
- Implemented backend configuration (`backend/app/config.py`), resilient PostgreSQL connection pooling with startup retries and `pg_advisory_xact_lock` schema initialization (`backend/app/db.py`), salted `scrypt` password hashing and JWT authentication (`backend/app/security.py`, `backend/app/dependencies.py`, `backend/app/routes/auth.py`).
- Implemented row-locked reservation and release transactions (`SELECT ... FOR UPDATE` with consistent `parking_slots` → `reservations` lock order) and ownership checks in `backend/app/services/parking_service.py` and `backend/app/routes/slots.py`.
- Authored `backend/Dockerfile`, `docker-compose.yml` (dual-network isolation, named volume `smart_parking_postgres_data`, healthchecks, dependency conditions), and all Kubernetes manifests under `k8s/` (`Namespace`, `ConfigMap`, `Secret` template, `PersistentVolumeClaim`, `Deployments`, `ClusterIP`/`NodePort` `Services`).

### Youssef Hamdy (`202304065`) — Database Schema, API Integration & Verification
- Created the PostgreSQL database schema, foreign-key relations, partial unique index (`idx_reservations_one_active_per_slot`), and 12-slot seed script (`db/init.sql`, mirrored in `backend/app/schema.py`).
- Built the Frontend HTTP client (`frontend/src/api/client.js`) handling Bearer JWT persistence, normalized error parsing, and calls to `/api/auth/*`, `/api/slots`, and `/api/reservations/my`.
- Integrated the `ReservationsPanel` component (`frontend/src/components/ReservationsPanel.jsx`) and stateful workspace synchronization in `frontend/src/App.jsx`.
- Authored the multi-stage `frontend/Dockerfile` and `frontend/nginx.conf` reverse-proxy routing (`/api/` → `http://backend:8000/api/`), and built the `pytest` unit, PostgreSQL integration, and 8-thread concurrency race test suite (`backend/tests/test_parking_api.py`).

### Noureen Alaa (`202200140`) — UI Presentation, Documentation & Report Structure
- Designed and implemented the user-facing React UI components: login/registration view (`frontend/src/components/AuthCard.jsx`), parking slot status grid and Reserve/Release controls (`frontend/src/components/ParkingGrid.jsx`), and top navigation/KPI summary layout (`frontend/src/App.jsx`).
- Authored the responsive stylesheet (`frontend/src/styles.css`) providing accessible form labels, keyboard focus indicators, color-coded slot states (`Available`, `Reserved by You`, `Occupied`), and mobile responsiveness.
- Documented configuration variables in `.env.example` and usage instructions in `README.md`, and organized the Project Report structure, Team Information, Project Overview, and Individual Contributions sections.
