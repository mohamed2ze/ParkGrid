# ParkGrid

A containerized three-tier web application for viewing live parking slot availability, reserving `Available` slots (`Available` → `Occupied`), and releasing reserved slots (`Occupied` → `Available`).

## Team

| Student Name | Student ID | Primary Focus |
| --- | --- | --- |
| Mohamed Amin | `202303372` | Kubernetes stateful/backend orchestration (`k8s/03`–`07`), `backend/Dockerfile` (`appuser`), backend runtime resilience, JWT security & concurrency-safe slot transactions |
| Youssef Hamdy | `202304065` | `docker-compose.yml` multi-network isolation (`parkgrid_frontend_net` / `parkgrid_backend_net`), `parkgrid_postgres_data` volume & `service_healthy` ordering, `db/init.sql`, container & K8s verification |
| Noureen Alaa | `202200140` | Multi-stage `frontend/Dockerfile` (`node:22-alpine` → `nginx:1.27-alpine`), `frontend/nginx.conf`, K8s frontend exposure & cluster config (`k8s/00`–`02`, `08`–`09`), `.env.example`, `.dockerignore`, & cloud runbooks |

## Architecture

- **Frontend (`frontend/`)**: React + Vite SPA served by Nginx (`nginx:1.27-alpine`), reverse-proxying `/api/*` requests to the backend over the internal container network.
- **Backend (`backend/`)**: FastAPI + Uvicorn + Psycopg 3 REST API handling registration/login (salted `scrypt` password hashing + HS256 JWT) and concurrency-safe slot transitions (`SELECT ... FOR UPDATE` transactions + partial unique index).
- **Database (`db/init.sql`)**: PostgreSQL 17 (`postgres:17-alpine`) persisting `users`, `parking_slots`, and `reservations`, seeded with 12 parking slots across `Zone A`, `Zone B`, and `EV Bay`.

## Quick Start with Docker Compose

1. Optionally copy `.env.example` to `.env` and customize values (safe local-dev defaults are built into `docker-compose.yml`):

   ```bash
   cp .env.example .env
   ```

2. Build and start all services:

   ```bash
   docker compose up --build -d
   ```

3. Verify container health and open the app:
   - Frontend UI: `http://localhost:3000`
   - Backend API health: `http://localhost:8000/api/health`
   - Backend OpenAPI docs: `http://localhost:8000/api/docs`

   ```bash
   docker compose ps
   curl -s http://localhost:3000/api/health
   ```

4. Stop services while keeping database data in the named volume (`parkgrid_postgres_data`):

   ```bash
   docker compose down
   ```

   To remove the database volume as well (destroys persisted rows):

   ```bash
   docker compose down -v
   ```

## API Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Verifies API and PostgreSQL connectivity |
| `POST` | `/api/auth/register` | Public | Registers a driver account and returns JWT |
| `POST` | `/api/auth/login` | Public | Authenticates user and returns JWT |
| `GET` | `/api/auth/me` | Bearer JWT | Returns current user profile |
| `GET` | `/api/slots` | Optional JWT | Lists slots, counts (`total`, `available`, `occupied`), and ownership flags |
| `POST` | `/api/slots/{slot_id}/reserve` | Bearer JWT | Atomically reserves an `Available` slot (`Available` → `Occupied`) |
| `POST` | `/api/slots/{slot_id}/release` | Bearer JWT | Releases an `Occupied` slot owned by the caller (`Occupied` → `Available`) |
| `GET` | `/api/reservations/my` | Bearer JWT | Lists the caller's active and released reservations |

## Running Automated Tests

Run unit + real PostgreSQL integration & concurrency tests using an isolated PostgreSQL test container:

```bash
docker run -d --name parkgrid-test-db \
  -e POSTGRES_DB=parkgrid_test \
  -e POSTGRES_USER=parking_test \
  -e POSTGRES_PASSWORD=parking_test_pass \
  -p 127.0.0.1:5439:5432 \
  postgres:17-alpine

TEST_DATABASE_URL="postgresql://parking_test:parking_test_pass@127.0.0.1:5439/parkgrid_test" \
  backend/.venv/bin/pytest backend/tests -v

docker rm -f parkgrid-test-db
```

## Docker Desktop Kubernetes Deployment

Enable Kubernetes in Docker Desktop (**Settings → Kubernetes → Enable Kubernetes**), verify the context (`kubectl config use-context docker-desktop`), then run:

```bash
# 1. Build local images visible to Docker Desktop Kubernetes
docker build -t parkgrid-backend:1.0.0 ./backend
docker build -t parkgrid-frontend:1.0.0 ./frontend

# 2. Create namespace, ConfigMap, PVC, Deployments, and Services
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-configmap.yaml

# 3. Create Secret (recommended: supply your own values, or apply the local dev template)
kubectl create secret generic parkgrid-secret -n parkgrid \
  --from-literal=POSTGRES_USER=parking_user \
  --from-literal=POSTGRES_PASSWORD=change_this_local_dev_password \
  --from-literal=JWT_SECRET=change_this_to_a_long_random_local_dev_secret
# Or for quick local lab testing:
# kubectl apply -f k8s/templates/02-secret.example.yaml

# 4. Deploy Database, Backend, and Frontend
kubectl apply -f k8s/

# 5. Verify rollout and access via NodePort 30080
kubectl -n parkgrid rollout status deployment/postgres
kubectl -n parkgrid rollout status deployment/backend
kubectl -n parkgrid rollout status deployment/frontend
kubectl -n parkgrid get pods,svc,pvc
curl -s http://localhost:30080/api/health
```
