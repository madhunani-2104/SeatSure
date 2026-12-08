import type {
  AssistantQueryResponse,
  AssistantConversationMessage,
  Booking,
  EventCreatePayload,
  EventItem,
  EventSeatMapResponse,
  EventSeatOut,
  EventUpdatePayload,
  EventWaitlistSummary,
  GroupBooking,
  GroupInvitePreview,
  MyBookingsResponse,
  OrganiserActivityItem,
  OrganiserInsightsResponse,
  SeatHold,
  SeatMapConfigurePayload,
  TokenResponse,
  User,
  UserRole,
  WaitlistEntry,
} from "../types/api";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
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
      "Unable to reach the SeatSure backend API. Ensure the FastAPI server is running.",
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

  getMyInsights(params?: {
    start_date?: string;
    end_date?: string;
    event_id?: string;
  }): Promise<OrganiserInsightsResponse> {
    const query = new URLSearchParams();
    if (params?.start_date) query.set("start_date", params.start_date);
    if (params?.end_date) query.set("end_date", params.end_date);
    if (params?.event_id) query.set("event_id", params.event_id);
    const qs = query.toString();
    return request<OrganiserInsightsResponse>(
      `/events/mine/insights${qs ? `?${qs}` : ""}`
    );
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

  getEventSeatMap(eventId: string, count = 2): Promise<EventSeatMapResponse> {
    return request<EventSeatMapResponse>(
      `/events/${eventId}/seats?count=${Math.max(1, Math.min(50, count))}`
    );
  },

  configureSeatMap(
    eventId: string,
    payload: SeatMapConfigurePayload
  ): Promise<EventSeatMapResponse> {
    return request<EventSeatMapResponse>(`/events/${eventId}/seat-map`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },

  toggleEventSeatDisabled(
    eventId: string,
    seatId: string,
    isDisabled: boolean
  ): Promise<EventSeatOut> {
    return request<EventSeatOut>(`/events/${eventId}/seats/${seatId}`, {
      method: "PATCH",
      body: JSON.stringify({ is_disabled: isDisabled }),
    });
  },

  createHold(
    eventId: string,
    seatCountOrPayload:
      | number
      | { seat_count?: number; seat_ids?: string[]; auto_pick_seats?: boolean }
  ): Promise<SeatHold> {
    const bodyPayload =
      typeof seatCountOrPayload === "number"
        ? { seat_count: seatCountOrPayload }
        : seatCountOrPayload;
    return request<SeatHold>(`/events/${eventId}/holds`, {
      method: "POST",
      body: JSON.stringify(bodyPayload),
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

  getEventWaitlistStatus(eventId: string): Promise<EventWaitlistSummary> {
    return request<EventWaitlistSummary>(`/events/${eventId}/waitlist/status`);
  },

  joinWaitlist(
    eventId: string,
    payload: { seat_count: number; preferred_section?: string | null }
  ): Promise<WaitlistEntry> {
    return request<WaitlistEntry>(`/events/${eventId}/waitlist`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getMyWaitlist(): Promise<WaitlistEntry[]> {
    return request<WaitlistEntry[]>("/waitlist/me");
  },

  acceptWaitlistOffer(
    entryId: string,
    idempotencyKey: string
  ): Promise<Booking> {
    return request<Booking>(`/waitlist/${entryId}/accept`, {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey,
      },
    });
  },

  declineWaitlistOffer(entryId: string): Promise<WaitlistEntry> {
    return request<WaitlistEntry>(`/waitlist/${entryId}/decline`, {
      method: "POST",
    });
  },

  leaveWaitlist(entryId: string): Promise<WaitlistEntry> {
    return request<WaitlistEntry>(`/waitlist/${entryId}`, {
      method: "DELETE",
    });
  },

  createGroupBooking(
    eventId: string,
    payload: {
      name: string;
      target_size: number;
      expiry_minutes?: number;
      invite_emails?: string[];
    }
  ): Promise<GroupBooking> {
    return request<GroupBooking>(`/events/${eventId}/groups`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listMyGroups(): Promise<GroupBooking[]> {
    return request<GroupBooking[]>("/groups/mine");
  },

  getGroupDetail(groupId: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}`);
  },

  previewGroupInvite(inviteToken: string): Promise<GroupInvitePreview> {
    return request<GroupInvitePreview>(
      `/groups/invite/${encodeURIComponent(inviteToken)}`
    );
  },

  joinGroupByToken(inviteToken: string): Promise<GroupBooking> {
    return request<GroupBooking>(
      `/groups/join/${encodeURIComponent(inviteToken)}`,
      { method: "POST" }
    );
  },

  inviteGroupMember(groupId: string, email: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/invites`, {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },

  rotateGroupToken(groupId: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/rotate-token`, {
      method: "POST",
    });
  },

  claimGroupSeat(groupId: string, seatId?: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/claim`, {
      method: "POST",
      body: JSON.stringify(seatId ? { seat_id: seatId } : {}),
    });
  },

  releaseGroupClaim(groupId: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/claim`, {
      method: "DELETE",
    });
  },

  confirmGroupSeat(
    groupId: string,
    idempotencyKey: string
  ): Promise<Booking> {
    return request<Booking>(`/groups/${groupId}/confirm`, {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey,
      },
    });
  },

  leaveGroup(groupId: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/leave`, {
      method: "DELETE",
    });
  },

  removeGroupMember(
    groupId: string,
    memberId: string
  ): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/members/${memberId}`, {
      method: "DELETE",
    });
  },

  cancelGroupBooking(groupId: string): Promise<GroupBooking> {
    return request<GroupBooking>(`/groups/${groupId}/cancel`, {
      method: "POST",
    });
  },

  queryAssistant(payload: {
    message: string;
    current_event_id?: string | null;
    conversation_history?: AssistantConversationMessage[];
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
