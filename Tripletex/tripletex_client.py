"""Pure Tripletex API client with session token handling and retry logic."""

from __future__ import annotations

import time
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import TripletexConfig


class TripletexApiError(Exception):
    """Raised when the Tripletex API returns an error response."""

    def __init__(self, status_code: int, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.retryable = retryable


class TripletexClient:
    """Lightweight Tripletex REST client.

    Authentication flow:
      1. POST ``/token/session/:create`` with consumer token and employee token
         to obtain a session token.
      2. Use the session token with HTTP Basic auth (username ``"0"``,
         password = session token) for all subsequent requests.

    The session token is renewed automatically when it expires or when the
    server responds with ``401 Unauthorized``.
    """

    _TOKEN_PATH = "/token/session/:create"

    def __init__(
        self,
        consumer_token: str,
        employee_token: str,
        *,
        base_url: str = "https://api.tripletex.io/v2",
        expiration_date: str = "2099-12-31",
        timeout: float = 20.0,
        max_retries: int = 2,
        verify_tls: bool = True,
    ) -> None:
        self._consumer_token = consumer_token
        self._employee_token = employee_token
        self._base_url = base_url.rstrip("/")
        self._expiration_date = expiration_date
        self._timeout = timeout
        self._max_retries = max_retries
        self._verify_tls = verify_tls
        self._session_token: Optional[str] = None
        self._session = self._build_session()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retry_strategy = Retry(
            total=self._max_retries,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "PUT", "DELETE"],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    # ------------------------------------------------------------------
    # Session token management
    # ------------------------------------------------------------------

    def _create_session_token(self) -> str:
        """Authenticate and return a fresh session token."""
        url = self._base_url + self._TOKEN_PATH
        params = {
            "consumerToken": self._consumer_token,
            "employeeToken": self._employee_token,
            "expirationDate": self._expiration_date,
        }
        response = self._session.put(
            url,
            params=params,
            timeout=self._timeout,
            verify=self._verify_tls,
        )
        if not response.ok:
            raise TripletexApiError(
                response.status_code,
                "Authentication failed: {0}".format(self._extract_message(response)),
            )
        data: dict[str, Any] = response.json()
        token: str = data["value"]["token"]
        return token

    def _ensure_session_token(self) -> str:
        """Return the current session token, creating one if needed."""
        if not self._session_token:
            self._session_token = self._create_session_token()
        return self._session_token

    def invalidate_session(self) -> None:
        """Force re-authentication on the next request."""
        self._session_token = None

    # ------------------------------------------------------------------
    # Internal request helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_message(response: requests.Response) -> str:
        try:
            body: Any = response.json()
            if isinstance(body, dict):
                error = body.get("error")
                if isinstance(error, dict) and error.get("message"):
                    return str(error["message"])
                if body.get("message"):
                    return str(body["message"])
        except Exception:
            pass
        return response.text or str(response.status_code)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json: Optional[dict[str, Any]] = None,
        _retry_auth: bool = True,
    ) -> dict[str, Any]:
        token = self._ensure_session_token()
        url = self._base_url + path
        response = self._session.request(
            method,
            url,
            params=params,
            json=json,
            auth=("0", token),
            timeout=self._timeout,
            verify=self._verify_tls,
        )

        if response.status_code == 401 and _retry_auth:
            # Session token expired — renew once and retry.
            self.invalidate_session()
            return self._request(method, path, params=params, json=json, _retry_auth=False)

        if not response.ok:
            retryable = response.status_code in {408, 409, 429, 500, 502, 503, 504}
            raise TripletexApiError(
                response.status_code,
                "Tripletex API error {0}: {1}".format(
                    response.status_code, self._extract_message(response)
                ),
                retryable=retryable,
            )

        if not response.content:
            return {}
        return response.json()  # type: ignore[no-any-return]

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    def get(self, path: str, *, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Perform a GET request and return parsed JSON."""
        return self._request("GET", path, params=params)

    def post(self, path: str, *, json: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Perform a POST request and return parsed JSON."""
        return self._request("POST", path, json=json)

    def put(self, path: str, *, json: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Perform a PUT request and return parsed JSON."""
        return self._request("PUT", path, json=json)

    def delete(self, path: str) -> dict[str, Any]:
        """Perform a DELETE request and return parsed JSON."""
        return self._request("DELETE", path)

    def close(self) -> None:
        """Close the underlying HTTP session."""
        self._session.close()

    def __enter__(self) -> TripletexClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_config(cls, cfg: Optional[TripletexConfig] = None) -> TripletexClient:
        """Create a client from a :class:`TripletexConfig` instance."""
        if cfg is None:
            cfg = TripletexConfig()
        return cls(
            consumer_token=cfg.consumer_token,
            employee_token=cfg.employee_token,
            base_url=cfg.base_url,
            expiration_date=cfg.expiration_date,
            timeout=cfg.timeout_seconds,
            max_retries=cfg.max_retries,
            verify_tls=cfg.verify_tls,
        )
