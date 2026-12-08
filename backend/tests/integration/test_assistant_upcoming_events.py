from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event as sqlalchemy_event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models.event import Event, EventStatus
from app.models.seat import EventSeat
from app.models.user import User, UserRole
from app.services import assistant as assistant_service

pytestmark = pytest.mark.postgres


def _create_user(db: Session, *, now: datetime) -> User:
    user = User(
        id=uuid4(),
        email=f"{uuid4()}@example.test",
        full_name="Upcoming Events Test",
        password_hash="test-only",
        role=UserRole.ATTENDEE,
        created_at=now,
    )
    db.add(user)
    db.flush()
    return user


def _create_event(
    db: Session,
    *,
    organiser_id: UUID,
    title: str,
    starts_at: datetime,
    now: datetime,
    description: str = "Assistant category regression test",
    venue: str = "Test Venue",
    capacity: int = 20,
    price_cents: int = 1000,
    category: str = "Technology",
    seating_mode: str = "general",
    layout_rows: int | None = None,
    layout_cols: int | None = None,
) -> Event:
    event = Event(
        id=uuid4(),
        organiser_id=organiser_id,
        title=title,
        description=description,
        venue=venue,
        starts_at=starts_at,
        capacity=capacity,
        price_cents=price_cents,
        category=category,
        seating_mode=seating_mode,
        layout_rows=layout_rows,
        layout_cols=layout_cols,
        status=EventStatus.PUBLISHED,
        created_at=now,
    )
    db.add(event)
    db.flush()
    return event


def _answer_without_external_provider(
    db: Session,
    *,
    user: User,
    message: str,
    now: datetime,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(assistant_service, "utc_now", lambda: now)
    monkeypatch.setattr(
        assistant_service,
        "_with_openrouter",
        lambda response, **_kwargs: response,
    )
    return assistant_service.answer_assistant_query(
        db,
        current_user=user,
        message=message,
    )


def test_upcoming_search_filters_past_in_postgres_and_includes_start_boundary(
    pg_session_factory,
    pg_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        past = _create_event(
            db,
            organiser_id=user.id,
            title="Past Technology Event",
            starts_at=now - timedelta(microseconds=1),
            now=now,
        )
        current = _create_event(
            db,
            organiser_id=user.id,
            title="Technology Event At Start Time",
            starts_at=now,
            now=now,
        )
        future = _create_event(
            db,
            organiser_id=user.id,
            title="Future Technology Event",
            starts_at=now + timedelta(microseconds=1),
            now=now,
        )
        offset_boundary = _create_event(
            db,
            organiser_id=user.id,
            title="Timezone Boundary Event",
            starts_at=now.astimezone(timezone(timedelta(hours=5, minutes=30))),
            now=now,
        )
        db.commit()

        statements: list[str] = []

        def capture_event_query(_conn, _cursor, statement, _params, _context, _many):
            if "from events" in statement.lower() and "events.status" in statement.lower():
                statements.append(statement.lower())

        sqlalchemy_event.listen(pg_engine, "before_cursor_execute", capture_event_query)
        try:
            response = _answer_without_external_provider(
                db,
                user=user,
                message="Show upcoming events",
                now=now,
                monkeypatch=monkeypatch,
            )
        finally:
            sqlalchemy_event.remove(
                pg_engine, "before_cursor_execute", capture_event_query
            )

        assert {event.id for event in response.events} == {
            current.id,
            future.id,
            offset_boundary.id,
        }
        assert past.id not in {event.id for event in response.events}
        assert any("events.starts_at >=" in statement for statement in statements)


def test_normal_event_search_can_return_a_past_event(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        past = _create_event(
            db,
            organiser_id=user.id,
            title="Past Technology Meetup",
            starts_at=now - timedelta(days=1),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Find past technology events",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [past.id]


def test_upcoming_search_with_no_future_events_has_clear_reply(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        _create_event(
            db,
            organiser_id=user.id,
            title="Past Technology Meetup",
            starts_at=now - timedelta(days=1),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Show upcoming events",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert response.events == []
        assert response.reply == (
            "There are currently no upcoming published events in SeatSure."
        )


def test_category_search_uses_the_category_field_not_event_text(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        expected = _create_event(
            db,
            organiser_id=user.id,
            title="Neutral Listing",
            description="A general community gathering",
            category="Technology",
            starts_at=now + timedelta(days=1),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Technology Mention in Title",
            description="A community social",
            category="Community",
            starts_at=now + timedelta(days=2),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Neutral Community Listing",
            description="A workshop about technology",
            category="Community",
            starts_at=now + timedelta(days=3),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Find technology events",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [expected.id]


def test_category_search_normalizes_case_whitespace_and_existing_aliases(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        technology = _create_event(
            db,
            organiser_id=user.id,
            title="Neutral Technology Listing",
            category="Technology",
            starts_at=now + timedelta(days=1),
            now=now,
        )
        music = _create_event(
            db,
            organiser_id=user.id,
            title="Neutral Music Listing",
            category="Music & Arts",
            starts_at=now + timedelta(days=2),
            now=now,
        )
        db.commit()

        technology_response = _answer_without_external_provider(
            db,
            user=user,
            message="  RECOMMEND   TECHNOLOGY   EVENTS ",
            now=now,
            monkeypatch=monkeypatch,
        )
        music_response = _answer_without_external_provider(
            db,
            user=user,
            message="Recommend music and arts events",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in technology_response.events] == [technology.id]
        assert [event.id for event in music_response.events] == [music.id]


def test_nonexistent_category_returns_clear_no_match_response(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        _create_event(
            db,
            organiser_id=user.id,
            title="Technology Listing",
            category="Technology",
            starts_at=now + timedelta(days=1),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Recommend events in category Astronomy",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert response.events == []
        assert "couldn't find the requested category 'astronomy'" in response.reply


def test_existing_category_with_no_upcoming_events_is_distinguished(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        _create_event(
            db,
            organiser_id=user.id,
            title="Past Workshop",
            category="Workshop",
            starts_at=now - timedelta(days=1),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Future Technology Event",
            category="Technology",
            starts_at=now + timedelta(days=1),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Recommend workshops",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert response.events == []
        assert "no upcoming published events" in response.reply.lower()
        assert "'Workshop' category" in response.reply


def test_category_recommendation_combines_with_budget_filter(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        within_budget = _create_event(
            db,
            organiser_id=user.id,
            title="Neutral Technology Listing",
            category="Technology",
            price_cents=1500,
            starts_at=now + timedelta(days=1),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Another Technology Listing",
            category="Technology",
            price_cents=3500,
            starts_at=now + timedelta(days=2),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Technology Mention in Community Title",
            category="Community",
            price_cents=1000,
            starts_at=now + timedelta(days=3),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Recommend technology events under $20",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [within_budget.id]


def test_category_recommendation_combines_with_upcoming_filter(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        past = _create_event(
            db,
            organiser_id=user.id,
            title="Past Technology Listing",
            category="Technology",
            starts_at=now - timedelta(days=1),
            now=now,
        )
        future = _create_event(
            db,
            organiser_id=user.id,
            title="Future Technology Listing",
            category="Technology",
            starts_at=now + timedelta(days=1),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Recommend upcoming technology events",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [future.id]
        assert past.id not in {event.id for event in response.events}


def test_category_search_combines_with_location_and_availability_filters(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        expected = _create_event(
            db,
            organiser_id=user.id,
            title="Neutral Listing",
            category="Technology",
            venue="Bengaluru Hall",
            capacity=5,
            starts_at=now + timedelta(days=1),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Technology Listing",
            category="Technology",
            venue="Mumbai Hall",
            capacity=5,
            starts_at=now + timedelta(days=2),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Technology Mention in Community Listing",
            category="Community",
            venue="Bengaluru Community Hall",
            capacity=5,
            starts_at=now + timedelta(days=3),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Low Availability Technology Listing",
            category="Technology",
            venue="Bengaluru Small Hall",
            capacity=1,
            starts_at=now + timedelta(days=4),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message=(
                "Find technology events in Bengaluru with at least 2 seats available"
            ),
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [expected.id]


def test_event_search_without_category_request_keeps_keyword_matching(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        technology = _create_event(
            db,
            organiser_id=user.id,
            title="Technology Mention in Title",
            category="Community",
            starts_at=now + timedelta(days=1),
            now=now,
        )
        community = _create_event(
            db,
            organiser_id=user.id,
            title="Unrelated Community Listing",
            category="Community",
            starts_at=now + timedelta(days=2),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Find events",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert {event.id for event in response.events} == {
            technology.id,
            community.id,
        }


def test_combined_recommendation_and_seat_suggestions_keep_all_filters(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        expected = _create_event(
            db,
            organiser_id=user.id,
            title="Filtered Bengaluru Technology Event",
            category="Technology",
            venue="Bengaluru Hall",
            capacity=4,
            price_cents=1500,
            seating_mode="assigned",
            layout_rows=1,
            layout_cols=4,
            starts_at=now + timedelta(days=1),
            now=now,
        )
        past = _create_event(
            db,
            organiser_id=user.id,
            title="Past Bengaluru Technology Event",
            category="Technology",
            venue="Bengaluru Hall",
            capacity=4,
            price_cents=1000,
            starts_at=now - timedelta(days=1),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Over Budget Bengaluru Technology Event",
            category="Technology",
            venue="Bengaluru Hall",
            capacity=4,
            price_cents=2500,
            starts_at=now + timedelta(days=2),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Remote Technology Event",
            category="Technology",
            venue="Mumbai Hall",
            capacity=4,
            price_cents=1500,
            starts_at=now + timedelta(days=3),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Limited Bengaluru Technology Event",
            category="Technology",
            venue="Bengaluru Hall",
            capacity=1,
            price_cents=1500,
            starts_at=now + timedelta(days=4),
            now=now,
        )
        _create_event(
            db,
            organiser_id=user.id,
            title="Bengaluru Community Event",
            category="Community",
            venue="Bengaluru Hall",
            capacity=4,
            price_cents=1000,
            starts_at=now + timedelta(days=5),
            now=now,
        )
        for seat_number in range(1, 5):
            db.add(
                EventSeat(
                    event_id=expected.id,
                    section="Main",
                    row_label="A",
                    row_index=0,
                    seat_number=seat_number,
                    seat_label=f"A{seat_number}",
                    quality_score=50,
                )
            )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message=(
                "Recommend upcoming technology events under $20 in Bengaluru "
                "with at least 2 seats available and suggest seats for them"
            ),
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [expected.id]
        assert past.id not in {event.id for event in response.events}
        assert response.events[0].price_cents == 1500
        assert response.events[0].availability.available_seats == 4
        assert response.seat_suggestions
        assert all(
            suggestion.label.startswith(expected.title)
            for suggestion in response.seat_suggestions
        )
        assert all(
            set(suggestion.seat_labels).issubset({"A1", "A2", "A3", "A4"})
            for suggestion in response.seat_suggestions
        )
        assert "4 available, 0 held, 0 booked, 0 disabled" in response.reply

        filtered_seat_request = _answer_without_external_provider(
            db,
            user=user,
            message="Suggest seats for upcoming technology events",
            now=now,
            monkeypatch=monkeypatch,
        )
        assert past.id not in {
            event.id for event in filtered_seat_request.events
        }
        assert all(
            event.category == "Technology"
            and event.starts_at >= now
            for event in filtered_seat_request.events
        )
        assert filtered_seat_request.seat_suggestions
        assert all(
            suggestion.label.startswith(expected.title)
            for suggestion in filtered_seat_request.seat_suggestions
        )


def test_recommendation_with_available_seats_stays_on_recommendation_path(
    pg_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2030, 5, 6, 12, 0, tzinfo=timezone.utc)
    with pg_session_factory() as db:
        user = _create_user(db, now=now)
        expected = _create_event(
            db,
            organiser_id=user.id,
            title="Future Technology With Inventory",
            category="Technology",
            capacity=5,
            starts_at=now + timedelta(days=1),
            now=now,
        )
        past = _create_event(
            db,
            organiser_id=user.id,
            title="Past Technology With Inventory",
            category="Technology",
            capacity=5,
            starts_at=now - timedelta(days=1),
            now=now,
        )
        db.commit()

        response = _answer_without_external_provider(
            db,
            user=user,
            message="Recommend upcoming technology events with available seats.",
            now=now,
            monkeypatch=monkeypatch,
        )

        assert [event.id for event in response.events] == [expected.id]
        assert response.seat_suggestions == []
        assert past.id not in {event.id for event in response.events}
