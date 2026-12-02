#!/usr/bin/env python3
"""Post-deployment smoke test for the Raahnuma backend API."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def _request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], str]:
    req = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, {k.lower(): v for k, v in exc.headers.items()}, body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-test a deployed Raahnuma backend.")
    parser.add_argument("base_url", help="Base URL of the deployed backend, e.g. https://raahnuma-api.onrender.com")
    parser.add_argument(
        "--allowed-origin",
        default="http://localhost:3000",
        help="Origin expected to be permitted by CORS.",
    )
    parser.add_argument(
        "--disallowed-origin",
        default="https://untrusted.example.invalid",
        help="Origin expected to be blocked by CORS.",
    )
    args = parser.parse_args(argv)
    base = args.base_url.rstrip("/")

    # 1. Health endpoint
    status, _, body = _request(f"{base}/health")
    if status != 200:
        print(f"FAIL /health returned {status}: {body}", file=sys.stderr)
        return 1
    print(f"PASS GET /health -> {status} {body}")

    # 2. Protected route without token must return 401
    status, _, _ = _request(f"{base}/courses")
    if status != 401:
        print(f"FAIL GET /courses without token returned {status} (expected 401)", file=sys.stderr)
        return 1
    print("PASS GET /courses (unauthenticated) -> 401")

    # 3. CORS preflight for allowed origin
    status, headers, _ = _request(
        f"{base}/health",
        method="OPTIONS",
        headers={
            "Origin": args.allowed_origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    allow_origin = headers.get("access-control-allow-origin", "")
    if allow_origin != args.allowed_origin:
        print(
            f"FAIL CORS allowed origin mismatch: got '{allow_origin}', expected '{args.allowed_origin}'",
            file=sys.stderr,
        )
        return 1
    print(f"PASS CORS allowed origin '{args.allowed_origin}' -> {allow_origin}")

    # 4. CORS preflight for disallowed origin
    _, bad_headers, _ = _request(
        f"{base}/health",
        method="OPTIONS",
        headers={
            "Origin": args.disallowed_origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    if bad_headers.get("access-control-allow-origin"):
        print(
            f"FAIL CORS unexpectedly allowed '{args.disallowed_origin}'",
            file=sys.stderr,
        )
        return 1
    print(f"PASS CORS disallowed origin '{args.disallowed_origin}' -> blocked")

    # 5. Optional authenticated course list if TOKEN env var is present
    token = os.environ.get("TOKEN", "").strip()
    if token:
        status, _, body = _request(
            f"{base}/courses",
            headers={"Authorization": f"Bearer {token}"},
        )
        if status != 200:
            print(f"FAIL authenticated GET /courses returned {status}", file=sys.stderr)
            return 1
        courses = json.loads(body)
        print(f"PASS authenticated GET /courses -> 200 ({len(courses)} course(s))")
    else:
        print("SKIP authenticated GET /courses (TOKEN env var not set)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
