-- ParkGrid — Smart Parking Management System
-- PostgreSQL Schema & Initial Parking Slot Seed
-- Author: Youssef Hamdy (PostgreSQL Schema & Seed) / Mohamed Amin (Concurrency Constraints)

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'driver' CHECK (role IN ('driver', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS parking_slots (
    id SERIAL PRIMARY KEY,
    slot_code VARCHAR(20) NOT NULL UNIQUE,
    zone VARCHAR(40) NOT NULL,
    floor VARCHAR(20) NOT NULL DEFAULT 'Ground',
    slot_type VARCHAR(30) NOT NULL DEFAULT 'Standard' CHECK (slot_type IN ('Standard', 'EV', 'Accessible')),
    status VARCHAR(20) NOT NULL DEFAULT 'Available' CHECK (status IN ('Available', 'Occupied')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reservations (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    slot_id INTEGER NOT NULL REFERENCES parking_slots(id) ON DELETE CASCADE,
    vehicle_plate VARCHAR(30),
    status VARCHAR(20) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Released')),
    reserved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    released_at TIMESTAMPTZ
);

-- Database-level concurrency safeguard: at most one Active reservation per slot.
CREATE UNIQUE INDEX IF NOT EXISTS idx_reservations_one_active_per_slot
    ON reservations (slot_id)
    WHERE status = 'Active';

CREATE INDEX IF NOT EXISTS idx_reservations_user_status
    ON reservations (user_id, status);

CREATE INDEX IF NOT EXISTS idx_parking_slots_status
    ON parking_slots (status);

-- Seed initial parking slots idempotently
INSERT INTO parking_slots (slot_code, zone, floor, slot_type, status)
VALUES
    ('A-01', 'Zone A', 'Ground', 'Standard', 'Available'),
    ('A-02', 'Zone A', 'Ground', 'Standard', 'Available'),
    ('A-03', 'Zone A', 'Ground', 'Accessible', 'Available'),
    ('A-04', 'Zone A', 'Ground', 'Standard', 'Available'),
    ('B-01', 'Zone B', 'Level 1', 'Standard', 'Available'),
    ('B-02', 'Zone B', 'Level 1', 'Standard', 'Available'),
    ('B-03', 'Zone B', 'Level 1', 'Standard', 'Available'),
    ('B-04', 'Zone B', 'Level 1', 'Standard', 'Available'),
    ('E-01', 'EV Bay', 'Ground', 'EV', 'Available'),
    ('E-02', 'EV Bay', 'Ground', 'EV', 'Available'),
    ('E-03', 'EV Bay', 'Level 1', 'EV', 'Available'),
    ('E-04', 'EV Bay', 'Level 1', 'EV', 'Available')
ON CONFLICT (slot_code) DO NOTHING;
