import os
import httpx
import pytest

from app.domain.models import SolveRequest, TripletexCredentials
from app.main import build_solve_service

# These tests run against a live Tripletex sandbox and will be skipped if credentials are not provided.
# Set these environment variables to run them:
#  - TRIPLETEX_BASE_URL: The base URL for your sandbox API (e.g., "https://api.tripletex.io")
#  - TRIPLETEX_SESSION_TOKEN: The session token for your sandbox.
# Note: The provided URL in the competition is the full v2 URL, but client expects the base.
# We will derive the base URL from the full URL if needed.

BASE_URL = os.getenv("TRIPLETEX_BASE_URL")
SESSION_TOKEN = os.getenv("TRIPLETEX_SESSION_TOKEN")

# Adjust the base URL if the full /v2 path is provided
if BASE_URL and BASE_URL.endswith("/v2"):
    BASE_URL = BASE_URL[:-3]

requires_sandbox = pytest.mark.skipif(
    not (BASE_URL and SESSION_TOKEN),
    reason="TRIPLETEX_BASE_URL and TRIPLETEX_SESSION_TOKEN must be set",
)

def _get_auth():
    return ("0", SESSION_TOKEN)

@pytest.fixture(scope="module")
def cleanup_sandbox():
    """
    Fixture to clean up resources in the sandbox before tests run.
    This runs once per module.
    """
    if not requires_sandbox.is_enabled:
        yield
        return

    # --- Clean up Employees ---
    try:
        emp_resp = httpx.get(f"{BASE_URL}/v2/employee", auth=_get_auth(), params={"count": 1000})
        emp_resp.raise_for_status()
        for employee in emp_resp.json().get("values", []):
            del_resp = httpx.delete(f"{BASE_URL}/v2/employee/{employee['id']}", auth=_get_auth())
            # Ignore errors if it's already gone
    except httpx.HTTPError as e:
        print(f"Warning: Could not clean up employees: {e}")


    # --- Clean up Customers ---
    try:
        cust_resp = httpx.get(f"{BASE_URL}/v2/customer", auth=_get_auth(), params={"count": 1000})
        cust_resp.raise_for_status()
        for customer in cust_resp.json().get("values", []):
            # Cannot delete customers with invoices, so this is best-effort
            # A more robust cleanup would delete invoices first.
            httpx.delete(f"{BASE_URL}/v2/customer/{customer['id']}", auth=_get_auth())
    except httpx.HTTPError as e:
        print(f"Warning: Could not clean up customers: {e}")

    yield


@requires_sandbox
def test_live_create_simple_employee(cleanup_sandbox):
    """
    Tests a full E2E run for a simple Tier 1 task: Create Employee.
    1. Builds the full SolveService.
    2. Sends a prompt to the service.
    3. Verifies the employee exists in the sandbox afterward via a direct API call.
    """
    # 1. Setup
    solve_service = build_solve_service()
    prompt = "Opprett en ansatt med navn Kari Nordmann og e-post kari.nordmann@example.com"
    
    request = SolveRequest(
        prompt=prompt,
        files=[],
        tripletex_credentials=TripletexCredentials(
            base_url=f"{BASE_URL}/v2",
            session_token=SESSION_TOKEN,
        )
    )

    # 2. Execute
    solve_service.solve(request)

    # 3. Verify
    try:
        response = httpx.get(
            f"{BASE_URL}/v2/employee",
            auth=_get_auth(),
            params={"email": "kari.nordmann@example.com"}
        )
        response.raise_for_status()
        matches = response.json().get("values", [])

        assert len(matches) == 1
        employee = matches[0]
        assert employee["firstName"] == "Kari"
        assert employee["lastName"] == "Nordmann"

    finally:
        # 4. Teardown
        solve_service.close()
