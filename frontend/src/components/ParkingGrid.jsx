export function ParkingGrid({
  slots,
  loading,
  isAuthenticated,
  pendingSlotId,
  onReserve,
  onRelease,
  onRequireAuth,
}) {
  if (loading && slots.length === 0) {
    return (
      <div className="empty-state">
        <p>Loading live parking slot availability...</p>
      </div>
    );
  }

  if (slots.length === 0) {
    return (
      <div className="empty-state">
        <p>No parking slots match the selected filters.</p>
      </div>
    );
  }

  return (
    <div className="slots-grid" aria-live="polite">
      {slots.map((slot) => {
        const isAvailable = slot.status === "Available";
        const isYours = slot.reserved_by_current_user;
        const isBusy = pendingSlotId === slot.id;

        let cardStateClass = "slot-card";
        if (isAvailable) {
          cardStateClass += " slot-available";
        } else if (isYours) {
          cardStateClass += " slot-yours";
        } else {
          cardStateClass += " slot-occupied";
        }

        return (
          <article key={slot.id} className={cardStateClass}>
            <div className="slot-top">
              <div>
                <span className="slot-code">{slot.slot_code}</span>
                <p className="slot-meta">
                  {slot.zone} · {slot.floor}
                </p>
              </div>
              <span
                className={
                  isAvailable
                    ? "status-badge available"
                    : isYours
                    ? "status-badge yours"
                    : "status-badge occupied"
                }
              >
                {isAvailable ? "Available" : isYours ? "Reserved by You" : "Occupied"}
              </span>
            </div>

            <div className="slot-tags">
              <span className="type-pill">{slot.slot_type}</span>
              {isYours && slot.vehicle_plate && (
                <span className="plate-pill">Plate: {slot.vehicle_plate}</span>
              )}
            </div>

            <div className="slot-actions">
              {isAvailable ? (
                isAuthenticated ? (
                  <button
                    type="button"
                    className="btn btn-reserve"
                    disabled={isBusy}
                    onClick={() => onReserve(slot)}
                  >
                    {isBusy ? "Reserving..." : "Reserve Slot"}
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={onRequireAuth}
                  >
                    Sign In to Reserve
                  </button>
                )
              ) : isYours ? (
                <button
                  type="button"
                  className="btn btn-release"
                  disabled={isBusy}
                  onClick={() => onRelease(slot)}
                >
                  {isBusy ? "Releasing..." : "Release Slot"}
                </button>
              ) : (
                <button type="button" className="btn btn-disabled" disabled>
                  Occupied
                </button>
              )}
            </div>
          </article>
        );
      })}
    </div>
  );
}
