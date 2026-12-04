class SeatSureError(Exception):
    """Base domain exception mapped cleanly to HTTP error responses."""

    def __init__(
        self,
        detail: str,
        status_code: int = 400,
        error_code: str = "BAD_REQUEST",
    ) -> None:
        self.detail = detail
        self.status_code = status_code
        self.error_code = error_code
        super().__init__(detail)


class UnauthorizedError(SeatSureError):
    def __init__(
        self,
        detail: str = "Authentication required",
        error_code: str = "UNAUTHORIZED",
    ) -> None:
        super().__init__(detail=detail, status_code=401, error_code=error_code)


class ForbiddenError(SeatSureError):
    def __init__(
        self,
        detail: str = "You do not have permission to perform this action",
        error_code: str = "FORBIDDEN",
    ) -> None:
        super().__init__(detail=detail, status_code=403, error_code=error_code)


class NotFoundError(SeatSureError):
    def __init__(
        self,
        detail: str = "Resource not found",
        error_code: str = "NOT_FOUND",
    ) -> None:
        super().__init__(detail=detail, status_code=404, error_code=error_code)


class ConflictError(SeatSureError):
    def __init__(
        self,
        detail: str = "Operation conflicts with current resource state",
        error_code: str = "CONFLICT",
    ) -> None:
        super().__init__(detail=detail, status_code=409, error_code=error_code)


class GoneError(SeatSureError):
    def __init__(
        self,
        detail: str = "Resource has expired and is no longer available",
        error_code: str = "GONE",
    ) -> None:
        super().__init__(detail=detail, status_code=410, error_code=error_code)
