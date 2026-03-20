import json

import httpx
import pytest

from app.api.tripletex_client import TripletexClient
from app.domain.errors import TripletexApiError
from app.domain.models import PlanAction, PlanStep, ResourceType, TaskPlan, TaskType
from app.execution.engine import ExecutionEngine
from app.validation.result_verifier import ExecutionVerifier


def test_project_create_resolves_project_manager_by_email_before_post() -> None:
    captured_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/v2/employee":
            return httpx.Response(
                200,
                json={
                    "values": [
                        {
                            "id": 18442570,
                            "displayName": "Amanda L Brenden 490981c7",
                            "email": "amanda.l.brenden@gmail.com",
                            "employments": [{"id": 1}],
                        }
                    ]
                },
            )
        if request.method == "POST" and request.url.path == "/v2/project":
            payload = json.loads(request.content.decode("utf-8"))
            captured_payloads.append(payload)
            return httpx.Response(200, json={"value": {"id": 4001}})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    client = TripletexClient(
        base_url="https://tx-proxy.ainm.no/v2",
        session_token="token",
        transport=httpx.MockTransport(handler),
    )
    plan = TaskPlan(
        task_type=TaskType.CREATE_PROJECT,
        summary="Create project",
        steps=[
            PlanStep(
                id="project_create",
                action=PlanAction.CREATE_ENTITY,
                resource=ResourceType.PROJECT,
                payload={
                    "name": "Analysis Oakwood",
                    "startDate": "2026-03-19",
                    "projectManager": {"email": "amanda.l.brenden@gmail.com"},
                },
            )
        ],
    )

    report = ExecutionEngine(verifier=ExecutionVerifier()).execute(client, plan)

    assert report.steps[0].resource_id == 4001
    assert captured_payloads[0]["projectManager"] == {"id": 18442570}
    client.close()


def test_project_create_stops_before_post_when_project_manager_is_ineligible() -> None:
    captured_paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_paths.append(request.url.path)
        if request.method == "GET" and request.url.path == "/v2/employee":
            return httpx.Response(
                200,
                json={
                    "values": [
                        {
                            "id": 18473472,
                            "displayName": "Lucy Taylor",
                            "email": "lucy.taylor@example.org",
                            "employments": [],
                        }
                    ]
                },
            )
        if request.method == "POST" and request.url.path == "/v2/project":
            pytest.fail("Project create should not be called for an ineligible project manager")
        return httpx.Response(404, json={"error": {"message": "not found"}})

    client = TripletexClient(
        base_url="https://tx-proxy.ainm.no/v2",
        session_token="token",
        transport=httpx.MockTransport(handler),
    )
    plan = TaskPlan(
        task_type=TaskType.CREATE_PROJECT,
        summary="Create project",
        steps=[
            PlanStep(
                id="project_create",
                action=PlanAction.CREATE_ENTITY,
                resource=ResourceType.PROJECT,
                payload={
                    "name": "Analysis Oakwood",
                    "startDate": "2026-03-19",
                    "projectManager": {"email": "lucy.taylor@example.org"},
                },
            )
        ],
    )

    with pytest.raises(TripletexApiError) as exc_info:
        ExecutionEngine(verifier=ExecutionVerifier()).execute(client, plan)

    assert exc_info.value.status_code == 422
    assert exc_info.value.details["field"] == "projectManager.id"
    assert captured_paths == ["/v2/employee"]
    client.close()
