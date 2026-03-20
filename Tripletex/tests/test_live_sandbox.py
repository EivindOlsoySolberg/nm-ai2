import os
import time

import httpx
import pytest

from app.domain.models import SolveRequest, TripletexCredentials
from app.main import build_solve_service


BASE_URL = os.getenv("TRIPLETEX_BASE_URL")
SESSION_TOKEN = os.getenv("TRIPLETEX_SESSION_TOKEN")

if BASE_URL and BASE_URL.endswith("/v2"):
    BASE_URL = BASE_URL[:-3]


requires_sandbox = pytest.mark.skipif(
    not (BASE_URL and SESSION_TOKEN),
    reason="TRIPLETEX_BASE_URL and TRIPLETEX_SESSION_TOKEN must be set",
)


def _auth() -> tuple[str, str]:
    return ("0", str(SESSION_TOKEN))


@requires_sandbox
def test_live_create_simple_employee() -> None:
    """Best-effort live smoke test against a real Tripletex sandbox.

    This test intentionally avoids destructive cleanup. Instead it uses a unique
    email address on each run so it can safely verify one concrete end-to-end
    path without assuming delete support for employees/customers.
    """

    assert BASE_URL is not None
    assert SESSION_TOKEN is not None

    unique_suffix = int(time.time())
    email = f"kari.nordmann.{unique_suffix}@example.com"

    solve_service = build_solve_service()
    request = SolveRequest(
        prompt=f"Opprett en ansatt med navn Kari Nordmann og e-post {email}",
        files=[],
        tripletex_credentials=TripletexCredentials(
            base_url=f"{BASE_URL}/v2",
            session_token=SESSION_TOKEN,
        ),
    )

    try:
        solve_service.solve(request)

        response = httpx.get(
            f"{BASE_URL}/v2/employee",
            auth=_auth(),
            params={"email": email},
            timeout=20.0,
        )
        response.raise_for_status()
        matches = response.json().get("values", [])

        assert len(matches) == 1
        employee = matches[0]
        assert employee["firstName"] == "Kari"
        assert employee["lastName"] == "Nordmann"
        assert employee["email"] == email
    finally:
        solve_service.close()
