from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import create_app
from app.models.booking import Booking, BookingStatus
from app.models.event import Event, EventStatus
from app.models.user import User, UserRole
from app.schemas.event import EventAvailability
from app.services import assistant as assistant_service
from app.services import serializers as serializers_service
from app.schemas.assistant import AssistantConversationMessage
from app.schemas.seat import SeatSuggestionOut

pytestmark = pytest.mark.unit


def _fake_db_with_data(events: list[Event], holds: list, bookings: list[Booking]) -> MagicMock:
    db = MagicMock()
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: events),
        SimpleNamespace(all=lambda: holds),
        SimpleNamespace(all=lambda: bookings),
    ]
    _fake_category_query(db, events)
    return db


def _fake_category_query(db: MagicMock, events: list[Event]) -> None:
    categories = list(dict.fromkeys(event.category for event in events if event.category))

    def execute(statement, *_args, **_kwargs):
        if "events.category" in str(statement).lower():
            return SimpleNamespace(
                scalars=lambda: SimpleNamespace(all=lambda: categories)
            )
        return MagicMock()

    db.execute.side_effect = execute


def test_assistant_requires_authentication() -> None:
    app = create_app()
    with TestClient(app) as client:
        res = client.post("/api/v1/assistant/query", json={"message": "Find tech events"})
        assert res.status_code == 401


def test_assistant_filters_real_events_by_category_and_min_seats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    ev_tech = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Cloud & AI Summit",
        description="Software architecture conference",
        venue="Hall A",
        starts_at=datetime.now(timezone.utc) + timedelta(days=4),
        capacity=10,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    ev_music = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Midnight Jazz Night",
        description="Live acoustic concert",
        venue="Lounge B",
        starts_at=datetime.now(timezone.utc) + timedelta(days=6),
        capacity=2,
        price_cents=2500,
        category="Music & Arts",
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )

    def fake_avail_map(_db, events, now=None):
        result = {}
        for event in events:
            avail = 5 if event.id == ev_tech.id else 2
            result[event.id] = EventAvailability(
                capacity=event.capacity,
                active_holds=0,
                confirmed_bookings=event.capacity - avail,
                available_seats=avail,
            )
        return result

    monkeypatch.setattr(
        serializers_service, "get_events_availability_map", fake_avail_map
    )

    db1 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_tech = assistant_service.answer_assistant_query(
        db1, current_user=user, message="Find technology events"
    )
    assert resp_tech.mode == "rule-based"
    assert resp_tech.llm_connected is False
    assert "No external LLM" in resp_tech.limitation_note
    assert [e.id for e in resp_tech.events] == [ev_tech.id]

    db2 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_seats = assistant_service.answer_assistant_query(
        db2, current_user=user, message="Show events with at least 3 seats available"
    )
    assert [e.id for e in resp_seats.events] == [ev_tech.id]

    db3 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_named = assistant_service.answer_assistant_query(
        db3, current_user=user, message="How many seats are available for Jazz Night?"
    )
    assert [e.id for e in resp_named.events] == [ev_music.id]
    assert "2 seat(s) available" in resp_named.reply

    db4 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_missing = assistant_service.answer_assistant_query(
        db4, current_user=user, message="How many seats are available for Phantom Opera?"
    )
    assert "could not find a published event matching" in resp_missing.reply.lower()

    db5 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_shortage = assistant_service.answer_assistant_query(
        db5, current_user=user, message="I want to book 4 seats for Jazz Night"
    )
    assert "only has 2 seat(s) available" in resp_shortage.reply

    # Multi-token match ranks the most specific event first even if both share "summit"
    ev_summit = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="General Summit",
        description="Community gathering",
        venue="Hall C",
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        capacity=10,
        price_cents=0,
        category="Community",
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    db5b = _fake_db_with_data([ev_summit, ev_tech], [], [])
    resp_specific = assistant_service.answer_assistant_query(
        db5b, current_user=user, message="I want to book 8 seats for Cloud & AI Summit"
    )
    assert "Cloud & AI Summit" in resp_specific.reply
    assert "only has 5 seat(s) available" in resp_specific.reply

    db6 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_invalid_zero = assistant_service.answer_assistant_query(
        db6, current_user=user, message="I want to book 0 seats"
    )
    assert "between 1 and 50 seats" in resp_invalid_zero.reply

    db7 = _fake_db_with_data([ev_tech, ev_music], [], [])
    resp_howto = assistant_service.answer_assistant_query(
        db7, current_user=user, message="How does booking work?"
    )
    assert "3 guaranteed steps" in resp_howto.reply


def test_assistant_rejects_empty_message_with_422() -> None:
    app = create_app()
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as client:
        res = client.post("/api/v1/assistant/query", json={"message": ""})
        assert res.status_code == 422
    app.dependency_overrides.clear()


def test_assistant_booking_intent_is_read_only_and_requires_confirmation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    ev = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="FastAPI Summit",
        description="Backend engineering",
        venue="Hall 1",
        starts_at=datetime.now(timezone.utc) + timedelta(days=2),
        capacity=10,
        price_cents=0,
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        serializers_service,
        "get_events_availability_map",
        lambda _db, events, now=None: {
            e.id: EventAvailability(
                capacity=10, active_holds=0, confirmed_bookings=0, available_seats=10
            )
            for e in events
        },
    )

    db = _fake_db_with_data([ev], [], [])
    resp = assistant_service.answer_assistant_query(
        db, current_user=user, message="I want to book 2 seats"
    )
    assert "No seats have been locked yet" in resp.reply
    assert any(a.kind == "confirm_hold_intent" and a.seat_count == 2 for a in resp.actions)
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_assistant_recommendations_apply_category_budget_and_exact_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=now,
    )
    target_date = (now + timedelta(days=3)).date()
    matching = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Technology Workshop",
        description="Hands-on software lab",
        venue="Hall A",
        starts_at=datetime.combine(target_date, datetime.min.time(), tzinfo=timezone.utc),
        capacity=20,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    over_budget = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Technology Summit",
        description="Cloud conference",
        venue="Hall B",
        starts_at=matching.starts_at + timedelta(hours=2),
        capacity=20,
        price_cents=3500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    wrong_category = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Music Festival",
        description="Live concert",
        venue="Park",
        starts_at=matching.starts_at + timedelta(hours=3),
        capacity=20,
        price_cents=1000,
        category="Music & Arts",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    rows = [matching, over_budget, wrong_category]

    def fake_avail_map(_db, events, now=None):
        return {
            event.id: EventAvailability(
                capacity=event.capacity,
                active_holds=0,
                confirmed_bookings=0,
                available_seats=event.capacity,
            )
            for event in events
        }

    monkeypatch.setattr(
        serializers_service, "get_events_availability_map", fake_avail_map
    )
    db = MagicMock()
    db.scalars.return_value = SimpleNamespace(all=lambda: rows)
    _fake_category_query(db, rows)

    response = assistant_service.answer_assistant_query(
        db,
        current_user=user,
        message=f"Recommend technology events under $20 on {target_date.isoformat()}",
    )

    assert [event.id for event in response.events] == [matching.id]
    assert "budget up to $20.00" in response.reply


def test_assistant_uses_conversation_context_for_follow_up_filters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=now,
    )
    technology = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Technology Workshop",
        description="Hands-on software lab",
        venue="Hall A",
        starts_at=now + timedelta(days=3),
        capacity=20,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    music = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Music Festival",
        description="Live concert",
        venue="Park",
        starts_at=now + timedelta(days=3),
        capacity=20,
        price_cents=1000,
        category="Music",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    rows = [technology, music]
    monkeypatch.setattr(
        serializers_service,
        "get_events_availability_map",
        lambda _db, events, now=None: {
            event.id: EventAvailability(
                capacity=event.capacity,
                active_holds=0,
                confirmed_bookings=0,
                available_seats=event.capacity,
            )
            for event in events
        },
    )
    db = MagicMock()
    db.scalars.return_value = SimpleNamespace(all=lambda: rows)
    _fake_category_query(db, rows)

    response = assistant_service.answer_assistant_query(
        db,
        current_user=user,
        message="What about under $20?",
        conversation_history=[
            AssistantConversationMessage(
                role="user",
                content="Find technology events",
            )
        ],
    )

    assert [event.id for event in response.events] == [technology.id]


def test_assistant_returns_live_seat_suggestions_for_named_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=now,
    )
    event = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Cloud AI Summit",
        description="Technology conference",
        venue="Hall A",
        starts_at=now + timedelta(days=4),
        capacity=10,
        price_cents=1500,
        category="Technology",
        seating_mode="assigned",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    monkeypatch.setattr(
        serializers_service,
        "get_events_availability_map",
        lambda _db, events, now=None: {
            item.id: EventAvailability(
                capacity=10,
                active_holds=0,
                confirmed_bookings=0,
                available_seats=10,
            )
            for item in events
        },
    )
    suggestion = SeatSuggestionOut(
        kind="best_adjacent",
        label="Best Adjacent Pick · Row A (A1, A2)",
        reason="Highest center-stage proximity with contiguous seating.",
        is_adjacent=True,
        average_score=90,
        seat_ids=[uuid4(), uuid4()],
        seat_labels=["A1", "A2"],
    )
    monkeypatch.setattr(
        assistant_service,
        "build_event_seat_map_response",
        lambda *_args, **_kwargs: SimpleNamespace(
            suggestions=[suggestion],
            suggestion_note=None,
            summary=SimpleNamespace(
                available_seats=10,
                held_seats=0,
                booked_seats=0,
                disabled_seats=0,
            ),
        ),
    )
    db = MagicMock()
    db.scalars.return_value = SimpleNamespace(all=lambda: [event])
    _fake_category_query(db, [event])
    db.get.return_value = event

    response = assistant_service.answer_assistant_query(
        db,
        current_user=user,
        message="Recommend 2 seats for Cloud AI Summit",
    )

    assert response.events[0].id == event.id
    assert response.seat_suggestions[0].seat_labels == ["A1", "A2"]


def test_assistant_explains_fairqueue_and_group_status_from_user_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        assistant_service,
        "list_my_waitlist_entries",
        lambda _db, *, user_id: [],
    )
    monkeypatch.setattr(
        assistant_service,
        "list_my_groups",
        lambda _db, *, user_id: [],
    )

    waitlist = assistant_service.answer_assistant_query(
        MagicMock(),
        current_user=user,
        message="Show my FairQueue status",
    )
    groups = assistant_service.answer_assistant_query(
        MagicMock(),
        current_user=user,
        message="Show my group bookings",
    )

    assert "don't currently have a FairQueue entry" in waitlist.reply
    assert waitlist.actions[0].target_path == "/events"
    assert "don't have any group bookings" in groups.reply
    assert groups.actions[0].target_path == "/groups"


def test_assistant_uses_openrouter_for_public_search_and_falls_back_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    assistant_service.get_settings.cache_clear()
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    event = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Cloud & AI Summit",
        description="Software architecture conference",
        venue="Hall A",
        starts_at=datetime.now(timezone.utc) + timedelta(days=4),
        capacity=10,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        serializers_service,
        "get_events_availability_map",
        lambda _db, events, now=None: {
            item.id: EventAvailability(
                capacity=10,
                active_holds=0,
                confirmed_bookings=0,
                available_seats=10,
            )
            for item in events
        },
    )
    captured: dict = {}
    request_count = 0

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [
                    {"message": {"content": "Sure, let's take a look."}}
                ]
            }

    def fake_post(url, *, headers, json, timeout):
        nonlocal request_count
        request_count += 1
        captured.update(url=url, headers=headers, payload=json, timeout=timeout)
        return FakeResponse()

    monkeypatch.setattr(assistant_service.httpx, "post", fake_post)
    assistant_service.get_settings.cache_clear()
    db = _fake_db_with_data([event], [], [])
    connected = assistant_service.answer_assistant_query(
        db,
        current_user=user,
        message="Find technology events",
        conversation_history=[
            AssistantConversationMessage(role="user", content="Show my booking history"),
            AssistantConversationMessage(role="assistant", content="Your booking is Cloud Summit."),
            AssistantConversationMessage(role="user", content="Find technology events"),
        ],
    )

    assert connected.mode == "openrouter"
    assert connected.llm_connected is True
    assert connected.reply.startswith("Sure, let's take a look.\n\n")
    assert "Found 1 live event(s)" in connected.reply
    assert all(
        "booking" not in item["content"].lower()
        for item in captured["payload"]["messages"][1:]
    )
    serialized_prompt = str(captured["payload"]["messages"])
    assert event.title not in serialized_prompt
    assert "price_cents" not in serialized_prompt
    assert "available_seats" not in serialized_prompt
    assert captured["headers"]["Authorization"] == "Bearer test-openrouter-key"

    private_response = assistant_service.answer_assistant_query(
        _fake_db_with_data([], [], []),
        current_user=user,
        message="Show booking history",
    )
    assert private_response.mode == "rule-based"
    assert request_count == 1

    def failed_post(*_args, **_kwargs):
        raise assistant_service.httpx.TimeoutException("provider timeout")

    monkeypatch.setattr(assistant_service.httpx, "post", failed_post)
    fallback = assistant_service.answer_assistant_query(
        _fake_db_with_data([event], [], []),
        current_user=user,
        message="Find technology events",
    )
    assert fallback.mode == "rule-based"
    assert fallback.llm_connected is False
    assert "OpenRouter is unavailable" in fallback.limitation_note
    assistant_service.get_settings.cache_clear()


@pytest.mark.parametrize(
    ("provider_text", "actual_available_seats"),
    [
        ("The ticket price is $0.00.", 5),
        ("Choose section VIP-9 for the best view.", 5),
        ("There are 999 seats available.", 0),
    ],
)
def test_provider_factual_claims_cannot_override_event_facts(
    monkeypatch: pytest.MonkeyPatch,
    provider_text: str,
    actual_available_seats: int,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    assistant_service.get_settings.cache_clear()
    user = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    event = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Cloud & AI Summit",
        description="Software architecture conference",
        venue="Hall A",
        starts_at=datetime.now(timezone.utc) + timedelta(days=4),
        capacity=10,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        serializers_service,
        "get_events_availability_map",
        lambda _db, events, now=None: {
            item.id: EventAvailability(
                capacity=10,
                active_holds=2,
                confirmed_bookings=3,
                available_seats=actual_available_seats,
            )
            for item in events
        },
    )
    monkeypatch.setattr(
        assistant_service,
        "_openrouter_reply",
        lambda **_kwargs: provider_text,
    )
    assistant_service.get_settings.cache_clear()

    response = assistant_service.answer_assistant_query(
        _fake_db_with_data([event], [], []),
        current_user=user,
        message="Find technology events",
    )

    assert response.mode == "rule-based"
    assert response.llm_connected is True
    assert response.events[0].price_cents == 1500
    assert (
        response.events[0].availability.available_seats
        == actual_available_seats
    )
    assert provider_text not in response.reply
    assert "did not pass the neutral introduction allowlist" in response.limitation_note
    assistant_service.get_settings.cache_clear()


def test_recommendation_and_seat_suggestion_intents_are_distinct() -> None:
    recommendation_with_availability = (
        "Recommend upcoming technology events with available seats."
    )
    recommendation_with_suggestions = (
        "Recommend events and suggest seats for them."
    )
    assert assistant_service._is_preference_search(recommendation_with_availability)
    assert not assistant_service._is_seat_suggestion_query(
        recommendation_with_availability
    )
    assert assistant_service._is_preference_search(recommendation_with_suggestions)
    assert assistant_service._is_seat_suggestion_query(
        recommendation_with_suggestions
    )
    assert assistant_service._is_seat_suggestion_query(
        "Recommend 2 seats for Cloud AI Summit"
    )
    assert not assistant_service._is_seat_suggestion_query(
        "Recommend technology events"
    )


def test_recommend_available_seat_events_excludes_zero_inventory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid4(),
        email="attendee@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=now,
    )
    available = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Technology Seats Available",
        description="",
        venue="Hall A",
        starts_at=now + timedelta(days=2),
        capacity=5,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    sold_out = Event(
        id=uuid4(),
        organiser_id=uuid4(),
        title="Technology Sold Out",
        description="",
        venue="Hall B",
        starts_at=now + timedelta(days=3),
        capacity=5,
        price_cents=1500,
        category="Technology",
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    monkeypatch.setattr(
        serializers_service,
        "get_events_availability_map",
        lambda _db, events, now=None: {
            event.id: EventAvailability(
                capacity=event.capacity,
                active_holds=0,
                confirmed_bookings=event.capacity - (5 if event.id == available.id else 0),
                available_seats=5 if event.id == available.id else 0,
            )
            for event in events
        },
    )
    db = _fake_db_with_data([available, sold_out], [], [])
    db.scalars.side_effect = [
        SimpleNamespace(all=lambda: [available, sold_out]),
        SimpleNamespace(all=lambda: [available, sold_out]),
    ]
    response = assistant_service.answer_assistant_query(
        db,
        current_user=user,
        message="Recommend upcoming technology events with available seats.",
    )

    assert [event.id for event in response.events] == [available.id]
    assert response.seat_suggestions == []


def test_organiser_activity_requires_organiser_role() -> None:
    app = create_app()
    attendee = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee",
        password_hash="h",
        role=UserRole.ATTENDEE,
        created_at=datetime.now(timezone.utc),
    )
    app.dependency_overrides[get_current_user] = lambda: attendee
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as client:
        res = client.get("/api/v1/events/mine/activity")
        assert res.status_code == 403
    app.dependency_overrides.clear()
