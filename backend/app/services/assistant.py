import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.hold import HoldStatus, SeatHold
from app.models.user import User, UserRole
from app.schemas.assistant import AssistantAction, AssistantQueryResponse
from app.schemas.booking import BookingOut
from app.schemas.event import EventOut
from app.schemas.hold import HoldOut
from app.services.inventory import get_event_availability, utc_now

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "technology": (
        "tech",
        "technology",
        "software",
        "ai",
        "cloud",
        "dev",
        "developer",
        "hackathon",
        "cyber",
        "data",
        "code",
        "engineering",
    ),
    "conference": ("conference", "summit", "expo", "symposium", "keynote", "forum"),
    "conferences": ("conference", "summit", "expo", "symposium", "keynote", "forum"),
    "workshop": ("workshop", "bootcamp", "lab", "training", "hands-on"),
    "workshops": ("workshop", "bootcamp", "lab", "training", "hands-on"),
    "music": ("music", "concert", "festival", "live", "band", "dj"),
    "concerts": ("music", "concert", "festival", "live", "band", "dj"),
    "business": ("startup", "founder", "business", "finance", "product", "leadership"),
    "community": ("meetup", "community", "open source", "builders", "lightning"),
    "meetups": ("meetup", "community", "open source", "builders", "lightning"),
}


def _to_event_out(db: Session, event: Event, now) -> EventOut:
    availability = get_event_availability(db, event, now=now)
    return EventOut(
        id=event.id,
        organiser_id=event.organiser_id,
        organiser_name=event.organiser.full_name if event.organiser else None,
        title=event.title,
        description=event.description,
        venue=event.venue,
        starts_at=event.starts_at,
        capacity=event.capacity,
        price_cents=event.price_cents,
        status=event.status,
        created_at=event.created_at,
        availability=availability,
    )


def _to_hold_out(hold: SeatHold, now) -> HoldOut:
    effective_status = (
        HoldStatus.EXPIRED
        if hold.status == HoldStatus.ACTIVE and hold.expires_at <= now
        else hold.status
    )
    return HoldOut(
        id=hold.id,
        event_id=hold.event_id,
        event_title=hold.event.title if hold.event else None,
        event_venue=hold.event.venue if hold.event else None,
        event_starts_at=hold.event.starts_at if hold.event else None,
        event_price_cents=hold.event.price_cents if hold.event else None,
        user_id=hold.user_id,
        seat_count=hold.seat_count,
        status=effective_status,
        expires_at=hold.expires_at,
        created_at=hold.created_at,
        server_time=now,
    )


def _to_booking_out(booking: Booking) -> BookingOut:
    return BookingOut(
        id=booking.id,
        event_id=booking.event_id,
        event_title=booking.event.title if booking.event else None,
        event_venue=booking.event.venue if booking.event else None,
        event_starts_at=booking.event.starts_at if booking.event else None,
        event_price_cents=booking.event.price_cents if booking.event else None,
        user_id=booking.user_id,
        hold_id=booking.hold_id,
        seat_count=booking.seat_count,
        status=booking.status,
        idempotency_key=booking.idempotency_key,
        created_at=booking.created_at,
        cancelled_at=booking.cancelled_at,
        idempotent_replay=False,
    )


def _extract_explicit_seat_number(text: str) -> int | None:
    patterns = [
        r"(?:at\s+least|min(?:imum)?|>=)\s*(-?\d+)\s*(?:seat|seats|ticket|tickets)?",
        r"(-?\d+)\s*\+\s*(?:seat|seats|ticket|tickets)",
        r"(?:book|hold|reserve|need|want)\s+(-?\d+)\s*(?:seat|seats|ticket|tickets)?",
        r"(-?\d+)\s+(?:seat|seats|ticket|tickets)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None


def _extract_min_seats(text: str) -> int | None:
    val = _extract_explicit_seat_number(text)
    if val is not None and val > 0:
        return val
    return None


def _matches_event_query(event: EventOut, query_tokens: list[str]) -> bool:
    haystack = f"{event.title} {event.description} {event.venue}".lower()
    expanded_tokens: list[str] = []
    for token in query_tokens:
        expanded_tokens.append(token)
        if token in _CATEGORY_KEYWORDS:
            expanded_tokens.extend(_CATEGORY_KEYWORDS[token])
    return any(tok in haystack for tok in expanded_tokens)


def answer_assistant_query(
    db: Session,
    *,
    current_user: User,
    message: str,
    current_event_id: UUID | None = None,
) -> AssistantQueryResponse:
    """Read-only rule-based assistant backed strictly by live PostgreSQL queries."""
    now = utc_now()
    cleaned = message.strip()
    lower = cleaned.lower()

    published_events = [
        _to_event_out(db, ev, now)
        for ev in db.scalars(
            select(Event)
            .options(joinedload(Event.organiser))
            .where(Event.status == EventStatus.PUBLISHED)
            .order_by(Event.starts_at.asc())
        ).all()
    ]

    user_holds = [
        _to_hold_out(h, now)
        for h in db.scalars(
            select(SeatHold)
            .options(joinedload(SeatHold.event))
            .where(SeatHold.user_id == current_user.id)
            .order_by(SeatHold.created_at.desc())
        ).all()
    ]
    user_bookings = [
        _to_booking_out(b)
        for b in db.scalars(
            select(Booking)
            .options(joinedload(Booking.event))
            .where(Booking.user_id == current_user.id)
            .order_by(Booking.created_at.desc())
        ).all()
    ]

    active_holds = [h for h in user_holds if h.status == HoldStatus.ACTIVE]
    confirmed_bookings = [
        b for b in user_bookings if b.status == BookingStatus.CONFIRMED
    ]
    upcoming_bookings = [
        b
        for b in confirmed_bookings
        if b.event_starts_at is None or b.event_starts_at >= now
    ]

    # 1. Cancellation / status explanation & guided cancel
    if any(
        kw in lower
        for kw in ("cancel", "refund", "status", "expire", "expiry", "idempoten")
    ) and not any(kw in lower for kw in ("find ", "search ", "at least")):
        if "cancel" in lower and ("my" in lower or "booking" in lower):
            actions = [
                AssistantAction(
                    label=f"Review & Cancel: {b.event_title or 'Booking'} ({b.seat_count} seats)",
                    kind="cancel_booking_intent",
                    target_path="/bookings",
                    booking_id=b.id,
                    event_id=b.event_id,
                    seat_count=b.seat_count,
                )
                for b in upcoming_bookings[:3]
            ]
            if not actions:
                actions.append(
                    AssistantAction(
                        label="Open My Bookings",
                        kind="navigate",
                        target_path="/bookings",
                    )
                )
            reply = (
                f"You currently have {len(upcoming_bookings)} confirmed upcoming booking(s). "
                "For safety, cancellations require explicit confirmation on the My Bookings page. "
                "Once cancelled, your seats are immediately returned to live event availability."
            )
            return AssistantQueryResponse(
                reply=reply,
                bookings=upcoming_bookings[:5],
                actions=actions,
                server_time=now,
            )

        reply = (
            "Here is how SeatSure statuses work:\n"
            "• Active Hold: Seats are reserved for you for 2 minutes while you confirm.\n"
            "• Confirmed Booking: Locked in via an Idempotency-Key so retries never double-book.\n"
            "• Released / Expired: Hold was cancelled by you or passed its UTC deadline; seats return to inventory.\n"
            "• Cancelled: Booking was cancelled by you; seats are restored immediately."
        )
        return AssistantQueryResponse(
            reply=reply,
            actions=[
                AssistantAction(
                    label="Open My Bookings",
                    kind="navigate",
                    target_path="/bookings",
                )
            ],
            server_time=now,
        )

    # 2. User bookings & active holds lookup
    if any(
        kw in lower
        for kw in ("my booking", "my bookings", "my hold", "my holds", "upcoming booking", "my tickets")
    ):
        reply = (
            f"You have {len(upcoming_bookings)} upcoming confirmed booking(s), "
            f"{len(confirmed_bookings)} total confirmed booking(s), and "
            f"{len(active_holds)} active seat hold(s)."
        )
        if not upcoming_bookings and not active_holds:
            reply += " Browse Events to reserve seats for an upcoming event."
        return AssistantQueryResponse(
            reply=reply,
            holds=active_holds[:5],
            bookings=user_bookings[:5],
            actions=[
                AssistantAction(
                    label="Go to My Bookings",
                    kind="navigate",
                    target_path="/bookings",
                ),
                AssistantAction(
                    label="Explore Events",
                    kind="navigate",
                    target_path="/events",
                ),
            ],
            server_time=now,
        )

    # 3. Current event availability or named event availability
    current_event = (
        next((e for e in published_events if e.id == current_event_id), None)
        if current_event_id is not None
        else None
    )
    if (
        "this event" in lower
        or "how many seats" in lower
        or ("availability" in lower and "all" not in lower)
    ):
        target_event = current_event
        unmatched_query: str | None = None
        if target_event is None and published_events:
            avail_stop = {
                "how", "many", "seats", "seat", "are", "available", "for",
                "the", "event", "availability", "left", "remaining", "of", "is", "this",
            }
            q_tokens = [
                w for w in re.findall(r"[a-z0-9]+", lower) if w not in avail_stop
            ]
            if q_tokens:
                scored = [
                    (
                        sum(
                            1
                            for tok in q_tokens
                            if tok in f"{ev.title} {ev.venue}".lower()
                        ),
                        ev,
                    )
                    for ev in published_events
                ]
                scored.sort(key=lambda pair: pair[0], reverse=True)
                if scored[0][0] > 0:
                    target_event = scored[0][1]
                else:
                    unmatched_query = " ".join(q_tokens)

        if target_event is not None:
            av = target_event.availability
            reply = (
                f'"{target_event.title}" currently has {av.available_seats} seat(s) available '
                f"(Capacity: {av.capacity}, Active Holds: {av.active_holds}, Confirmed: {av.confirmed_bookings})."
            )
            return AssistantQueryResponse(
                reply=reply,
                events=[target_event],
                actions=[
                    AssistantAction(
                        label=f"Book on {target_event.title}",
                        kind="navigate",
                        target_path=f"/events/{target_event.id}",
                        event_id=target_event.id,
                    )
                ],
                server_time=now,
            )

        if unmatched_query is not None:
            return AssistantQueryResponse(
                reply=(
                    f'I could not find a published event matching "{unmatched_query}" in live PostgreSQL records. '
                    "Here are the currently published events:"
                ),
                events=published_events[:5],
                actions=[
                    AssistantAction(
                        label="Browse All Events",
                        kind="navigate",
                        target_path="/events",
                    )
                ],
                server_time=now,
            )

        if published_events:
            summary_lines = [
                f"• {ev.title}: {ev.availability.available_seats}/{ev.availability.capacity} available"
                for ev in published_events[:5]
            ]
            return AssistantQueryResponse(
                reply="Here is live seat availability across published events:\n"
                + "\n".join(summary_lines),
                events=published_events[:5],
                actions=[
                    AssistantAction(
                        label=f"View {ev.title}",
                        kind="navigate",
                        target_path=f"/events/{ev.id}",
                        event_id=ev.id,
                    )
                    for ev in published_events[:3]
                ],
                server_time=now,
            )

        return AssistantQueryResponse(
            reply="There are currently no published events in SeatSure.",
            actions=[
                AssistantAction(
                    label="Browse Events",
                    kind="navigate",
                    target_path="/events",
                )
            ],
            server_time=now,
        )

    # 3b. How-to booking process guidance
    if any(kw in lower for kw in ("how does booking", "how to book", "booking process", "how do i book", "how do holds work")):
        return AssistantQueryResponse(
            reply=(
                "Booking on SeatSure takes 3 guaranteed steps:\n"
                "1. Hold Seats: Open an event and lock 1–50 available seats for 2 minutes under a PostgreSQL row lock.\n"
                "2. Confirm Booking: Click Confirm Booking before the UTC countdown expires; a unique Idempotency-Key protects retries.\n"
                "3. Manage Anytime: Release active holds or cancel confirmed bookings from My Bookings to restore availability immediately."
            ),
            actions=[
                AssistantAction(
                    label="Explore Events",
                    kind="navigate",
                    target_path="/events",
                ),
                AssistantAction(
                    label="Open My Bookings",
                    kind="navigate",
                    target_path="/bookings",
                ),
            ],
            server_time=now,
        )

    # 4. Booking guidance ("I want to book 2 seats") -> NEVER mutates DB without explicit user confirmation
    if any(kw in lower for kw in ("book", "hold", "reserve")) and not any(
        kw in lower for kw in ("my booking", "how does", "how to")
    ):
        explicit_num = _extract_explicit_seat_number(lower)
        if explicit_num is not None and (explicit_num <= 0 or explicit_num > 50):
            return AssistantQueryResponse(
                reply=(
                    "A single seat hold must request between 1 and 50 seats. "
                    "Please enter a valid seat quantity within that range."
                ),
                actions=[
                    AssistantAction(
                        label="Browse Events",
                        kind="navigate",
                        target_path="/events",
                    )
                ],
                server_time=now,
            )

        requested_seats = explicit_num if explicit_num is not None else 1

        book_stop = {
            "i", "want", "to", "book", "hold", "reserve", "need", "please",
            "can", "you", "for", "a", "an", "the", "seat", "seats", "ticket", "tickets", "me",
        }
        book_tokens = [
            w for w in re.findall(r"[a-z0-9]+", lower)
            if w not in book_stop and not w.lstrip("-").isdigit()
        ]

        if book_tokens:
            scored_matches: list[tuple[int, EventOut]] = []
            for ev in published_events:
                haystack = f"{ev.title} {ev.description} {ev.venue}".lower()
                score = sum(
                    1
                    for tok in book_tokens
                    if tok in haystack
                    or any(
                        alias in haystack
                        for alias in _CATEGORY_KEYWORDS.get(tok, ())
                    )
                )
                if score > 0:
                    scored_matches.append((score, ev))
            scored_matches.sort(key=lambda pair: pair[0], reverse=True)
            top_score = scored_matches[0][0] if scored_matches else 0
            named_matches = [ev for sc, ev in scored_matches if sc == top_score]
        else:
            named_matches = []

        if book_tokens and not named_matches:
            return AssistantQueryResponse(
                reply=(
                    f'I could not find a published event matching "{" ".join(book_tokens)}" to reserve {requested_seats} seat(s). '
                    "Here are available events you can check instead:"
                ),
                events=[e for e in published_events if e.availability.available_seats >= requested_seats][:4],
                actions=[
                    AssistantAction(
                        label="Explore All Events",
                        kind="navigate",
                        target_path="/events",
                    )
                ],
                server_time=now,
            )

        pool = named_matches if named_matches else published_events
        target_events = [
            ev
            for ev in pool
            if ev.availability.available_seats >= requested_seats
        ]
        if (
            not named_matches
            and current_event is not None
            and current_event.availability.available_seats >= requested_seats
        ):
            target_events = [current_event] + [
                ev for ev in target_events if ev.id != current_event.id
            ]

        if not target_events:
            if named_matches:
                ev0 = named_matches[0]
                return AssistantQueryResponse(
                    reply=(
                        f'"{ev0.title}" only has {ev0.availability.available_seats} seat(s) available right now, '
                        f"which is fewer than the {requested_seats} seat(s) requested."
                    ),
                    events=named_matches[:3],
                    actions=[
                        AssistantAction(
                            label=f"View {ev0.title}",
                            kind="navigate",
                            target_path=f"/events/{ev0.id}",
                            event_id=ev0.id,
                        )
                    ],
                    server_time=now,
                )
            return AssistantQueryResponse(
                reply=(
                    f"No published events currently have {requested_seats} seat(s) available. "
                    "Try requesting fewer seats or refreshing live availability."
                ),
                events=published_events[:4],
                actions=[
                    AssistantAction(
                        label="Browse All Events",
                        kind="navigate",
                        target_path="/events",
                    )
                ],
                server_time=now,
            )

        top = target_events[:3]
        actions = [
            AssistantAction(
                label=f"Select {requested_seats} seat(s) for {ev.title}",
                kind="confirm_hold_intent",
                target_path=f"/events/{ev.id}",
                event_id=ev.id,
                seat_count=requested_seats,
            )
            for ev in top
        ]
        reply = (
            f"I found {len(target_events)} event(s) with at least {requested_seats} seat(s) available. "
            "No seats have been locked yet—click an option below to review details and explicitly confirm your 2-minute hold."
        )
        return AssistantQueryResponse(
            reply=reply,
            events=top,
            actions=actions,
            server_time=now,
        )

    # 5. Organiser summary (only for authenticated organisers)
    if "organiser" in lower or "organizer" in lower or "my event" in lower:
        if current_user.role != UserRole.ORGANISER:
            return AssistantQueryResponse(
                reply="Organiser dashboards and event management tools are restricted to accounts with the Organiser role.",
                actions=[
                    AssistantAction(
                        label="Explore Events",
                        kind="navigate",
                        target_path="/events",
                    )
                ],
                server_time=now,
            )
        my_events = [e for e in published_events if e.organiser_id == current_user.id]
        return AssistantQueryResponse(
            reply=f"You manage {len(my_events)} published event(s). Open the Organiser Hub to create events, edit details, or inspect booking activity.",
            events=my_events[:5],
            actions=[
                AssistantAction(
                    label="Open Organiser Hub",
                    kind="navigate",
                    target_path="/organiser",
                )
            ],
            server_time=now,
        )

    # 6. Event discovery by seat threshold and/or keyword/category
    min_seats = _extract_min_seats(lower)
    stop_words = {
        "find",
        "show",
        "me",
        "events",
        "event",
        "with",
        "at",
        "least",
        "seats",
        "seat",
        "available",
        "for",
        "the",
        "any",
        "are",
        "there",
        "all",
        "upcoming",
        "how",
        "many",
        "tickets",
        "ticket",
        "in",
        "on",
    }
    raw_words = re.findall(r"[a-z0-9]+", lower)
    free_only = "free" in raw_words
    keywords = [
        w
        for w in raw_words
        if w not in stop_words and w != "free" and not w.isdigit()
    ]

    matched = published_events
    if free_only:
        matched = [e for e in matched if e.price_cents == 0]
    if min_seats is not None:
        matched = [e for e in matched if e.availability.available_seats >= min_seats]
    if keywords:
        keyword_matched = [e for e in matched if _matches_event_query(e, keywords)]
        matched = keyword_matched

    if not matched and not published_events:
        return AssistantQueryResponse(
            reply="There are currently no published events in SeatSure.",
            actions=[
                AssistantAction(
                    label="Open Events Page",
                    kind="navigate",
                    target_path="/events",
                )
            ],
            server_time=now,
        )

    if matched:
        criteria_parts: list[str] = []
        if free_only:
            criteria_parts.append("that are free")
        if keywords:
            criteria_parts.append(f"matching {', '.join(keywords)}")
        if min_seats is not None:
            criteria_parts.append(f"with at least {min_seats} seat(s) available")
        criteria_text = f" {' '.join(criteria_parts)}" if criteria_parts else ""
        reply = f"Found {len(matched)} live event(s){criteria_text}:"
        actions = [
            AssistantAction(
                label=f"View {ev.title} ({ev.availability.available_seats} left)",
                kind="navigate",
                target_path=f"/events/{ev.id}",
                event_id=ev.id,
            )
            for ev in matched[:3]
        ]
        return AssistantQueryResponse(
            reply=reply,
            events=matched[:6],
            actions=actions,
            server_time=now,
        )

    # Fallback: show available published events honestly
    available_now = [e for e in published_events if e.availability.available_seats > 0]
    return AssistantQueryResponse(
        reply=(
            "I could not find an exact match for that filter in live PostgreSQL records. "
            f"There are currently {len(available_now)} published event(s) with open seats:"
        ),
        events=available_now[:5],
        actions=[
            AssistantAction(
                label="Browse All Events",
                kind="navigate",
                target_path="/events",
            )
        ],
        server_time=now,
    )
