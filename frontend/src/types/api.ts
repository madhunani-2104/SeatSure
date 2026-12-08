export type UserRole = "attendee" | "organiser";
export type EventStatus = "published" | "cancelled";
export type SeatingMode = "general" | "assigned";
export type HoldStatus = "active" | "confirmed" | "released" | "expired";
export type BookingStatus = "confirmed" | "cancelled";
export type WaitlistStatus =
  | "waiting"
  | "offered"
  | "accepted"
  | "expired"
  | "cancelled";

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
  category?: string;
  seating_mode?: SeatingMode;
  layout_rows?: number | null;
  layout_cols?: number | null;
  status: EventStatus;
  created_at: string;
  availability: EventAvailability;
  waitlist_waiting_count?: number;
  waitlist_offered_count?: number;
  waitlist_promoted_count?: number;
}

export interface EventCreatePayload {
  title: string;
  description: string;
  venue: string;
  starts_at: string;
  capacity: number;
  price_cents: number;
  category?: string;
  seating_mode?: SeatingMode;
  layout_rows?: number;
  layout_cols?: number;
}

export interface EventUpdatePayload {
  title?: string;
  description?: string;
  venue?: string;
  starts_at?: string;
  capacity?: number;
  price_cents?: number;
  category?: string;
  seating_mode?: SeatingMode;
  layout_rows?: number;
  layout_cols?: number;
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
  seat_ids?: string[];
  seat_labels?: string[];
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
  seat_labels?: string[];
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
  mode: "rule-based" | "openrouter";
  llm_connected: boolean;
  model_label: string;
  limitation_note: string;
  events: EventItem[];
  holds: SeatHold[];
  bookings: Booking[];
  seat_suggestions: SeatSuggestionOut[];
  waitlist_entries: WaitlistEntry[];
  groups: GroupBooking[];
  actions: AssistantAction[];
  server_time: string;
}

export interface AssistantConversationMessage {
  role: "user" | "assistant";
  content: string;
}

export type SeatState = "available" | "held" | "booked" | "disabled";
export type SuggestionKind =
  | "best_adjacent"
  | "alternative_adjacent"
  | "split_cluster"
  | "best_available";

export interface EventSeatOut {
  id: string;
  event_id: string;
  section: string;
  row_label: string;
  row_index: number;
  seat_number: number;
  seat_label: string;
  quality_score: number;
  is_disabled: boolean;
  status: SeatState;
  held_by_current_user: boolean;
  booked_by_current_user: boolean;
  hold_expires_at: string | null;
}

export interface SeatSuggestionOut {
  kind: SuggestionKind;
  label: string;
  reason: string;
  is_adjacent: boolean;
  average_score: number;
  seat_ids: string[];
  seat_labels: string[];
  seats: EventSeatOut[];
}

export interface EventSeatMapSummary {
  total_physical_seats: number;
  enabled_seats: number;
  available_seats: number;
  held_seats: number;
  booked_seats: number;
  disabled_seats: number;
  unassigned_held_seats: number;
  unassigned_booked_seats: number;
}

export interface EventSeatMapResponse {
  event_id: string;
  seating_mode: SeatingMode;
  layout_rows: number | null;
  layout_cols: number | null;
  summary: EventSeatMapSummary;
  seats: EventSeatOut[];
  suggestions: SeatSuggestionOut[];
  suggestion_note: string | null;
  server_time: string;
}

export interface SeatMapConfigurePayload {
  seating_mode: SeatingMode;
  layout_rows?: number;
  layout_cols?: number;
  disabled_seat_labels?: string[];
}

export interface WaitlistEntry {
  id: string;
  event_id: string;
  event_title: string | null;
  event_venue: string | null;
  event_starts_at: string | null;
  event_price_cents: number | null;
  user_id: string;
  seat_count: number;
  preferred_section: string | null;
  status: WaitlistStatus;
  queue_position: number | null;
  people_ahead: number | null;
  total_waiting: number;
  offered_hold_id: string | null;
  offered_seat_labels: string[];
  offer_expires_at: string | null;
  promoted_at: string | null;
  resolved_at: string | null;
  created_at: string;
  server_time: string;
}

export interface EventWaitlistSummary {
  event_id: string;
  waiting_count: number;
  offered_count: number;
  promoted_count: number;
  available_sections: string[];
  my_entry: WaitlistEntry | null;
  server_time: string;
}

export type GroupBookingStatus = "open" | "completed" | "expired" | "cancelled";
export type GroupMemberStatus =
  | "invited"
  | "joined"
  | "claimed"
  | "confirmed"
  | "expired"
  | "cancelled";

export interface GroupMember {
  id: string;
  group_id: string;
  user_id: string | null;
  user_name: string | null;
  invited_email: string | null;
  status: GroupMemberStatus;
  hold_id: string | null;
  booking_id: string | null;
  seat_labels: string[];
  hold_expires_at: string | null;
  joined_at: string | null;
  claimed_at: string | null;
  confirmed_at: string | null;
  created_at: string;
}

export interface GroupBooking {
  id: string;
  event_id: string;
  event_title: string | null;
  event_venue: string | null;
  event_starts_at: string | null;
  event_price_cents: number | null;
  event_seating_mode: string | null;
  creator_id: string;
  creator_name: string | null;
  name: string;
  target_size: number;
  invite_token: string | null;
  status: GroupBookingStatus;
  expires_at: string;
  created_at: string;
  server_time: string;
  active_member_count: number;
  invited_count: number;
  joined_count: number;
  claimed_count: number;
  confirmed_count: number;
  expired_count: number;
  remaining_member_slots: number;
  event_available_seats: number;
  is_creator: boolean;
  my_member: GroupMember | null;
  members: GroupMember[];
}

export interface GroupInvitePreview {
  group_id: string;
  name: string;
  event_id: string;
  event_title: string;
  event_venue: string;
  event_starts_at: string;
  event_price_cents: number;
  event_seating_mode: string;
  creator_name: string;
  target_size: number;
  active_member_count: number;
  remaining_member_slots: number;
  event_available_seats: number;
  status: GroupBookingStatus;
  expires_at: string;
  server_time: string;
  already_member: boolean;
  eligible: boolean;
  ineligible_reason: string | null;
}

export interface InsightsSummaryMetrics {
  total_events: number;
  published_events: number;
  cancelled_events: number;
  total_capacity: number;
  available_seats: number;
  active_holds: number;
  booked_seats: number;
  live_occupancy_pct: number;
  confirmed_bookings_count: number;
  cancelled_bookings_count: number;
  confirmed_seats_in_range: number;
  cancelled_seats_in_range: number;
  cancellation_rate_pct: number;
  confirmed_revenue_cents: number;
}

export interface InsightTrendPoint {
  date: string;
  bookings_count: number;
  seats_booked: number;
  cancellations_count: number;
  seats_cancelled: number;
  waitlist_joins: number;
  revenue_cents: number;
}

export interface EventOccupancyInsight {
  event_id: string;
  title: string;
  category: string;
  status: string;
  seating_mode: string;
  starts_at: string;
  capacity: number;
  available_seats: number;
  active_holds: number;
  booked_seats: number;
  occupancy_pct: number;
  booked_occupancy_pct: number;
  confirmed_seats_in_range?: number;
  cancelled_seats: number;
  cancellation_rate_pct: number;
  waitlist_waiting: number;
  waitlist_promoted: number;
  waitlist_accepted: number;
  waitlist_promotion_rate_pct: number;
  confirmed_revenue_cents: number;
}

export interface RowOccupancyInsight {
  event_id: string;
  event_title: string;
  section: string;
  row_label: string;
  row_index: number;
  total_seats: number;
  enabled_seats: number;
  disabled_seats: number;
  held_seats: number;
  booked_seats: number;
  available_seats: number;
  occupancy_pct: number;
}

export interface CategoryInsight {
  category: string;
  events_count: number;
  total_capacity: number;
  booked_seats: number;
  held_seats: number;
  available_seats: number;
  occupancy_pct: number;
  confirmed_bookings_count: number;
  confirmed_seats_in_range: number;
  cancelled_bookings_count: number;
  cancelled_seats: number;
  cancellation_rate_pct: number;
  waitlist_waiting: number;
  revenue_cents: number;
}

export interface WaitlistInsightsSummary {
  total_entries: number;
  waiting_count: number;
  offered_count: number;
  accepted_count: number;
  expired_count: number;
  cancelled_count: number;
  promoted_count: number;
  promotion_rate_pct: number;
  acceptance_conversion_pct: number;
}

export interface GroupInsightsSummary {
  total_groups: number;
  open_groups: number;
  completed_groups: number;
  claimed_seats: number;
  confirmed_seats: number;
}

export interface InsightRecommendation {
  id: string;
  event_id: string | null;
  event_title: string | null;
  severity: "high" | "medium" | "positive" | "info";
  category:
    | "demand_surge"
    | "increasing_demand"
    | "declining_demand"
    | "underperforming"
    | "cancellation_risk"
    | "capacity_adjustment"
    | "insufficient_data";
  title: string;
  measured_facts: string;
  estimate_note: string | null;
  recommended_action: string;
  is_estimate: boolean;
}

export interface OrganiserInsightsResponse {
  filter_start_date: string | null;
  filter_end_date: string | null;
  filter_event_id: string | null;
  generated_at: string;
  summary: InsightsSummaryMetrics;
  waitlist: WaitlistInsightsSummary;
  groups: GroupInsightsSummary;
  trends: InsightTrendPoint[];
  occupancy_heatmap: EventOccupancyInsight[];
  row_heatmap: RowOccupancyInsight[];
  category_breakdown: CategoryInsight[];
  recommendations: InsightRecommendation[];
}
