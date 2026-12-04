const TOKEN_STORAGE_KEY = "smart_parking_token";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getStoredToken() {
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    Accept: "application/json",
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(`/api${path}`, {
    ...options,
    headers,
  });

  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json()
    : null;

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    if (data?.detail) {
      message = Array.isArray(data.detail)
        ? data.detail.map((item) => item.msg || String(item)).join(", ")
        : String(data.detail);
    }
    throw new ApiError(message, response.status);
  }

  return data;
}

export const parkingApi = {
  health: () => request("/health"),
  register: (payload) =>
    request("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload) =>
    request("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => request("/auth/me"),
  listSlots: ({ status = "", zone = "" } = {}) => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (zone) params.set("zone", zone);
    const query = params.toString();
    return request(`/slots${query ? `?${query}` : ""}`);
  },
  reserveSlot: (slotId, vehiclePlate) =>
    request(`/slots/${slotId}/reserve`, {
      method: "POST",
      body: JSON.stringify(
        vehiclePlate ? { vehicle_plate: vehiclePlate } : {}
      ),
    }),
  releaseSlot: (slotId) =>
    request(`/slots/${slotId}/release`, {
      method: "POST",
    }),
  myReservations: () => request("/reservations/my"),
};
