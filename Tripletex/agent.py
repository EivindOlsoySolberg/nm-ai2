"""Main Tripletex AI agent.

The agent wraps a :class:`~tripletex_client.TripletexClient` and exposes
high-level methods that map to the skills defined in :mod:`skills`.
"""

from __future__ import annotations

from typing import Any, Optional

from config import TripletexConfig
from skills import (
    create_invoice,
    get_account_balance,
    get_customers,
    get_invoices,
)
from tripletex_client import TripletexClient


class TripletexAgent:
    """Agent that integrates with the Tripletex API.

    Example usage::

        agent = TripletexAgent.from_env()
        invoices = agent.fetch_invoices(status="UNPAID")
        customers = agent.fetch_customers(query="Acme")
        balance = agent.fetch_account_balance(account_number=1920)
        result = agent.issue_invoice(customer_id=42, lines=[...])
    """

    def __init__(self, client: TripletexClient) -> None:
        self._client = client

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_config(cls, cfg: Optional[TripletexConfig] = None) -> TripletexAgent:
        """Create an agent from a :class:`TripletexConfig` (reads env vars)."""
        return cls(TripletexClient.from_config(cfg))

    @classmethod
    def from_env(cls) -> TripletexAgent:
        """Create an agent using configuration from environment variables."""
        return cls.from_config(TripletexConfig())

    # ------------------------------------------------------------------
    # Skills
    # ------------------------------------------------------------------

    def fetch_invoices(
        self,
        *,
        status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> dict[str, Any]:
        """Fetch invoices, optionally filtered by status and/or date range."""
        return get_invoices(
            self._client,
            status=status,
            date_from=date_from,
            date_to=date_to,
        )

    def fetch_customers(self, *, query: Optional[str] = None) -> dict[str, Any]:
        """Fetch customers, optionally filtered by name query."""
        return get_customers(self._client, query=query)

    def fetch_account_balance(
        self,
        *,
        account_number: Optional[int] = None,
    ) -> dict[str, Any]:
        """Fetch ledger accounts / account balance overview."""
        return get_account_balance(self._client, account_number=account_number)

    def issue_invoice(
        self,
        *,
        customer_id: int,
        lines: list[dict[str, Any]],
        invoice_date: Optional[str] = None,
        due_date: Optional[str] = None,
        comment: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create a new invoice for a customer."""
        return create_invoice(
            self._client,
            customer_id=customer_id,
            lines=lines,
            invoice_date=invoice_date,
            due_date=due_date,
            comment=comment,
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Release underlying HTTP resources."""
        self._client.close()

    def __enter__(self) -> TripletexAgent:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
