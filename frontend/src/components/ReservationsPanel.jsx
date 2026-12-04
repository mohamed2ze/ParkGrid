function formatTimestamp(value) {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString([], {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return value;
  }
}

export function ReservationsPanel({
  reservations,
  pendingSlotId,
  onReleaseBySlotId,
}) {
  return (
    <section className="card reservations-card" aria-labelledby="reservations-heading">
      <div className="section-heading">
        <div>
          <h2 id="reservations-heading">My Reservations</h2>
          <p className="muted-text">
            Active reservations and recent parking history for your account.
          </p>
        </div>
      </div>

      {reservations.length === 0 ? (
        <div className="empty-state compact">
          <p>You have not reserved any parking slots yet.</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="reservations-table">
            <thead>
              <tr>
                <th>Slot</th>
                <th>Zone / Floor</th>
                <th>Plate</th>
                <th>Reserved</th>
                <th>Released</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {reservations.map((item) => {
                const isActive = item.status === "Active";
                const isBusy = pendingSlotId === item.slot_id;
                return (
                  <tr key={item.id}>
                    <td className="mono-cell">{item.slot_code}</td>
                    <td>
                      {item.zone} · {item.floor}
                    </td>
                    <td className="mono-cell">{item.vehicle_plate || "—"}</td>
                    <td>{formatTimestamp(item.reserved_at)}</td>
                    <td>{formatTimestamp(item.released_at)}</td>
                    <td>
                      <span
                        className={
                          isActive ? "status-badge yours" : "status-badge released"
                        }
                      >
                        {item.status}
                      </span>
                    </td>
                    <td>
                      {isActive ? (
                        <button
                          type="button"
                          className="btn btn-release btn-sm"
                          disabled={isBusy}
                          onClick={() => onReleaseBySlotId(item.slot_id, item.slot_code)}
                        >
                          {isBusy ? "Releasing..." : "Release"}
                        </button>
                      ) : (
                        <span className="muted-text">Completed</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
