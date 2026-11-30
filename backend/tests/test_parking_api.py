from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
from fastapi.testclient import TestClient
import jwt
import psycopg
import pytest

from app.config import Settings
from app.main import create_app
from app.schema import SCHEMA_AND_SEED_SQL
from app.security import create_access_token, decode_access_token, hash_password, verify_password


def _extract_slot_codes(sql_text: str) -> set[str]:
    return set(re.findall(r"\('([A-Z]-\d{2})'", sql_text))


def test_password_hash_and_verify():
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("scrypt$")
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass123!", hashed) is False
    assert verify_password("StrongPass123!", "invalid-format") is False


def test_jwt_create_and_tamper_rejection():
    settings = Settings(
        app_env="test",
        database_url="postgresql://unused:unused@localhost:5432/unused",
        jwt_secret="unit-test-secret-with-sufficient-entropy-32b",
        jwt_algorithm="HS256",
        jwt_expire_minutes=30,
        cors_origins=["http://localhost:3000"],
        auto_migrate=False,
        db_pool_min_size=1,
        db_pool_max_size=2,
    )
    token = create_access_token(user_id=42, email="driver@example.com", role="driver", settings=settings)
    payload = decode_access_token(token, settings)
    assert payload["sub"] == "42"
    assert payload["email"] == "driver@example.com"
    assert payload["role"] == "driver"

    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(tampered, settings)


def test_schema_and_db_init_seed_slots_match():
    init_sql_path = Path(__file__).resolve().parents[2] / "db" / "init.sql"
    init_sql = init_sql_path.read_text(encoding="utf-8")
    assert _extract_slot_codes(init_sql) == _extract_slot_codes(SCHEMA_AND_SEED_SQL)
    assert len(_extract_slot_codes(SCHEMA_AND_SEED_SQL)) == 12


@pytest.fixture()
def pg_client():
    db_url = os.getenv("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL is not set for PostgreSQL integration tests")

    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS reservations, parking_slots, users CASCADE;")

    settings = Settings(
        app_env="test",
        database_url=db_url,
        jwt_secret="integration-test-secret-with-sufficient-entropy",
        jwt_algorithm="HS256",
        jwt_expire_minutes=60,
        cors_origins=["http://localhost:3000"],
        auto_migrate=True,
        db_pool_min_size=2,
        db_pool_max_size=12,
    )
    app = create_app(settings_override=settings)
    with TestClient(app) as client:
        yield client


def _register_and_headers(client: TestClient, full_name: str, email: str, password: str = "Password123!") -> dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_seeded_slots(pg_client: TestClient):
    health = pg_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["database"] == "connected"

    slots_resp = pg_client.get("/api/slots")
    assert slots_resp.status_code == 200
    data = slots_resp.json()
    assert data["total"] == 12
    assert data["available"] == 12
    assert data["occupied"] == 0
    assert all(slot["status"] == "Available" for slot in data["slots"])


def test_auth_lifecycle_and_duplicate_email(pg_client: TestClient):
    reg = pg_client.post(
        "/api/auth/register",
        json={"full_name": "Mohamed Amin", "email": "Mohamed@Example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["email"] == "mohamed@example.com"

    dup = pg_client.post(
        "/api/auth/register",
        json={"full_name": "Mohamed Amin", "email": "mohamed@example.com", "password": "Password123!"},
    )
    assert dup.status_code == 409

    bad_login = pg_client.post(
        "/api/auth/login",
        json={"email": "mohamed@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    good_login = pg_client.post(
        "/api/auth/login",
        json={"email": "mohamed@example.com", "password": "Password123!"},
    )
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]

    me = pg_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "Mohamed Amin"


def test_reservation_transitions_and_authorization_failures(pg_client: TestClient):
    slots = pg_client.get("/api/slots").json()["slots"]
    slot_id = slots[0]["id"]

    # Unauthenticated reserve/release/my-reservations rejected with 401
    assert pg_client.post(f"/api/slots/{slot_id}/reserve").status_code == 401
    assert pg_client.post(f"/api/slots/{slot_id}/release").status_code == 401
    assert pg_client.get("/api/reservations/my").status_code == 401

    owner_headers = _register_and_headers(pg_client, "Youssef Hamdy", "youssef@example.com")
    other_headers = _register_and_headers(pg_client, "Noureen Alaa", "noureen@example.com")

    # Reserve Available -> Occupied
    reserve_resp = pg_client.post(
        f"/api/slots/{slot_id}/reserve",
        headers=owner_headers,
        json={"vehicle_plate": "cai-1234"},
    )
    assert reserve_resp.status_code == 200
    body = reserve_resp.json()
    assert body["slot"]["status"] == "Occupied"
    assert body["slot"]["reserved_by_current_user"] is True
    assert body["reservation"]["status"] == "Active"
    assert body["reservation"]["vehicle_plate"] == "CAI-1234"

    # Second user sees slot as Occupied without leaking owner's vehicle plate
    other_slots = pg_client.get("/api/slots", headers=other_headers).json()
    assert other_slots["available"] == 11
    assert other_slots["occupied"] == 1
    target_slot = next(s for s in other_slots["slots"] if s["id"] == slot_id)
    assert target_slot["status"] == "Occupied"
    assert target_slot["reserved_by_current_user"] is False
    assert target_slot["vehicle_plate"] is None

    # Reserving an Occupied slot returns 409 Conflict
    conflict_resp = pg_client.post(f"/api/slots/{slot_id}/reserve", headers=other_headers)
    assert conflict_resp.status_code == 409

    # Another user releasing a slot they do not own returns 403 Forbidden
    forbidden_resp = pg_client.post(f"/api/slots/{slot_id}/release", headers=other_headers)
    assert forbidden_resp.status_code == 403

    # Owner releases Occupied -> Available
    release_resp = pg_client.post(f"/api/slots/{slot_id}/release", headers=owner_headers)
    assert release_resp.status_code == 200
    rel_body = release_resp.json()
    assert rel_body["slot"]["status"] == "Available"
    assert rel_body["reservation"]["status"] == "Released"
    assert rel_body["reservation"]["released_at"] is not None

    # Releasing an already Available slot returns 409 Conflict
    double_release = pg_client.post(f"/api/slots/{slot_id}/release", headers=owner_headers)
    assert double_release.status_code == 409

    # History visible under /api/reservations/my
    history = pg_client.get("/api/reservations/my", headers=owner_headers).json()
    assert len(history) == 1
    assert history[0]["status"] == "Released"


def test_concurrent_reservation_race_allows_only_one_winner(pg_client: TestClient):
    slots = pg_client.get("/api/slots").json()["slots"]
    target_slot_id = slots[1]["id"]

    user_headers = [
        _register_and_headers(pg_client, f"Driver {idx}", f"driver{idx}@example.com")
        for idx in range(8)
    ]

    def attempt_reserve(headers: dict[str, str]) -> int:
        resp = pg_client.post(f"/api/slots/{target_slot_id}/reserve", headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=8) as executor:
        statuses = list(executor.map(attempt_reserve, user_headers))

    assert statuses.count(200) == 1
    assert statuses.count(409) == 7
