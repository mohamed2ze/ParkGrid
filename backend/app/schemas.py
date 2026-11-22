from datetime import datetime
from typing import Literal
from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    full_name: str
    email: str
    role: Literal["driver", "admin"]
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ReserveRequest(BaseModel):
    vehicle_plate: str | None = Field(default=None, max_length=30)

    @field_validator("vehicle_plate")
    @classmethod
    def normalize_plate(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class ParkingSlotOut(BaseModel):
    id: int
    slot_code: str
    zone: str
    floor: str
    slot_type: Literal["Standard", "EV", "Accessible"]
    status: Literal["Available", "Occupied"]
    updated_at: datetime
    reserved_by_current_user: bool = False
    active_reservation_id: int | None = None
    vehicle_plate: str | None = None


class SlotsSummaryOut(BaseModel):
    total: int
    available: int
    occupied: int
    slots: list[ParkingSlotOut]


class ReservationOut(BaseModel):
    id: int
    user_id: int
    slot_id: int
    slot_code: str
    zone: str
    floor: str
    slot_type: Literal["Standard", "EV", "Accessible"]
    vehicle_plate: str | None
    status: Literal["Active", "Released"]
    reserved_at: datetime
    released_at: datetime | None


class SlotActionResponse(BaseModel):
    message: str
    slot: ParkingSlotOut
    reservation: ReservationOut
