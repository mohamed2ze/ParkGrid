from psycopg import Connection
from psycopg.errors import UniqueViolation

from app.schemas import ParkingSlotOut, ReservationOut, SlotsSummaryOut


class ParkingDomainError(Exception):
    """Base domain exception for parking slot transitions."""


class SlotNotFoundError(ParkingDomainError):
    """Raised when the requested parking slot does not exist."""


class SlotAlreadyOccupiedError(ParkingDomainError):
    """Raised when attempting to reserve an already occupied parking slot."""


class SlotNotOccupiedError(ParkingDomainError):
    """Raised when attempting to release an available parking slot."""


class NotReservationOwnerError(ParkingDomainError):
    """Raised when a user tries to release a slot reserved by someone else."""


def _build_slot_out(
    row: dict,
    *,
    current_user_id: int | None,
    current_user_role: str | None,
) -> ParkingSlotOut:
    active_user_id = row.get("active_user_id")
    is_owner = (
        current_user_id is not None
        and active_user_id is not None
        and active_user_id == current_user_id
    )
    can_view_reservation = is_owner or current_user_role == "admin"

    return ParkingSlotOut(
        id=row["id"],
        slot_code=row["slot_code"],
        zone=row["zone"],
        floor=row["floor"],
        slot_type=row["slot_type"],
        status=row["status"],
        updated_at=row["updated_at"],
        reserved_by_current_user=is_owner,
        active_reservation_id=row.get("active_reservation_id") if can_view_reservation else None,
        vehicle_plate=row.get("vehicle_plate") if can_view_reservation else None,
    )


def list_slots(
    conn: Connection,
    *,
    current_user_id: int | None = None,
    current_user_role: str | None = None,
    status_filter: str | None = None,
    zone_filter: str | None = None,
) -> SlotsSummaryOut:
    """List parking slots with live occupancy counts and ownership markers."""
    rows = conn.execute(
        """
        SELECT
            ps.id,
            ps.slot_code,
            ps.zone,
            ps.floor,
            ps.slot_type,
            ps.status,
            ps.updated_at,
            r.id AS active_reservation_id,
            r.user_id AS active_user_id,
            r.vehicle_plate
        FROM parking_slots ps
        LEFT JOIN reservations r
            ON r.slot_id = ps.id AND r.status = 'Active'
        ORDER BY ps.slot_code ASC
        """
    ).fetchall()

    total = len(rows)
    available = sum(1 for row in rows if row["status"] == "Available")
    occupied = total - available

    filtered_rows = rows
    if status_filter:
        filtered_rows = [row for row in filtered_rows if row["status"] == status_filter]
    if zone_filter:
        filtered_rows = [row for row in filtered_rows if row["zone"] == zone_filter]

    slots = [
        _build_slot_out(
            row,
            current_user_id=current_user_id,
            current_user_role=current_user_role,
        )
        for row in filtered_rows
    ]
    return SlotsSummaryOut(
        total=total,
        available=available,
        occupied=occupied,
        slots=slots,
    )


def reserve_slot(
    conn: Connection,
    *,
    slot_id: int,
    user_id: int,
    vehicle_plate: str | None = None,
) -> tuple[ParkingSlotOut, ReservationOut]:
    """Atomically reserve an Available parking slot using row-level locking."""
    try:
        with conn.transaction():
            slot = conn.execute(
                """
                SELECT id, slot_code, zone, floor, slot_type, status, updated_at
                FROM parking_slots
                WHERE id = %s
                FOR UPDATE
                """,
                (slot_id,),
            ).fetchone()
            if slot is None:
                raise SlotNotFoundError(f"Parking slot {slot_id} was not found")

            if slot["status"] != "Available":
                raise SlotAlreadyOccupiedError(
                    f"Parking slot {slot['slot_code']} is already occupied"
                )

            updated_slot = conn.execute(
                """
                UPDATE parking_slots
                SET status = 'Occupied', updated_at = NOW()
                WHERE id = %s AND status = 'Available'
                RETURNING id, slot_code, zone, floor, slot_type, status, updated_at
                """,
                (slot_id,),
            ).fetchone()
            if updated_slot is None:
                raise SlotAlreadyOccupiedError(
                    f"Parking slot {slot['slot_code']} is already occupied"
                )

            reservation = conn.execute(
                """
                INSERT INTO reservations (user_id, slot_id, vehicle_plate, status)
                VALUES (%s, %s, %s, 'Active')
                RETURNING id, user_id, slot_id, vehicle_plate, status, reserved_at, released_at
                """,
                (user_id, slot_id, vehicle_plate),
            ).fetchone()
    except UniqueViolation as exc:
        raise SlotAlreadyOccupiedError("Parking slot already has an active reservation") from exc

    slot_out = ParkingSlotOut(
        id=updated_slot["id"],
        slot_code=updated_slot["slot_code"],
        zone=updated_slot["zone"],
        floor=updated_slot["floor"],
        slot_type=updated_slot["slot_type"],
        status=updated_slot["status"],
        updated_at=updated_slot["updated_at"],
        reserved_by_current_user=True,
        active_reservation_id=reservation["id"],
        vehicle_plate=reservation["vehicle_plate"],
    )
    reservation_out = ReservationOut(
        id=reservation["id"],
        user_id=reservation["user_id"],
        slot_id=reservation["slot_id"],
        slot_code=updated_slot["slot_code"],
        zone=updated_slot["zone"],
        floor=updated_slot["floor"],
        slot_type=updated_slot["slot_type"],
        vehicle_plate=reservation["vehicle_plate"],
        status=reservation["status"],
        reserved_at=reservation["reserved_at"],
        released_at=reservation["released_at"],
    )
    return slot_out, reservation_out


def release_slot(
    conn: Connection,
    *,
    slot_id: int,
    user_id: int,
    user_role: str,
) -> tuple[ParkingSlotOut, ReservationOut]:
    """Atomically release an Occupied parking slot reserved by the caller (or admin)."""
    with conn.transaction():
        slot = conn.execute(
            """
            SELECT id, slot_code, zone, floor, slot_type, status, updated_at
            FROM parking_slots
            WHERE id = %s
            FOR UPDATE
            """,
            (slot_id,),
        ).fetchone()
        if slot is None:
            raise SlotNotFoundError(f"Parking slot {slot_id} was not found")

        if slot["status"] != "Occupied":
            raise SlotNotOccupiedError(
                f"Parking slot {slot['slot_code']} is already available"
            )

        reservation = conn.execute(
            """
            SELECT id, user_id, slot_id, vehicle_plate, status, reserved_at, released_at
            FROM reservations
            WHERE slot_id = %s AND status = 'Active'
            FOR UPDATE
            """,
            (slot_id,),
        ).fetchone()
        if reservation is None:
            raise SlotNotOccupiedError(
                f"No active reservation found for parking slot {slot['slot_code']}"
            )

        if reservation["user_id"] != user_id and user_role != "admin":
            raise NotReservationOwnerError(
                "You can only release a parking slot reserved by your account"
            )

        released_reservation = conn.execute(
            """
            UPDATE reservations
            SET status = 'Released', released_at = NOW()
            WHERE id = %s AND status = 'Active'
            RETURNING id, user_id, slot_id, vehicle_plate, status, reserved_at, released_at
            """,
            (reservation["id"],),
        ).fetchone()

        updated_slot = conn.execute(
            """
            UPDATE parking_slots
            SET status = 'Available', updated_at = NOW()
            WHERE id = %s
            RETURNING id, slot_code, zone, floor, slot_type, status, updated_at
            """,
            (slot_id,),
        ).fetchone()

    slot_out = ParkingSlotOut(
        id=updated_slot["id"],
        slot_code=updated_slot["slot_code"],
        zone=updated_slot["zone"],
        floor=updated_slot["floor"],
        slot_type=updated_slot["slot_type"],
        status=updated_slot["status"],
        updated_at=updated_slot["updated_at"],
        reserved_by_current_user=False,
        active_reservation_id=None,
        vehicle_plate=None,
    )
    reservation_out = ReservationOut(
        id=released_reservation["id"],
        user_id=released_reservation["user_id"],
        slot_id=released_reservation["slot_id"],
        slot_code=updated_slot["slot_code"],
        zone=updated_slot["zone"],
        floor=updated_slot["floor"],
        slot_type=updated_slot["slot_type"],
        vehicle_plate=released_reservation["vehicle_plate"],
        status=released_reservation["status"],
        reserved_at=released_reservation["reserved_at"],
        released_at=released_reservation["released_at"],
    )
    return slot_out, reservation_out


def list_user_reservations(conn: Connection, *, user_id: int) -> list[ReservationOut]:
    """Return recent reservations belonging to the authenticated user."""
    rows = conn.execute(
        """
        SELECT
            r.id,
            r.user_id,
            r.slot_id,
            ps.slot_code,
            ps.zone,
            ps.floor,
            ps.slot_type,
            r.vehicle_plate,
            r.status,
            r.reserved_at,
            r.released_at
        FROM reservations r
        JOIN parking_slots ps ON ps.id = r.slot_id
        WHERE r.user_id = %s
        ORDER BY (r.status = 'Active') DESC, r.reserved_at DESC
        LIMIT 50
        """,
        (user_id,),
    ).fetchall()
    return [ReservationOut(**row) for row in rows]
