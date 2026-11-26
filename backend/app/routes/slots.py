from typing import Literal
from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, status
from psycopg import Connection

from app.dependencies import get_current_user, get_db_conn, get_optional_user
from app.schemas import (
    ReservationOut,
    ReserveRequest,
    SlotActionResponse,
    SlotsSummaryOut,
)
from app.services.parking_service import (
    NotReservationOwnerError,
    SlotAlreadyOccupiedError,
    SlotNotFoundError,
    SlotNotOccupiedError,
    list_slots,
    list_user_reservations,
    release_slot,
    reserve_slot,
)

router = APIRouter(prefix="/api", tags=["Parking Slots & Reservations"])


@router.get("/slots", response_model=SlotsSummaryOut)
def get_slots(
    status_filter: Literal["Available", "Occupied"] | None = Query(default=None, alias="status"),
    zone: str | None = Query(default=None, max_length=40),
    current_user: dict | None = Depends(get_optional_user),
    conn: Connection = Depends(get_db_conn),
) -> SlotsSummaryOut:
    """List parking slots and live occupancy totals."""
    user_id = current_user["id"] if current_user else None
    user_role = current_user["role"] if current_user else None
    return list_slots(
        conn,
        current_user_id=user_id,
        current_user_role=user_role,
        status_filter=status_filter,
        zone_filter=zone.strip() if zone else None,
    )


@router.post("/slots/{slot_id}/reserve", response_model=SlotActionResponse)
def reserve_parking_slot(
    slot_id: int = Path(..., ge=1),
    payload: ReserveRequest | None = Body(default=None),
    current_user: dict = Depends(get_current_user),
    conn: Connection = Depends(get_db_conn),
) -> SlotActionResponse:
    """Reserve an available parking slot for the authenticated user."""
    vehicle_plate = payload.vehicle_plate if payload else None
    try:
        slot_out, reservation_out = reserve_slot(
            conn,
            slot_id=slot_id,
            user_id=current_user["id"],
            vehicle_plate=vehicle_plate,
        )
    except SlotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SlotAlreadyOccupiedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return SlotActionResponse(
        message=f"Slot {slot_out.slot_code} reserved successfully",
        slot=slot_out,
        reservation=reservation_out,
    )


@router.post("/slots/{slot_id}/release", response_model=SlotActionResponse)
def release_parking_slot(
    slot_id: int = Path(..., ge=1),
    current_user: dict = Depends(get_current_user),
    conn: Connection = Depends(get_db_conn),
) -> SlotActionResponse:
    """Release an occupied parking slot owned by the authenticated user."""
    try:
        slot_out, reservation_out = release_slot(
            conn,
            slot_id=slot_id,
            user_id=current_user["id"],
            user_role=current_user["role"],
        )
    except SlotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SlotNotOccupiedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except NotReservationOwnerError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    return SlotActionResponse(
        message=f"Slot {slot_out.slot_code} released and marked Available",
        slot=slot_out,
        reservation=reservation_out,
    )


@router.get("/reservations/my", response_model=list[ReservationOut])
def get_my_reservations(
    current_user: dict = Depends(get_current_user),
    conn: Connection = Depends(get_db_conn),
) -> list[ReservationOut]:
    """Return active and historical reservations for the authenticated user."""
    return list_user_reservations(conn, user_id=current_user["id"])
