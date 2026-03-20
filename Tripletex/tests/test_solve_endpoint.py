import json

import httpx
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app, get_client_transport


def build_transport(call_log: list) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        entry = {"method": request.method, "path": request.url.path, "query": str(request.url.query)}
        if request.content:
            try:
                entry["json"] = json.loads(request.content.decode("utf-8"))
            except Exception:
                entry["json"] = request.content.decode("utf-8", errors="ignore")
        call_log.append(entry)

        if request.method == "GET" and request.url.path == "/v2/customer":
            return httpx.Response(200, json={"values": []})
        if request.method == "GET" and request.url.path == "/v2/product":
            return httpx.Response(200, json={"values": []})
        if request.method == "GET" and request.url.path == "/v2/employee":
            return httpx.Response(200, json={"values": [{"id": 8001, "firstName": "Kari", "lastName": "Nordmann"}]})

        if request.method == "POST" and request.url.path == "/v2/customer":
            return httpx.Response(200, json={"value": {"id": 2001}})
        if request.method == "POST" and request.url.path == "/v2/product":
            return httpx.Response(200, json={"value": {"id": 3001}})
        if request.method == "POST" and request.url.path == "/v2/project":
            return httpx.Response(200, json={"value": {"id": 4001}})
        if request.method == "POST" and request.url.path == "/v2/order":
            return httpx.Response(200, json={"value": {"id": 5001}})
        if request.method == "POST" and request.url.path == "/v2/invoice":
            return httpx.Response(200, json={"value": {"id": 6001}})
        if request.method == "POST" and request.url.path == "/v2/ledger/voucher":
            return httpx.Response(200, json={"value": {"id": 7001}})
        if request.method == "POST" and request.url.path == "/v2/employee":
            payload = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json={"value": {"id": 1001, **payload}})

        if request.method == "PUT":
            return httpx.Response(200, json={"value": {"id": 9001}})
        if request.method == "DELETE":
            return httpx.Response(200, json={})

        return httpx.Response(404, json={"error": {"message": "not found"}})

    return httpx.MockTransport(handler)


def _post_solve(client: TestClient, prompt: str) -> None:
    response = client.post(
        "/solve",
        json={
            "prompt": prompt,
            "files": [],
            "tripletex_credentials": {
                "base_url": "https://tx-proxy.ainm.no/v2",
                "session_token": "token",
            },
        },
    )
    assert response.status_code == 200
    assert response.json() == {"status": "completed"}


def _build_request(prompt: str) -> dict:
    return {
        "prompt": prompt,
        "files": [],
        "tripletex_credentials": {
            "base_url": "https://tx-proxy.ainm.no/v2",
            "session_token": "token",
        },
    }


def test_solve_employee_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, "Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org")

    assert [(entry["method"], entry["path"]) for entry in call_log] == [("POST", "/v2/employee")]
    app.dependency_overrides.clear()


def test_solve_employee_flow_includes_account_admin_user_type() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, "Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org. Han skal være kontoadministrator.")

    employee_post = next(entry for entry in call_log if entry["method"] == "POST" and entry["path"] == "/v2/employee")
    assert employee_post["json"]["userType"] == 1
    app.dependency_overrides.clear()


def test_solve_invoice_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, 'Create invoice for customer "Acme AS" with product "Consulting" 1500')

    assert [(entry["method"], entry["path"]) for entry in call_log] == [
        ("GET", "/v2/customer"),
        ("POST", "/v2/customer"),
        ("GET", "/v2/product"),
        ("POST", "/v2/product"),
        ("POST", "/v2/order"),
        ("POST", "/v2/invoice"),
    ]
    app.dependency_overrides.clear()


def test_solve_payment_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, "Registrer betaling på 1500 for faktura 42")

    assert [(entry["method"], entry["path"]) for entry in call_log] == [("POST", "/v2/ledger/voucher")]
    app.dependency_overrides.clear()


def test_solve_project_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, 'Lag prosjekt "Nytt HQ" for kunde "Acme AS"')

    assert [(entry["method"], entry["path"]) for entry in call_log] == [
        ("GET", "/v2/customer"),
        ("POST", "/v2/customer"),
        ("POST", "/v2/project"),
    ]
    app.dependency_overrides.clear()


def test_solve_unsupported_delete_employee_skips_execution() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    response = client.post(
        "/solve",
        json=_build_request("Slett ansatt Kari Nordmann"),
    )

    assert response.status_code == 200
    assert response.json() == {"status": "completed"}
    assert call_log == []
    app.dependency_overrides.clear()


def test_solve_order_flow() -> None:
    """Creating an order should ensure customer and product then POST order."""
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, 'Create order for customer "Big Corp" with product "Widget" 200')

    methods_and_paths = [(e["method"], e["path"]) for e in call_log]
    assert ("GET", "/v2/customer") in methods_and_paths
    assert ("GET", "/v2/product") in methods_and_paths
    assert ("POST", "/v2/order") in methods_and_paths
    app.dependency_overrides.clear()


def test_solve_order_flow_preserves_quantity() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, 'Create order for customer "Big Corp" with product "Widget" 200 quantity 3')

    order_post = next(entry for entry in call_log if entry["method"] == "POST" and entry["path"] == "/v2/order")
    assert order_post["json"]["orderLines"][0]["count"] == 3
    app.dependency_overrides.clear()


def test_solve_returns_http_error_when_tripletex_execution_fails() -> None:
    settings.openai_api_key = None

    def failing_transport() -> httpx.MockTransport:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(503, json={"error": {"message": "service unavailable"}})

        return httpx.MockTransport(handler)

    app.dependency_overrides[get_client_transport] = failing_transport
    client = TestClient(app)

    response = client.post(
        "/solve",
        json=_build_request("Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org"),
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Tripletex API error 503: service unavailable"}
    app.dependency_overrides.clear()


def test_solve_returns_http_500_for_unexpected_errors() -> None:
    settings.openai_api_key = None
    original = app.dependency_overrides.get(get_client_transport)
    client = TestClient(app)

    class BoomTransport(httpx.BaseTransport):
        def handle_request(self, request: httpx.Request) -> httpx.Response:
            raise RuntimeError("boom")

    app.dependency_overrides[get_client_transport] = lambda: BoomTransport()
    response = client.post(
        "/solve",
        json=_build_request("Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org"),
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Agent execution failed"}

    if original is None:
        app.dependency_overrides.clear()
    else:
        app.dependency_overrides[get_client_transport] = original


def test_solve_maps_transport_errors_to_502() -> None:
    settings.openai_api_key = None
    client = TestClient(app)

    response = client.post(
        "/solve",
        json=_build_request("Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org"),
    )

    assert response.status_code == 502
    assert "Tripletex transport error" in response.json()["detail"]


def test_solve_invoice_product_price_not_confused_by_date() -> None:
    """E2E: product price must not be clobbered by date components."""
    call_log: list = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(
        client,
        'Create invoice for customer "Acme AS" with product "Consulting" 1500 on 2026-04-01',
    )

    product_post = next(
        entry for entry in call_log
        if entry["method"] == "POST" and entry["path"] == "/v2/product"
    )
    assert product_post["json"]["priceExcludingVatCurrency"] == 1500.0
    app.dependency_overrides.clear()


def test_solve_order_product_price_not_confused_by_quantity() -> None:
    """E2E: product price must not be confused with quantity."""
    call_log: list = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(
        client,
        'Create order for customer "Big Corp" with product "Widget" 200 quantity 3',
    )

    product_post = next(
        entry for entry in call_log
        if entry["method"] == "POST" and entry["path"] == "/v2/product"
    )
    assert product_post["json"]["priceExcludingVatCurrency"] == 200.0

    order_post = next(
        entry for entry in call_log
        if entry["method"] == "POST" and entry["path"] == "/v2/order"
    )
    assert order_post["json"]["orderLines"][0]["count"] == 3
    app.dependency_overrides.clear()


def test_solve_customer_flow() -> None:
    """E2E: creating a standalone customer should POST to /v2/customer."""
    call_log: list = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, 'Create customer "Oakwood Ltd" with email info@oakwood.com')

    assert [(entry["method"], entry["path"]) for entry in call_log] == [
        ("POST", "/v2/customer"),
    ]
    customer_post = call_log[0]
    assert customer_post["json"]["name"] == "Oakwood Ltd"
    assert customer_post["json"]["email"] == "info@oakwood.com"
    assert customer_post["json"]["isCustomer"] is True
    app.dependency_overrides.clear()

