import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.alerts import router as alerts_router
from app.api.v1.auth import router as auth_router
from app.api.v1.health import router as health_router
from app.api.v1.machines import router as machines_router
from app.api.v1.metrics import router as metrics_router
from app.api.v1.observability import router as observability_router
from app.api.v1.thresholds import router as thresholds_router
from app.core.config import get_settings
from app.core.exceptions import APIError, api_error_handler
from app.core.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL


def create_app() -> FastAPI:
    """Construct and configure the CloudPulse FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
        redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Admin-API-Key"],
    )

    @application.middleware("http")
    async def prometheus_http_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            route_path = getattr(route, "path", "unmatched")
            duration = time.perf_counter() - start
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                path=route_path,
                status_code=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                path=route_path,
            ).observe(duration)

    application.add_exception_handler(APIError, api_error_handler)
    application.include_router(health_router)
    application.include_router(observability_router)
    application.include_router(auth_router)
    application.include_router(machines_router)
    application.include_router(metrics_router)
    application.include_router(alerts_router)
    application.include_router(thresholds_router)
    return application


app = create_app()
