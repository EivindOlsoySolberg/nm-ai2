import json

import httpx
import pytest

from app.api.tripletex_client import TripletexClient
from app.domain.errors import PlanValidationError, TripletexApiError
from app.domain.models import (
    PlanAction,
    PlanStep,
    ResourceType,
    TaskPlan,
    TaskType,
)
from app.execution.engine import ExecutionEngine
from app.validation.plan_validator import PlanValidator
from app.validation.result_verifier import ExecutionVerifier


class TestCycleDetection:
    def test_rejects_direct_cycle(self) -> None:
        plan = TaskPlan(
            task_type=TaskType.CREATE_INVOICE,
            summary="cycle",
            steps=[
                PlanStep(
                    id="a",
                    action=PlanAction.ENSURE_ENTITY,
                    resource=ResourceType.CUSTOMER,
                    lookup={"name": "X"},
                    depends_on=["b"],
                ),
                PlanStep(
                    id="b",
                    action=PlanAction.ENSURE_ENTITY,
                    resource=ResourceType.PRODUCT,
                    lookup={"name": "Y"},
                    depends_on=["a"],
                ),
            ],
        )
        with pytest.raises(PlanValidationError, match="cycle"):
            PlanValidator().validate(plan)

    def test_accepts_acyclic_dependencies(self) -> None:
        plan = TaskPlan(
            task_type=TaskType.CREATE_INVOICE,
            summary="ok",
            steps=[
                PlanStep(
                    id="a",
                    action=PlanAction.ENSURE_ENTITY,
                    resource=ResourceType.CUSTOMER,
                    lookup={"name": "X"},
                ),
                PlanStep(
                    id="b",
                    action=PlanAction.ENSURE_ENTITY,
                    resource=ResourceType.PRODUCT,
                    lookup={"name": "Y"},
                    depends_on=["a"],
                ),
            ],
        )
        validated = PlanValidator().validate(plan)
        assert len(validated.steps) == 2


class TestRefValidation:
    def test_rejects_unknown_ref_in_payload(self) -> None:
        plan = TaskPlan(
            task_type=TaskType.CREATE_ORDER,
            summary="bad ref",
            steps=[
                PlanStep(
                    id="order_main",
                    action=PlanAction.CREATE_ORDER,
                    resource=ResourceType.ORDER,
                    payload={
                        "customer": {"id": "ref:nonexistent"},
                        "orderDate": "2026-01-01",
                    },
                ),
            ],
        )
        with pytest.raises(PlanValidationError, match="ref:nonexistent"):
            PlanValidator().validate(plan)

    def test_accepts_valid_refs(self) -> None:
        plan = TaskPlan(
            task_type=TaskType.CREATE_ORDER,
            summary="valid ref",
            steps=[
                PlanStep(
                    id="customer_main",
                    action=PlanAction.ENSURE_ENTITY,
                    resource=ResourceType.CUSTOMER,
                    lookup={"name": "Acme"},
                    payload={"name": "Acme", "isCustomer": True},
                ),
                PlanStep(
                    id="order_main",
                    action=PlanAction.CREATE_ORDER,
                    resource=ResourceType.ORDER,
                    payload={
                        "customer": {"id": "ref:customer_main"},
                        "orderDate": "2026-01-01",
                    },
                    depends_on=["customer_main"],
                ),
            ],
        )
        validated = PlanValidator().validate(plan)
        assert len(validated.steps) == 2


class TestStepLevelRetry:
    def test_retries_on_retryable_api_error(self) -> None:
        call_count = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal call_count
            if request.method == "POST" and request.url.path == "/v2/employee":
                call_count += 1
                if call_count == 1:
                    return httpx.Response(503, json={"error": {"message": "service unavailable"}})
                payload = json.loads(request.content.decode("utf-8"))
                return httpx.Response(200, json={"value": {"id": 1001, **payload}})
            return httpx.Response(404, json={"error": {"message": "not found"}})

        client = TripletexClient(
            base_url="https://tx-proxy.ainm.no/v2",
            session_token="token",
            transport=httpx.MockTransport(handler),
        )
        plan = TaskPlan(
            task_type=TaskType.CREATE_EMPLOYEE,
            summary="Create employee",
            steps=[
                PlanStep(
                    id="emp",
                    action=PlanAction.CREATE_ENTITY,
                    resource=ResourceType.EMPLOYEE,
                    payload={"firstName": "Test", "lastName": "User"},
                ),
            ],
        )

        report = ExecutionEngine(verifier=ExecutionVerifier()).execute(client, plan)
        assert report.steps[0].resource_id == 1001
        client.close()

    def test_non_retryable_error_raises_immediately(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                return httpx.Response(422, json={"error": {"message": "validation failed"}})
            return httpx.Response(404, json={"error": {"message": "not found"}})

        client = TripletexClient(
            base_url="https://tx-proxy.ainm.no/v2",
            session_token="token",
            transport=httpx.MockTransport(handler),
        )
        plan = TaskPlan(
            task_type=TaskType.CREATE_EMPLOYEE,
            summary="Create employee",
            steps=[
                PlanStep(
                    id="emp",
                    action=PlanAction.CREATE_ENTITY,
                    resource=ResourceType.EMPLOYEE,
                    payload={"firstName": "Test", "lastName": "User"},
                ),
            ],
        )

        with pytest.raises(TripletexApiError) as exc_info:
            ExecutionEngine(verifier=ExecutionVerifier()).execute(client, plan)
        assert exc_info.value.status_code == 422
        client.close()
