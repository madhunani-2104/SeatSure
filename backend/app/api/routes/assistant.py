from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.assistant import AssistantQueryRequest, AssistantQueryResponse
from app.services.assistant import answer_assistant_query
from app.core.config import get_settings
from app.core.rate_limiting import assistant_limiter

router = APIRouter(prefix="/assistant", tags=["SeatSure Assistant"])


@router.post("/query", response_model=AssistantQueryResponse)
@assistant_limiter.limit(lambda: get_settings().rate_limit_assistant)
def query_assistant(
    request: Request,
    response: Response,
    payload: AssistantQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssistantQueryResponse:
    """Read-only rule-based assistant returning real events, holds, and bookings."""
    return answer_assistant_query(
        db,
        current_user=current_user,
        message=payload.message,
        current_event_id=payload.current_event_id,
        conversation_history=payload.conversation_history,
    )
