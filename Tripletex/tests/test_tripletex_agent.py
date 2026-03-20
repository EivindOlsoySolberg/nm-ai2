"""Tests for the standalone Tripletex agent, client, and skills.

All HTTP calls are intercepted with ``unittest.mock`` so no real network
traffic is produced.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from agent import TripletexAgent
from config import TripletexConfig
from skills import (
    create_invoice,
    get_account_balance,
    get_customers,
    get_invoices,
)
from tripletex_client import TripletexApiError, TripletexClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client(session_token: str = "test-session-token") -> TripletexClient:
    """Return a client whose session token is pre-seeded (no auth call needed)."""
    client = TripletexClient(
        consumer_token="consumer-xxx",
        employee_token="employee-yyy",
        base_url="https://api.tripletex.io/v2",
    )
    client._session_token = session_token
    return client


def _mock_response(status_code: int = 200, body: Any = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.content = json.dumps(body).encode() if body is not None else b""
    resp.text = json.dumps(body) if body is not None else ""
    resp.json.return_value = body
    return resp


# ---------------------------------------------------------------------------
# TripletexConfig
# ---------------------------------------------------------------------------


def test_config_defaults() -> None:
    cfg = TripletexConfig(
        TRIPLETEX_CONSUMER_TOKEN="c",
        TRIPLETEX_EMPLOYEE_TOKEN="e",
    )
    assert cfg.consumer_token == "c"
    assert cfg.employee_token == "e"
    assert cfg.base_url == "https://api.tripletex.io/v2"
    assert cfg.max_retries >= 0
    assert cfg.timeout_seconds > 0


# ---------------------------------------------------------------------------
# TripletexClient – authentication
# ---------------------------------------------------------------------------


def test_client_authenticates_on_first_request() -> None:
    """The client should call the token endpoint before the first real request."""
    client = TripletexClient(
        consumer_token="c",
        employee_token="e",
        base_url="https://api.tripletex.io/v2",
        max_retries=0,
    )

    auth_response = _mock_response(200, {"value": {"token": "my-session-token"}})
    real_response = _mock_response(200, {"values": []})

    with patch.object(client._session, "put", return_value=auth_response) as mock_put, \
         patch.object(client._session, "request", return_value=real_response) as mock_req:
        result = client.get("/customer")

    mock_put.assert_called_once()
    assert "consumerToken" in mock_put.call_args[1]["params"]
    mock_req.assert_called_once()
    assert result == {"values": []}
    client.close()


def test_client_reuses_session_token() -> None:
    """The token endpoint should be called only once for multiple requests."""
    client = TripletexClient(
        consumer_token="c",
        employee_token="e",
        base_url="https://api.tripletex.io/v2",
        max_retries=0,
    )

    auth_response = _mock_response(200, {"value": {"token": "tok"}})
    data_response = _mock_response(200, {"values": []})

    with patch.object(client._session, "put", return_value=auth_response) as mock_put, \
         patch.object(client._session, "request", return_value=data_response):
        client.get("/customer")
        client.get("/invoice")

    mock_put.assert_called_once()
    client.close()


def test_client_renews_session_on_401() -> None:
    """A 401 response should trigger re-authentication and a retry."""
    client = _make_client("expired-token")

    auth_response = _mock_response(200, {"value": {"token": "new-token"}})
    unauthorized = _mock_response(401, {"error": {"message": "Unauthorized"}})
    ok_response = _mock_response(200, {"values": [{"id": 1}]})

    with patch.object(client._session, "put", return_value=auth_response), \
         patch.object(client._session, "request", side_effect=[unauthorized, ok_response]):
        result = client.get("/customer")

    assert result == {"values": [{"id": 1}]}
    assert client._session_token == "new-token"
    client.close()


def test_client_raises_on_api_error() -> None:
    client = _make_client()
    err_response = _mock_response(404, {"error": {"message": "not found"}})

    with patch.object(client._session, "request", return_value=err_response):
        with pytest.raises(TripletexApiError) as exc_info:
            client.get("/invoice/99999")

    assert exc_info.value.status_code == 404
    assert "not found" in exc_info.value.message
    client.close()


def test_client_raises_on_auth_failure() -> None:
    client = TripletexClient(
        consumer_token="bad",
        employee_token="bad",
        base_url="https://api.tripletex.io/v2",
        max_retries=0,
    )
    auth_fail = _mock_response(401, {"error": {"message": "invalid tokens"}})

    with patch.object(client._session, "put", return_value=auth_fail):
        with pytest.raises(TripletexApiError) as exc_info:
            client.get("/customer")

    assert exc_info.value.status_code == 401
    client.close()


def test_client_from_config() -> None:
    cfg = TripletexConfig(
        TRIPLETEX_CONSUMER_TOKEN="c",
        TRIPLETEX_EMPLOYEE_TOKEN="e",
        TRIPLETEX_BASE_URL="https://sandbox.tripletex.io/v2",
    )
    client = TripletexClient.from_config(cfg)
    assert client._consumer_token == "c"
    assert client._employee_token == "e"
    assert client._base_url == "https://sandbox.tripletex.io/v2"
    client.close()


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------


def test_get_invoices_no_filter() -> None:
    client = _make_client()
    body = {"values": [{"id": 1, "invoiceDate": "2024-01-15"}]}
    with patch.object(client, "get", return_value=body) as mock_get:
        result = get_invoices(client)
    mock_get.assert_called_once_with("/invoice", params=None)
    assert result == body


def test_get_invoices_with_date_range() -> None:
    client = _make_client()
    body = {"values": []}
    with patch.object(client, "get", return_value=body) as mock_get:
        result = get_invoices(client, date_from="2024-01-01", date_to="2024-03-31")
    call_params = mock_get.call_args[1]["params"]
    assert call_params is not None
    assert call_params.get("invoiceDateFrom") == "2024-01-01"
    assert call_params.get("invoiceDateTo") == "2024-03-31"
    assert result == body


def test_get_invoices_with_status() -> None:
    client = _make_client()
    with patch.object(client, "get", return_value={"values": []}) as mock_get:
        get_invoices(client, status="UNPAID")
    call_params = mock_get.call_args[1]["params"]
    assert call_params is not None
    assert call_params.get("status") == "UNPAID"


def test_get_customers_no_query() -> None:
    client = _make_client()
    body = {"values": [{"id": 10, "name": "Acme AS"}]}
    with patch.object(client, "get", return_value=body) as mock_get:
        result = get_customers(client)
    mock_get.assert_called_once_with("/customer", params=None)
    assert result == body


def test_get_customers_with_query() -> None:
    client = _make_client()
    with patch.object(client, "get", return_value={"values": []}) as mock_get:
        get_customers(client, query="Acme")
    call_params = mock_get.call_args[1]["params"]
    assert call_params is not None
    assert call_params["name"] == "Acme"


def test_get_account_balance_no_filter() -> None:
    client = _make_client()
    body = {"values": [{"id": 5, "number": 1920, "name": "Bank"}]}
    with patch.object(client, "get", return_value=body) as mock_get:
        result = get_account_balance(client)
    mock_get.assert_called_once_with("/ledger/account", params=None)
    assert result == body


def test_get_account_balance_with_number() -> None:
    client = _make_client()
    with patch.object(client, "get", return_value={"values": []}) as mock_get:
        get_account_balance(client, account_number=1920)
    call_params = mock_get.call_args[1]["params"]
    assert call_params is not None
    assert call_params["number"] == 1920


def test_create_invoice() -> None:
    client = _make_client()
    body = {"value": {"id": 101}}
    lines = [{"description": "Consulting", "unitCostCurrency": 1500.0, "count": 1}]
    with patch.object(client, "post", return_value=body) as mock_post:
        result = create_invoice(client, customer_id=42, lines=lines)
    mock_post.assert_called_once()
    call_json = mock_post.call_args[1]["json"]
    assert call_json["customer"]["id"] == 42
    assert call_json["invoiceLines"] == lines
    assert result == body


def test_create_invoice_with_optional_fields() -> None:
    client = _make_client()
    with patch.object(client, "post", return_value={"value": {"id": 102}}) as mock_post:
        create_invoice(
            client,
            customer_id=7,
            lines=[],
            invoice_date="2024-06-01",
            due_date="2024-07-01",
            comment="Test",
        )
    call_json = mock_post.call_args[1]["json"]
    assert call_json["invoiceDate"] == "2024-06-01"
    assert call_json["dueDate"] == "2024-07-01"
    assert call_json["comment"] == "Test"


# ---------------------------------------------------------------------------
# TripletexAgent (integration)
# ---------------------------------------------------------------------------


def test_agent_fetch_invoices() -> None:
    client = _make_client()
    agent = TripletexAgent(client)
    expected = {"values": [{"id": 5}]}
    with patch.object(client, "get", return_value=expected):
        result = agent.fetch_invoices(status="UNPAID")
    assert result == expected


def test_agent_fetch_customers() -> None:
    client = _make_client()
    agent = TripletexAgent(client)
    expected = {"values": [{"id": 10, "name": "Acme AS"}]}
    with patch.object(client, "get", return_value=expected):
        result = agent.fetch_customers(query="Acme")
    assert result == expected


def test_agent_fetch_account_balance() -> None:
    client = _make_client()
    agent = TripletexAgent(client)
    expected = {"values": [{"number": 1920, "name": "Bank"}]}
    with patch.object(client, "get", return_value=expected):
        result = agent.fetch_account_balance(account_number=1920)
    assert result == expected


def test_agent_issue_invoice() -> None:
    client = _make_client()
    agent = TripletexAgent(client)
    expected = {"value": {"id": 201}}
    lines = [{"description": "Work", "unitCostCurrency": 500.0, "count": 2}]
    with patch.object(client, "post", return_value=expected):
        result = agent.issue_invoice(customer_id=15, lines=lines)
    assert result == expected


def test_agent_context_manager() -> None:
    """The agent should close the client when used as a context manager."""
    client = _make_client()
    with patch.object(client, "close") as mock_close:
        with TripletexAgent(client):
            pass
    mock_close.assert_called_once()


def test_agent_from_config() -> None:
    cfg = TripletexConfig(
        TRIPLETEX_CONSUMER_TOKEN="c",
        TRIPLETEX_EMPLOYEE_TOKEN="e",
    )
    agent = TripletexAgent.from_config(cfg)
    assert agent._client._consumer_token == "c"
    agent.close()
