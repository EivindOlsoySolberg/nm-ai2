from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any
from urllib import error, request

from ..types import ObservationRequest, RoundDetail, SimulationObservation


class ApiError(RuntimeError):
    pass


@dataclass(slots=True)
class AstarIslandApiClient:
    """Thin REST client for the documented Astar Island endpoints."""

    access_token: str | None = None
    base_url: str = "https://api.ainm.no/astar-island"
    endpoint_intervals: dict[str, float] = field(
        default_factory=lambda: {"simulate": 0.25, "submit": 0.5, "default": 0.1}
    )
    _last_call_by_endpoint: dict[str, float] = field(default_factory=dict)
    queries_used: int = 0
    queries_max: int = 50

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")

    def list_rounds(self) -> list[dict[str, Any]]:
        return self._request_json("GET", "/rounds")

    def get_active_round(self) -> dict[str, Any]:
        rounds = self.list_rounds()
        for payload in rounds:
            if payload.get("status") == "active":
                return payload
        raise ApiError("No active Astar Island round was found.")

    def get_round(self, round_id: str) -> RoundDetail:
        payload = self._request_json("GET", f"/rounds/{round_id}")
        return RoundDetail(
            round_id=str(payload["id"]),
            round_number=int(payload["round_number"]),
            status=str(payload["status"]),
            map_width=int(payload["map_width"]),
            map_height=int(payload["map_height"]),
            seeds_count=int(payload["seeds_count"]),
            initial_states=list(payload["initial_states"]),
        )

    def get_budget(self) -> dict[str, Any]:
        payload = self._request_json("GET", "/budget", auth_required=True)
        self.queries_used = int(payload.get("queries_used", self.queries_used))
        self.queries_max = int(payload.get("queries_max", self.queries_max))
        return payload

    def simulate(self, observation_request: ObservationRequest) -> SimulationObservation:
        payload = self._request_json(
            "POST",
            "/simulate",
            payload=observation_request.to_payload(),
            auth_required=True,
            endpoint_name="simulate",
        )
        observation = SimulationObservation.from_api(payload)
        self.queries_used = observation.queries_used
        self.queries_max = observation.queries_max
        return observation

    def submit_prediction(
        self, round_id: str, seed_index: int, prediction: list[list[list[float]]]
    ) -> dict[str, Any]:
        return self._request_json(
            "POST",
            "/submit",
            payload={
                "round_id": round_id,
                "seed_index": seed_index,
                "prediction": prediction,
            },
            auth_required=True,
            endpoint_name="submit",
        )

    def my_rounds(self) -> list[dict[str, Any]]:
        return self._request_json("GET", "/my-rounds", auth_required=True)

    def my_predictions(self, round_id: str) -> list[dict[str, Any]]:
        return self._request_json(
            "GET", f"/my-predictions/{round_id}", auth_required=True
        )

    def analysis(self, round_id: str, seed_index: int) -> dict[str, Any]:
        return self._request_json(
            "GET",
            f"/analysis/{round_id}/{seed_index}",
            auth_required=True,
        )

    def leaderboard(self) -> list[dict[str, Any]]:
        return self._request_json("GET", "/leaderboard")

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        auth_required: bool = False,
        endpoint_name: str = "default",
    ) -> Any:
        self._throttle(endpoint_name)

        headers = {"Accept": "application/json"}
        data: bytes | None = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        if auth_required:
            if not self.access_token:
                raise ApiError(
                    "Missing access token. Set ASTAR_ACCESS_TOKEN before running live mode."
                )
            headers["Authorization"] = f"Bearer {self.access_token}"
            headers["Cookie"] = f"access_token={self.access_token}"

        req = request.Request(
            url=f"{self.base_url}{path}",
            method=method,
            data=data,
            headers=headers,
        )

        try:
            with request.urlopen(req, timeout=30) as response:
                raw_body = response.read().decode("utf-8")
        except error.HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise ApiError(f"{method} {path} failed with HTTP {exc.code}: {error_body}") from exc
        except error.URLError as exc:
            raise ApiError(f"{method} {path} failed: {exc.reason}") from exc

        try:
            return json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise ApiError(f"{method} {path} returned invalid JSON.") from exc

    def _throttle(self, endpoint_name: str) -> None:
        interval = self.endpoint_intervals.get(
            endpoint_name, self.endpoint_intervals["default"]
        )
        last_call = self._last_call_by_endpoint.get(endpoint_name, 0.0)
        now = time.monotonic()
        wait_time = interval - (now - last_call)
        if wait_time > 0.0:
            time.sleep(wait_time)
        self._last_call_by_endpoint[endpoint_name] = time.monotonic()
