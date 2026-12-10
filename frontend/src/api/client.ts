import type {
  AssistantQueryResponse,
  Booking,
  EventCreatePayload,
  EventItem,
  EventUpdatePayload,
  MyBookingsResponse,
  OrganiserActivityItem,
  SeatHold,
  TokenResponse,
  User,
  UserRole,
} from "../types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL?.trim() ||
  (import.meta.env.DEV ? "http://localhost:8000/api/v1" : "")
).replace(/\/+$/, "");

const TOKEN_STORAGE_KEY = "seatsure_access_token";

export class ApiError extends Error {
  status: number;
  errorCode: string;

  constructor(message: string, status: number, errorCode = "API_ERROR") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string): void {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

let onUnauthorizedCallback: (() => void) | null = null;

export function registerUnauthorizedHandler(cb: () => void): void {
  onUnauthorizedCallback = cb;
}

async function request<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {}
): Promise<T> {
  if (!API_BASE_URL) {
    throw new ApiError(
      "The SeatSure backend API URL is not configured for this deployment.",
      0,
      "API_CONFIGURATION_ERROR"
    );
  }

  const { skipAuth = false, headers: customHeaders, ...rest } = options;
  const headers = new Headers(customHeaders);

  if (!headers.has("Content-Type") && rest.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  if (!skipAuth) {
    const token = getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers,
    });
  } catch {
    throw new ApiError(
      "Unable to reach the SeatSure backend API. Check your connection, API availability, and CORS configuration.",
      0,
      "NETWORK_ERROR"
    );
  }

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    let errorCode = "HTTP_ERROR";
    try {
      const body = (await response.json()) as {
        detail?: string | Array<{ msg?: string }>;
        error_code?: string;
      };
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
      if (body.error_code) {
        errorCode = body.error_code;
      }
    } catch {
      // Response body was not JSON; preserve HTTP status message.
    }

    if (response.status === 401 && !skipAuth && onUnauthorizedCallback) {
      onUnauthorizedCallback();
    }
    throw new ApiError(message, response.status, errorCode);
  }

  return (await response.json()) as T;
}

export const api = {
  register(payload: {
    email: string;
    full_name: string;
    password: string;
    role: UserRole;
  }): Promise<TokenResponse> {
    return request<TokenResponse>("/auth/register", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify(payload),
    });
  },

  login(payload: { email: string; password: string }): Promise<TokenResponse> {
    return request<TokenResponse>("/auth/login", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify(payload),
    });
  },

  me(): Promise<User> {
    return request<User>("/auth/me");
  },

  listEvents(includeCancelled = false): Promise<EventItem[]> {
    const query = includeCancelled ? "?include_cancelled=true" : "";
    return request<EventItem[]>(`/events${query}`);
  },

  listMyEvents(): Promise<EventItem[]> {
    return request<EventItem[]>("/events/mine");
  },

  listMyEventActivity(limit = 15): Promise<OrganiserActivityItem[]> {
    return request<OrganiserActivityItem[]>(`/events/mine/activity?limit=${limit}`);
  },

  getEvent(eventId: string): Promise<EventItem> {
    return request<EventItem>(`/events/${eventId}`);
  },

  createEvent(payload: EventCreatePayload): Promise<EventItem> {
    return request<EventItem>("/events", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateEvent(eventId: string, payload: EventUpdatePayload): Promise<EventItem> {
    return request<EventItem>(`/events/${eventId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  createHold(eventId: string, seatCount: number): Promise<SeatHold> {
    return request<SeatHold>(`/events/${eventId}/holds`, {
      method: "POST",
      body: JSON.stringify({ seat_count: seatCount }),
    });
  },

  confirmHold(holdId: string, idempotencyKey: string): Promise<Booking> {
    return request<Booking>(`/holds/${holdId}/confirm`, {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey,
      },
    });
  },

  releaseHold(holdId: string): Promise<SeatHold> {
    return request<SeatHold>(`/holds/${holdId}`, {
      method: "DELETE",
    });
  },

  getMyBookings(): Promise<MyBookingsResponse> {
    return request<MyBookingsResponse>("/bookings/me");
  },

  cancelBooking(bookingId: string): Promise<Booking> {
    return request<Booking>(`/bookings/${bookingId}/cancel`, {
      method: "POST",
    });
  },

  queryAssistant(payload: {
    message: string;
    current_event_id?: string | null;
  }): Promise<AssistantQueryResponse> {
    return request<AssistantQueryResponse>("/assistant/query", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};

export function getOrCreateHoldIdempotencyKey(holdId: string): string {
  const storageKey = `seatsure_idem_${holdId}`;
  const existing = sessionStorage.getItem(storageKey);
  if (existing) {
    return existing;
  }
  const generated =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? `confirm-${crypto.randomUUID()}`
      : `confirm-${holdId}-${Date.now()}`;
  sessionStorage.setItem(storageKey, generated);
  return generated;
}

export function clearHoldIdempotencyKey(holdId: string): void {
  sessionStorage.removeItem(`seatsure_idem_${holdId}`);
}
