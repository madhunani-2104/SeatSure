from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models.user import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate request via Bearer JWT and return the corresponding User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing Bearer authentication token")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired authentication token") from exc

    user = db.get(User, user_id)
    if user is None:
        raise UnauthorizedError("User account no longer exists")
    return user


def require_organiser(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user holds the organiser role."""
    if current_user.role != UserRole.ORGANISER:
        raise ForbiddenError(
            "Organiser role is required for this operation",
            error_code="ORGANISER_REQUIRED",
        )
    return current_user
