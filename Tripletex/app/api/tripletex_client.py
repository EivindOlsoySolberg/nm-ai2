from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.domain.errors import TripletexApiError
from app.domain.models import ResourceType


QUERYABLE_FIELDS = (
    ("id", "id"),
    ("organizationNumber", "organizationNumber"),
    ("name", "name"),
    ("email", "email"),
    ("firstName", "firstName"),
    ("lastName", "lastName"),
    ("displayName", "displayName"),
    ("phoneNumber", "phoneNumber"),
    ("mobilePhoneNumber", "mobilePhoneNumber"),
)


@dataclass
class TripletexClient:
    base_url: str
    session_token: str
    verify_tls: bool = True
    transport: Optional[httpx.BaseTransport] = None
    call_log: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._client = httpx.Client(
            base_url=self.base_url.rstrip("/"),
            auth=("0", self.session_token),
            timeout=settings.tripletex_timeout_seconds,
            verify=self.verify_tls,
            transport=self.transport,
        )

    def close(self) -> None:
        self._client.close()

    def _parse_error(self, response: httpx.Response) -> TripletexApiError:
        data: Dict[str, Any]
        try:
            data = response.json()
        except Exception:
            data = {}

        message = response.text
        if isinstance(data, dict):
            error_obj = data.get("error")
            if isinstance(error_obj, dict) and error_obj.get("message"):
                message = str(error_obj["message"])
            elif data.get("message"):
                message = str(data["message"])

        retryable = response.status_code in {408, 409, 429, 500, 502, 503, 504}
        return TripletexApiError(
            response.status_code,
            "Tripletex API error {0}: {1}".format(response.status_code, message),
            details=data,
            retryable=retryable,
        )

    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        attempts = max(1, settings.tripletex_max_retries + 1)
        last_error: Optional[TripletexApiError] = None
        for attempt in range(1, attempts + 1):
            try:
                response = self._client.request(method, path, **kwargs)
            except httpx.HTTPError as exc:
                if attempt >= attempts:
                    raise TripletexApiError(599, "Tripletex transport error: {0}".format(exc), retryable=True) from exc
                continue

            self.call_log.append(
                {
                    "method": method,
                    "path": path,
                    "params": kwargs.get("params"),
                    "json": kwargs.get("json"),
                    "status_code": response.status_code,
                }
            )
            if response.is_error:
                last_error = self._parse_error(response)
                if not last_error.retryable or attempt >= attempts:
                    raise last_error
                continue

            if not response.content:
                return {}
            return response.json()

        if last_error is not None:
            raise last_error
        raise TripletexApiError(599, "Tripletex request failed without response", retryable=True)

    def list_resource(self, resource: ResourceType, **params: Any) -> Dict[str, Any]:
        return self._request("GET", "/" + resource.value, params=params)

    def create_resource(self, resource: ResourceType, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/" + resource.value, json=payload)

    def update_resource(self, resource: ResourceType, resource_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("PUT", "/{0}/{1}".format(resource.value, resource_id), json=payload)

    def delete_resource(self, resource: ResourceType, resource_id: int) -> Dict[str, Any]:
        return self._request("DELETE", "/{0}/{1}".format(resource.value, resource_id))

    def exists(self, resource: ResourceType, resource_id: int) -> bool:
        try:
            self._request("GET", "/{0}/{1}".format(resource.value, resource_id))
            return True
        except TripletexApiError:
            return False

    def find_single(self, resource: ResourceType, match_fields: Dict[str, Any], fields: str = "*") -> Optional[Dict[str, Any]]:
        if not match_fields:
            return None

        if "id" in match_fields:
            try:
                response = self._request("GET", "/{0}/{1}".format(resource.value, int(match_fields["id"])))
                if "value" in response and isinstance(response["value"], dict):
                    return response["value"]
                return response
            except TripletexApiError:
                return None

        params: Dict[str, Any] = {"fields": fields, "count": 25}
        for input_key, query_key in QUERYABLE_FIELDS:
            if input_key in match_fields:
                params[query_key] = match_fields[input_key]
                break

        response = self.list_resource(resource, **params)
        values = response.get("values", [])
        if not values:
            return None

        normalized = {key: str(value).strip().lower() for key, value in match_fields.items()}
        exact_matches = []
        for candidate in values:
            candidate_ok = True
            for key, expected in normalized.items():
                actual = candidate.get(key)
                if actual is None and key == "displayName":
                    actual = candidate.get("displayName")
                if actual is None:
                    candidate_ok = False
                    break
                if str(actual).strip().lower() != expected:
                    candidate_ok = False
                    break
            if candidate_ok:
                exact_matches.append(candidate)

        if len(exact_matches) == 1:
            return exact_matches[0]
        if exact_matches and "organizationNumber" in match_fields:
            return exact_matches[0]
        if len(values) == 1:
            return values[0]
        return None
