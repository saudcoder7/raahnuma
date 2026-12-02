#!/usr/bin/env python3
"""Verify required backend and frontend environment variables without printing values."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_REQUIRED = (
    "ENV",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_EMBEDDING_MODEL",
    "FIREBASE_PROJECT_ID",
    "ALLOWED_ORIGINS",
)

BACKEND_CREDENTIAL_ANY_OF = (
    "FIREBASE_SERVICE_ACCOUNT_JSON",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "FIREBASE_CREDENTIALS_PATH",
    "FIREBASE_CREDENTIALS_JSON",
)

FRONTEND_REQUIRED = (
    "NEXT_PUBLIC_API_BASE_URL",
    "NEXT_PUBLIC_FIREBASE_API_KEY",
    "NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN",
    "NEXT_PUBLIC_FIREBASE_PROJECT_ID",
    "NEXT_PUBLIC_FIREBASE_APP_ID",
)


def _load_dotenv_file(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    if not path.is_file():
        return parsed
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            parsed[key] = val
    return parsed


def _is_set(name: str, file_env: dict[str, str]) -> bool:
    return bool(os.environ.get(name, "").strip() or file_env.get(name, "").strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check required Raahnuma environment variables.")
    parser.add_argument(
        "--target",
        choices=("all", "backend", "frontend"),
        default="all",
        help="Which component's variables to verify.",
    )
    parser.add_argument("--backend-env", type=Path, default=Path("backend/.env"))
    parser.add_argument("--frontend-env", type=Path, default=Path("frontend/.env.local"))
    args = parser.parse_args(argv)

    missing_count = 0

    if args.target in ("all", "backend"):
        backend_file_env = _load_dotenv_file(args.backend_env)
        print("Backend environment variables:")
        for var in BACKEND_REQUIRED:
            ok = _is_set(var, backend_file_env)
            print(f"  {var}: {'OK' if ok else 'MISSING'}")
            if not ok:
                missing_count += 1

        cred_ok = any(_is_set(var, backend_file_env) for var in BACKEND_CREDENTIAL_ANY_OF)
        print(
            "  FIREBASE_CREDENTIALS (service account JSON/path or ADC): "
            f"{'OK' if cred_ok else 'MISSING (ADC required on Cloud Run)'}"
        )

    if args.target in ("all", "frontend"):
        frontend_file_env = _load_dotenv_file(args.frontend_env)
        print("Frontend environment variables:")
        for var in FRONTEND_REQUIRED:
            ok = _is_set(var, frontend_file_env)
            print(f"  {var}: {'OK' if ok else 'MISSING'}")
            if not ok:
                missing_count += 1

    return 1 if missing_count > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
