import json

import httpx
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app, get_client_transport


def build_transport(call_log: list) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        call_log.append({"method": request.method, "path": request.url.path, "query": str(request.url.query)})

        if request.method == "GET" and request.url.path == "/v2/customer":
            return httpx.Response(200, json={"values": []})
        if request.method == "GET" and request.url.path == "/v2/product":
            return httpx.Response(200, json={"values": []})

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

        if request.method == "DELETE" and request.url.path.startswith("/v2/ledger/voucher/"):
            return httpx.Response(204, content=b"")
        if request.method == "DELETE" and request.url.path.startswith("/v2/travelExpense/"):
            return httpx.Response(204, content=b"")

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


def test_solve_employee_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, "Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org")

    assert [(entry["method"], entry["path"]) for entry in call_log] == [("POST", "/v2/employee")]
    app.dependency_overrides.clear()


def test_solve_invoice_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, 'Create invoice for customer "Acme AS" with product "Consulting" 1500')

    assert [(entry["method"], entry["path"]) for entry in call_log] == [
        ("POST", "/v2/customer"),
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
        ("POST", "/v2/customer"),
        ("POST", "/v2/project"),
    ]
    app.dependency_overrides.clear()


def test_solve_corrections_invoice_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, "Korriger faktura 42 med beløp 500")

    assert [(entry["method"], entry["path"]) for entry in call_log] == [("POST", "/v2/ledger/voucher")]
    app.dependency_overrides.clear()


def test_solve_corrections_voucher_flow() -> None:
    call_log = []
    settings.openai_api_key = None
    app.dependency_overrides[get_client_transport] = lambda: build_transport(call_log)
    client = TestClient(app)

    _post_solve(client, "Slett feil bilag 99")

    assert [(entry["method"], entry["path"]) for entry in call_log] == [("DELETE", "/v2/ledger/voucher/99")]
    app.dependency_overrides.clear()
