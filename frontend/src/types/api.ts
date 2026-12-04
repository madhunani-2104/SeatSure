export type UserRole = "attendee" | "organiser";
export type EventStatus = "published" | "cancelled";
export type HoldStatus = "active" | "confirmed" | "released" | "expired";
export type BookingStatus = "confirmed" | "cancelled";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface EventAvailability {
  capacity: number;
  active_holds: number;
  confirmed_bookings: number;
  available_seats: number;
}

export interface EventItem {
  id: string;
  organiser_id: string;
  organiser_name: string | null;
  title: string;
  description: string;
  venue: string;
  starts_at: string;
  capacity: number;
  price_cents: number;
  status: EventStatus;
  created_at: string;
  availability: EventAvailability;
}

export interface EventCreatePayload {
  title: string;
  description: string;
  venue: string;
  starts_at: string;
  capacity: number;
  price_cents: number;
}

export interface EventUpdatePayload {
  title?: string;
  description?: string;
  venue?: string;
  starts_at?: string;
  capacity?: number;
  price_cents?: number;
  status?: EventStatus;
}

export interface OrganiserActivityItem {
  id: string;
  event_id: string;
  event_title: string;
  record_type: "booking" | "hold" | string;
  status: string;
  seat_count: number;
  timestamp: string;
}

export interface SeatHold {
  id: string;
  event_id: string;
  event_title: string | null;
  event_venue: string | null;
  event_starts_at: string | null;
  event_price_cents: number | null;
  user_id: string;
  seat_count: number;
  status: HoldStatus;
  expires_at: string;
  created_at: string;
  server_time: string;
}

export interface Booking {
  id: string;
  event_id: string;
  event_title: string | null;
  event_venue: string | null;
  event_starts_at: string | null;
  event_price_cents: number | null;
  user_id: string;
  hold_id: string;
  seat_count: number;
  status: BookingStatus;
  idempotency_key: string;
  created_at: string;
  cancelled_at: string | null;
  idempotent_replay: boolean;
}

export interface MyBookingsResponse {
  holds: SeatHold[];
  bookings: Booking[];
  server_time: string;
}

export interface AssistantAction {
  label: string;
  kind: "navigate" | "confirm_hold_intent" | "cancel_booking_intent";
  target_path: string;
  event_id: string | null;
  booking_id: string | null;
  seat_count: number | null;
}

export interface AssistantQueryResponse {
  reply: string;
  mode: "rule-based";
  llm_connected: boolean;
  model_label: string;
  limitation_note: string;
  events: EventItem[];
  holds: SeatHold[];
  bookings: Booking[];
  actions: AssistantAction[];
  server_time: string;
}
