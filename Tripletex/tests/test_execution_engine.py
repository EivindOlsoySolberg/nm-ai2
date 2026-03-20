import json

import httpx

from app.api.tripletex_client import TripletexClient
from app.domain.models import PlanAction, PlanStep, ResourceType, TaskPlan, TaskType
from app.execution.engine import ExecutionEngine
from app.validation.result_verifier import ExecutionVerifier


def test_project_create_omits_unresolved_project_manager_id() -> None:
    call_log = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v2/project":
            payload = json.loads(request.content.decode("utf-8"))
            call_log.append(payload)
            assert "projectManager" not in payload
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
                    "name": "A1 Upgrade",
                    "projectManager": {"id": 12345},
                },
            )
        ],
    )

    report = ExecutionEngine(verifier=ExecutionVerifier()).execute(client, plan)

    assert report.steps[0].resource_id == 4001
    assert call_log == [{"name": "A1 Upgrade"}]
    client.close()
