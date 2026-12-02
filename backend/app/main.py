"""FastAPI application entry point for Raahnuma."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.agents.llm import AgentError
from app.config import Settings, get_settings
from app.rate_limit import RateLimiter
from app.routes import router
from app.storage import AppRepository

logger = logging.getLogger("raahnuma.access")


def _hash_uid(uid: str | None) -> str:
    if not uid:
        return "anon"
    return hashlib.sha256(uid.encode("utf-8")).hexdigest()[:12]


class SecurityAndPrivacyMiddleware(BaseHTTPMiddleware):
    """Attach request IDs, security headers, and privacy-safe access logs."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        start = time.monotonic()

        response = await call_next(request)

        duration_ms = int((time.monotonic() - start) * 1000)
        uid_hash = _hash_uid(getattr(request.state, "uid", None))
        # Privacy: log metadata only — never log query params, document text, chat text, or tokens.
        logger.info(
            "request_id=%s uid_hash=%s method=%s path=%s status=%d duration_ms=%d",
            request_id,
            uid_hash,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request: Request,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or uuid.uuid4().hex[:12]
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
            }
        },
        headers=headers,
    )


def create_app(
    settings: Settings | None = None,
    *,
    repository: AppRepository | None = None,
    genai_client: Any | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_settings = settings or get_settings()
    resolved_settings.validate_security_posture()

    application = FastAPI(
        title="Raahnuma API",
        version="0.1.0",
        description="AI study agent backend for Pakistani university students.",
    )

    application.state.settings = resolved_settings
    application.state.rate_limiter = RateLimiter(window_seconds=60)
    if repository is not None:
        application.state.repository = repository
    if genai_client is not None:
        application.state.genai_client = genai_client

    # Allow dependency overrides of get_settings when custom settings are passed to create_app
    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: resolved_settings

    application.add_middleware(SecurityAndPrivacyMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.get_cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @application.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return _error_response(
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            message=str(exc.detail),
            request=request,
            headers=dict(exc.headers) if exc.headers else None,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            status_code=422,
            code="validation_error",
            message="Invalid request payload or parameters.",
            request=request,
        )

    @application.exception_handler(AgentError)
    async def agent_exception_handler(request: Request, exc: AgentError) -> JSONResponse:
        return _error_response(
            status_code=503,
            code="agent_unavailable",
            message="AI study assistant is temporarily unavailable.",
            request=request,
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.warning("Unhandled exception type=%s", type(exc).__name__)
        return _error_response(
            status_code=500,
            code="internal_error",
            message="An unexpected error occurred.",
            request=request,
        )

    @application.get("/health", tags=["system"])
    def health_check() -> dict[str, str]:
        """Return service health status for liveness and readiness probes."""
        return {"status": "ok", "service": "raahnuma-api"}

    application.include_router(router)
    return application


app = create_app()
