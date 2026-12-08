from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.main import create_app
from app.models.user import User, UserRole
from app.services.group_bookings import generate_invite_token
from app.services.insights import build_organiser_insights

pytestmark = pytest.mark.unit


def test_group_invite_tokens_are_unguessable_and_unique() -> None:
    tokens = {generate_invite_token() for _ in range(50)}
    assert len(tokens) == 50
    for token in tokens:
        assert len(token) >= 40
        assert " " not in token


def test_empty_organiser_insights_returns_zero_metrics_without_estimates() -> None:
    mock_db = MagicMock()
    mock_db.scalars.return_value.all.return_value = []

    res = build_organiser_insights(mock_db, organiser_id=uuid4())
    assert res.summary.total_events == 0
    assert res.summary.live_occupancy_pct == 0.0
    assert res.waitlist.total_entries == 0
    assert res.groups.total_groups == 0
    assert len(res.recommendations) == 1
    assert res.recommendations[0].category == "insufficient_data"
    assert res.recommendations[0].is_estimate is False


def test_insights_rejects_inverted_date_range() -> None:
    mock_db = MagicMock()
    with pytest.raises(ConflictError) as exc:
        build_organiser_insights(
            mock_db,
            organiser_id=uuid4(),
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 1),
        )
    assert exc.value.error_code == "INVALID_DATE_RANGE"


def test_insights_and_group_routes_enforce_auth_and_roles() -> None:
    app = create_app()
    attendee = User(
        id=uuid4(),
        email="att@example.com",
        full_name="Attendee User",
        password_hash="x",
        role=UserRole.ATTENDEE,
    )
    mock_db = MagicMock()
    mock_db.scalar.return_value = None

    app.dependency_overrides[get_current_user] = lambda: attendee
    app.dependency_overrides[get_db] = lambda: mock_db

    with TestClient(app) as client:
        # Attendees cannot access organiser insights
        res_insights = client.get("/api/v1/events/mine/insights")
        assert res_insights.status_code == 403

        # Invalid invite token returns 404 safely
        res_preview = client.get("/api/v1/groups/invite/nonexistent-token-123")
        assert res_preview.status_code == 404

        # Confirming group seat without Idempotency-Key returns 422
        res_confirm = client.post(f"/api/v1/groups/{uuid4()}/confirm")
        assert res_confirm.status_code == 422
