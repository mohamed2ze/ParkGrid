from fastapi import APIRouter, Depends, HTTPException, status
from psycopg import Connection
from psycopg.errors import UniqueViolation

from app.config import Settings
from app.dependencies import get_current_user, get_db_conn, get_settings
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserOut
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    conn: Connection = Depends(get_db_conn),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Create a new driver account and return an initial JWT access token."""
    normalized_email = payload.email.strip().lower()
    password_hash = hash_password(payload.password)

    try:
        with conn.transaction():
            user = conn.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'driver')
                RETURNING id, full_name, email, role, created_at
                """,
                (payload.full_name, normalized_email, password_hash),
            ).fetchone()
    except UniqueViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc

    token = create_access_token(
        user_id=user["id"],
        email=user["email"],
        role=user["role"],
        settings=settings,
    )
    return AuthResponse(access_token=token, user=UserOut(**user))


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    conn: Connection = Depends(get_db_conn),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate an existing user and return a JWT access token."""
    normalized_email = payload.email.strip().lower()
    user = conn.execute(
        """
        SELECT id, full_name, email, password_hash, role, created_at
        FROM users
        WHERE email = %s
        """,
        (normalized_email,),
    ).fetchone()

    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    token = create_access_token(
        user_id=user["id"],
        email=user["email"],
        role=user["role"],
        settings=settings,
    )
    user_out = UserOut(
        id=user["id"],
        full_name=user["full_name"],
        email=user["email"],
        role=user["role"],
        created_at=user["created_at"],
    )
    return AuthResponse(access_token=token, user=user_out)


@router.get("/me", response_model=UserOut)
def read_me(current_user: dict = Depends(get_current_user)) -> UserOut:
    """Return the currently authenticated user profile."""
    return UserOut(**current_user)
