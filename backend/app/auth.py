"""Firebase ID token verification and user scoping dependencies."""

import json
import logging
import os
from typing import Any

import firebase_admin
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials
from pydantic import BaseModel

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser(BaseModel):
    """Represents the authenticated Firebase user extracted from a verified ID token."""

    uid: str
    email: str | None = None
    name: str | None = None


def get_firebase_app(settings: Settings) -> firebase_admin.App:
    """Return an initialized Firebase Admin app, initializing it on first use."""
    if firebase_admin._apps:
        return firebase_admin.get_app()

    options: dict[str, Any] = {}
    if settings.firebase_project_id:
        options["projectId"] = settings.firebase_project_id

    service_account_json = (
        settings.firebase_credentials_json
        or os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "")
    ).strip()
    credentials_file = (
        settings.firebase_credentials_path
        or os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    ).strip()

    if service_account_json:
        cred_info = json.loads(service_account_json)
        cred = credentials.Certificate(cred_info)
    elif credentials_file:
        cred = credentials.Certificate(credentials_file)
    else:
        cred = credentials.ApplicationDefault()

    return firebase_admin.initialize_app(cred, options=options or None)


def verify_firebase_token(
    request: Request = None,  # type: ignore[assignment]
    bearer: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Verify a Firebase ID token from the Authorization Bearer header."""
    if (
        settings.dev_auth_bypass
        and settings.env.strip().lower() == "development"
    ):
        user = AuthenticatedUser(
            uid=settings.dev_auth_uid,
            email="dev@raahnuma.local",
            name="Development Student",
        )
        if request is not None:
            request.state.uid = user.uid
        return user

    if bearer is None or bearer.scheme.lower() != "bearer" or not bearer.credentials.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        app = get_firebase_app(settings)
    except Exception:
        logger.exception("Firebase Admin initialization failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable",
        )

    try:
        decoded: dict[str, Any] = firebase_auth.verify_id_token(
            bearer.credentials,
            app=app,
            check_revoked=True,
        )
    except (
        firebase_auth.InvalidIdTokenError,
        firebase_auth.ExpiredIdTokenError,
        firebase_auth.RevokedIdTokenError,
        firebase_auth.UserDisabledError,
        firebase_auth.CertificateFetchError,
        ValueError,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception:
        logger.warning("Unexpected token verification failure")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
            headers={"WWW-Authenticate": "Bearer"},
        )

    uid = decoded.get("uid") or decoded.get("sub")
    if not uid or not isinstance(uid, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identifier",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = AuthenticatedUser(
        uid=uid,
        email=decoded.get("email"),
        name=decoded.get("name"),
    )
    if request is not None:
        request.state.uid = user.uid
    return user


get_current_user = verify_firebase_token
