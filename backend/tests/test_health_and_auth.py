"""Phase 1 tests for health endpoint, CORS configuration, settings, and Firebase auth."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import Depends
from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth

from app.auth import AuthenticatedUser, get_current_user
from app.config import Settings
from app.main import create_app


def _make_protected_test_client(settings: Settings | None = None) -> TestClient:
    """Create a TestClient with an ephemeral protected route for auth testing."""
    app = create_app(settings=settings)

    @app.get("/_test/protected")
    def protected_route(user: AuthenticatedUser = Depends(get_current_user)) -> dict:
        return {"uid": user.uid, "email": user.email, "name": user.name}

    return TestClient(app)


def test_health_endpoint() -> None:
    client = TestClient(create_app(Settings()))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "raahnuma-api"}


def test_cors_allows_configured_origin_and_blocks_others() -> None:
    settings = Settings(cors_origins="https://raahnuma.example.com, *")
    assert settings.get_cors_origins() == ["https://raahnuma.example.com"]

    client = TestClient(create_app(settings))
    allowed = client.options(
        "/health",
        headers={
            "Origin": "https://raahnuma.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://raahnuma.example.com"

    disallowed = client.options(
        "/health",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in disallowed.headers


def test_auth_rejects_missing_or_malformed_header() -> None:
    client = _make_protected_test_client(Settings())

    assert client.get("/_test/protected").status_code == 401
    assert (
        client.get("/_test/protected", headers={"Authorization": "Basic abc"}).status_code == 401
    )
    assert (
        client.get("/_test/protected", headers={"Authorization": "Bearer   "}).status_code == 401
    )


def test_auth_rejects_invalid_and_expired_tokens() -> None:
    client = _make_protected_test_client(Settings())

    for exc in (
        firebase_auth.InvalidIdTokenError("bad token"),
        firebase_auth.ExpiredIdTokenError("expired", cause=None),
        firebase_auth.RevokedIdTokenError("revoked"),
    ):
        with (
            patch("app.auth.get_firebase_app", return_value=MagicMock()),
            patch("app.auth.firebase_auth.verify_id_token", side_effect=exc),
        ):
            resp = client.get(
                "/_test/protected",
                headers={"Authorization": "Bearer fake-token"},
            )
            assert resp.status_code == 401


def test_auth_rejects_token_without_uid() -> None:
    client = _make_protected_test_client(Settings())

    with (
        patch("app.auth.get_firebase_app", return_value=MagicMock()),
        patch("app.auth.firebase_auth.verify_id_token", return_value={"email": "a@b.com"}),
    ):
        resp = client.get(
            "/_test/protected",
            headers={"Authorization": "Bearer valid-no-uid"},
        )
        assert resp.status_code == 401


def test_auth_accepts_valid_firebase_token() -> None:
    client = _make_protected_test_client(Settings())

    with (
        patch("app.auth.get_firebase_app", return_value=MagicMock()),
        patch(
            "app.auth.firebase_auth.verify_id_token",
            return_value={
                "uid": "student-123",
                "email": "ayesha@uni.edu.pk",
                "name": "Ayesha",
            },
        ) as mock_verify,
    ):
        resp = client.get(
            "/_test/protected",
            headers={"Authorization": "Bearer valid-firebase-jwt"},
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "uid": "student-123",
            "email": "ayesha@uni.edu.pk",
            "name": "Ayesha",
        }
        mock_verify.assert_called_once()
        assert mock_verify.call_args.kwargs.get("check_revoked") is True


def test_settings_reads_model_names_from_env_without_hardcoded_defaults(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_MODEL", "test-gemini-model")
    monkeypatch.setenv("GEMINI_EMBEDDING_MODEL", "test-embed-model")
    settings = Settings(_env_file=None)
    assert settings.gemini_model == "test-gemini-model"
    assert settings.gemini_embedding_model == "test-embed-model"

    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_EMBEDDING_MODEL", raising=False)
    empty_settings = Settings(_env_file=None)
    assert empty_settings.gemini_model == ""
    assert empty_settings.gemini_embedding_model == ""


def test_env_example_lists_keys_without_values() -> None:
    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    content = env_example.read_text(encoding="utf-8")
    lines = [
        line.strip()
        for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    keys = []
    for line in lines:
        key, sep, value = line.partition("=")
        assert sep == "="
        assert value == "", f"{key} in .env.example must not have a value"
        keys.append(key)

    for required in ("GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_EMBEDDING_MODEL"):
        assert required in keys
