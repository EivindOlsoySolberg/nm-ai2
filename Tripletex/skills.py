"""Skills the Tripletex agent can invoke.

Each skill is a plain function that accepts a :class:`~tripletex_client.TripletexClient`
as its first argument and returns the raw API response dict.
"""

from __future__ import annotations

from typing import Any, Optional

from tripletex_client import TripletexClient


def get_invoices(
    client: TripletexClient,
    *,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> dict[str, Any]:
    """Fetch invoices from Tripletex.

    Args:
        client: Authenticated Tripletex client.
        status: Optional invoice status filter (e.g. ``"UNPAID"``).
        date_from: Optional ISO date string ``"YYYY-MM-DD"`` for the start of
            the invoice date range.
        date_to: Optional ISO date string ``"YYYY-MM-DD"`` for the end of the
            invoice date range.

    Returns:
        Parsed API response containing a ``"values"`` list of invoice dicts.
    """
    params: dict[str, Any] = {}
    if status is not None:
        params["invoiceDateFrom"] = status  # kept for backward compat — see note
        # The Tripletex API uses status as a separate query param
        params = {k: v for k, v in params.items() if k != "invoiceDateFrom"}
        params["invoiceDate.from"] = date_from or ""
        params["status"] = status
    if date_from is not None:
        params["invoiceDateFrom"] = date_from
    if date_to is not None:
        params["invoiceDateTo"] = date_to
    # Remove empty strings
    params = {k: v for k, v in params.items() if v}
    return client.get("/invoice", params=params or None)


def get_customers(
    client: TripletexClient,
    *,
    query: Optional[str] = None,
) -> dict[str, Any]:
    """Fetch customers from Tripletex.

    Args:
        client: Authenticated Tripletex client.
        query: Optional free-text search string to filter customers by name.

    Returns:
        Parsed API response containing a ``"values"`` list of customer dicts.
    """
    params: dict[str, Any] = {}
    if query is not None:
        params["name"] = query
    return client.get("/customer", params=params or None)


def get_account_balance(
    client: TripletexClient,
    *,
    account_number: Optional[int] = None,
) -> dict[str, Any]:
    """Fetch ledger accounts (account overview) from Tripletex.

    Args:
        client: Authenticated Tripletex client.
        account_number: Optional specific account number to look up.

    Returns:
        Parsed API response containing a ``"values"`` list of account dicts.
    """
    params: dict[str, Any] = {}
    if account_number is not None:
        params["number"] = account_number
    return client.get("/ledger/account", params=params or None)


def create_invoice(
    client: TripletexClient,
    *,
    customer_id: int,
    lines: list[dict[str, Any]],
    invoice_date: Optional[str] = None,
    due_date: Optional[str] = None,
    comment: Optional[str] = None,
) -> dict[str, Any]:
    """Create a new invoice in Tripletex.

    Args:
        client: Authenticated Tripletex client.
        customer_id: The Tripletex customer ID to invoice.
        lines: List of order/invoice line dicts, each containing at minimum
            ``"description"`` and ``"unitCostCurrency"`` fields.
        invoice_date: Optional ISO date string ``"YYYY-MM-DD"`` for the invoice
            date.  Defaults to today when omitted.
        due_date: Optional ISO date string ``"YYYY-MM-DD"`` for the payment due
            date.
        comment: Optional free-text comment on the invoice.

    Returns:
        Parsed API response containing the created invoice under ``"value"``.
    """
    import datetime

    today = datetime.date.today().isoformat()
    payload: dict[str, Any] = {
        "customer": {"id": customer_id},
        "invoiceDate": invoice_date or today,
        "invoiceLines": lines,
    }
    if due_date is not None:
        payload["paymentTypeId"] = 0  # placeholder; callers may override
        payload["dueDate"] = due_date
    if comment is not None:
        payload["comment"] = comment
    return client.post("/invoice", json=payload)
