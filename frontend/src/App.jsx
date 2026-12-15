import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getStoredToken, parkingApi, setStoredToken } from "./api/client";
import { AuthCard } from "./components/AuthCard";
import { ParkingGrid } from "./components/ParkingGrid";
import { ReservationsPanel } from "./components/ReservationsPanel";

const ZONES = ["", "Zone A", "Zone B", "EV Bay"];

export default function App() {
  const [user, setUser] = useState(null);
  const [authBusy, setAuthBusy] = useState(false);
  const [slotsData, setSlotsData] = useState({
    total: 0,
    available: 0,
    occupied: 0,
    slots: [],
  });
  const [reservations, setReservations] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [zoneFilter, setZoneFilter] = useState("");
  const [vehiclePlate, setVehiclePlate] = useState("");
  const [loadingSlots, setLoadingSlots] = useState(true);
  const [pendingSlotId, setPendingSlotId] = useState(null);
  const [backendOnline, setBackendOnline] = useState(true);
  const [banner, setBanner] = useState(null);

  const authSectionRef = useRef(null);

  const loadWorkspaceData = useCallback(
    async ({ quiet = false } = {}) => {
      if (!quiet) setLoadingSlots(true);
      try {
        const [slotsResp, healthResp] = await Promise.all([
          parkingApi.listSlots({ status: statusFilter, zone: zoneFilter }),
          parkingApi.health().catch(() => null),
        ]);
        setSlotsData(slotsResp);
        setBackendOnline(Boolean(healthResp && healthResp.status === "ok"));

        if (getStoredToken()) {
          try {
            const myReservations = await parkingApi.myReservations();
            setReservations(myReservations);
          } catch (err) {
            if (err instanceof ApiError && err.status === 401) {
              setStoredToken(null);
              setUser(null);
              setReservations([]);
            }
          }
        } else {
          setReservations([]);
        }
      } catch (err) {
        setBackendOnline(false);
        setBanner({
          type: "error",
          text: err.message || "Unable to reach the parking API.",
        });
      } finally {
        setLoadingSlots(false);
      }
    },
    [statusFilter, zoneFilter]
  );

  useEffect(() => {
    async function restoreSession() {
      if (!getStoredToken()) return;
      try {
        const currentUser = await parkingApi.me();
        setUser(currentUser);
      } catch {
        setStoredToken(null);
        setUser(null);
      }
    }
    restoreSession();
  }, []);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  async function handleAuthenticated(mode, credentials) {
    setAuthBusy(true);
    setBanner(null);
    try {
      const response =
        mode === "register"
          ? await parkingApi.register(credentials)
          : await parkingApi.login({
              email: credentials.email,
              password: credentials.password,
            });
      setStoredToken(response.access_token);
      setUser(response.user);
      setBanner({
        type: "success",
        text: `Welcome, ${response.user.full_name}. You can now reserve or release parking slots.`,
      });
      await loadWorkspaceData({ quiet: true });
    } finally {
      setAuthBusy(false);
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setReservations([]);
    setBanner({ type: "success", text: "Signed out successfully." });
    loadWorkspaceData({ quiet: true });
  }

  async function handleReserve(slot) {
    setPendingSlotId(slot.id);
    setBanner(null);
    try {
      const response = await parkingApi.reserveSlot(slot.id, vehiclePlate.trim());
      setBanner({ type: "success", text: response.message });
      await loadWorkspaceData({ quiet: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setStoredToken(null);
        setUser(null);
      }
      setBanner({
        type: "error",
        text: err.message || `Could not reserve slot ${slot.slot_code}.`,
      });
      await loadWorkspaceData({ quiet: true });
    } finally {
      setPendingSlotId(null);
    }
  }

  async function handleReleaseBySlotId(slotId, slotCode) {
    setPendingSlotId(slotId);
    setBanner(null);
    try {
      const response = await parkingApi.releaseSlot(slotId);
      setBanner({ type: "success", text: response.message });
      await loadWorkspaceData({ quiet: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setStoredToken(null);
        setUser(null);
      }
      setBanner({
        type: "error",
        text: err.message || `Could not release slot ${slotCode}.`,
      });
      await loadWorkspaceData({ quiet: true });
    } finally {
      setPendingSlotId(null);
    }
  }

  function focusAuthSection() {
    authSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  const activeCount = reservations.filter((item) => item.status === "Active").length;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="container topbar-inner">
          <div className="brand-block">
            <div className="brand-mark" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <rect x="2" y="2" width="7" height="7" rx="1.2" stroke="currentColor" strokeWidth="1.6" />
                <rect x="11" y="2" width="7" height="7" rx="1.2" stroke="currentColor" strokeWidth="1.6" />
                <rect x="2" y="11" width="7" height="7" rx="1.2" stroke="currentColor" strokeWidth="1.6" />
                <rect x="11" y="11" width="7" height="7" rx="1.2" fill="currentColor" fillOpacity="0.28" stroke="currentColor" strokeWidth="1.6" />
              </svg>
            </div>
            <div>
              <h1 className="brand-title">ParkGrid</h1>
              <p className="brand-subtitle">
                Parking Bay Telemetry &amp; Reservations
              </p>
            </div>
          </div>

          <div className="topbar-right">
            <span
              className={
                backendOnline ? "health-pill online" : "health-pill offline"
              }
            >
              <span className="dot" aria-hidden="true" />
              {backendOnline ? "API & DB Connected" : "API Offline"}
            </span>

            {user ? (
              <div className="user-bar">
                <div className="user-info">
                  <span className="user-name">{user.full_name}</span>
                  <span className="user-email">{user.email}</span>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleLogout}
                >
                  Sign Out
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={focusAuthSection}
              >
                Sign In / Register
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="container main-content">
        <section className="stats-grid" aria-label="Parking occupancy summary">
          <div className="stat-card">
            <span className="stat-label">Total Slots</span>
            <strong className="stat-value">{slotsData.total}</strong>
          </div>
          <div className="stat-card stat-available">
            <span className="stat-label">Available Now</span>
            <strong className="stat-value">{slotsData.available}</strong>
          </div>
          <div className="stat-card stat-occupied">
            <span className="stat-label">Occupied</span>
            <strong className="stat-value">{slotsData.occupied}</strong>
          </div>
          <div className="stat-card stat-yours">
            <span className="stat-label">Your Active Spots</span>
            <strong className="stat-value">{user ? activeCount : "—"}</strong>
          </div>
        </section>

        {banner && (
          <div
            className={
              banner.type === "success" ? "banner banner-success" : "banner banner-error"
            }
            role={banner.type === "error" ? "alert" : "status"}
          >
            <span>{banner.text}</span>
            <button
              type="button"
              className="banner-close"
              aria-label="Dismiss notification"
              onClick={() => setBanner(null)}
            >
              ×
            </button>
          </div>
        )}

        {!user && (
          <div ref={authSectionRef}>
            <AuthCard onAuthenticated={handleAuthenticated} busy={authBusy} />
          </div>
        )}

        <section className="card" aria-labelledby="slots-heading">
          <div className="toolbar">
            <div>
              <h2 id="slots-heading">Parking Slot Map</h2>
              <p className="muted-text">
                Reserve any Available slot or release a slot currently reserved by your account.
              </p>
            </div>

            <div className="toolbar-controls">
              <div className="control-item">
                <label htmlFor="status-filter">Status</label>
                <select
                  id="status-filter"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                >
                  <option value="">All Statuses</option>
                  <option value="Available">Available</option>
                  <option value="Occupied">Occupied</option>
                </select>
              </div>

              <div className="control-item">
                <label htmlFor="zone-filter">Zone</label>
                <select
                  id="zone-filter"
                  value={zoneFilter}
                  onChange={(e) => setZoneFilter(e.target.value)}
                >
                  {ZONES.map((zone) => (
                    <option key={zone || "all"} value={zone}>
                      {zone || "All Zones"}
                    </option>
                  ))}
                </select>
              </div>

              {user && (
                <div className="control-item">
                  <label htmlFor="vehicle-plate">Vehicle Plate (Optional)</label>
                  <input
                    id="vehicle-plate"
                    type="text"
                    maxLength={30}
                    value={vehiclePlate}
                    onChange={(e) => setVehiclePlate(e.target.value)}
                    placeholder="e.g. CAI-4821"
                  />
                </div>
              )}

              <button
                type="button"
                className="btn btn-secondary refresh-btn"
                onClick={() => loadWorkspaceData()}
                disabled={loadingSlots}
              >
                {loadingSlots ? "Refreshing..." : "Refresh"}
              </button>
            </div>
          </div>

          <ParkingGrid
            slots={slotsData.slots}
            loading={loadingSlots}
            isAuthenticated={Boolean(user)}
            pendingSlotId={pendingSlotId}
            onReserve={handleReserve}
            onRelease={(slot) => handleReleaseBySlotId(slot.id, slot.slot_code)}
            onRequireAuth={focusAuthSection}
          />
        </section>

        {user && (
          <ReservationsPanel
            reservations={reservations}
            pendingSlotId={pendingSlotId}
            onReleaseBySlotId={handleReleaseBySlotId}
          />
        )}
      </main>
    </div>
  );
}
