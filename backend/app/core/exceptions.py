from datetime import UTC, datetime

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class APIError(HTTPException):
    """Structured HTTP exception carrying a machine-readable error_code."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        error_code: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.error_code = error_code


async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    """Serialize APIError using the CloudPulse standard error envelope."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "error_code": exc.error_code,
            "timestamp": datetime.now(UTC).isoformat(),
        },
        headers=exc.headers,
    )
