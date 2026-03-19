from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from app.api.tripletex_client import TripletexClient
from app.domain.errors import TripletexApiError
from app.domain.models import (
    ExecutionReport,
    ExecutionStepReport,
    PlanAction,
    PlanStep,
    ResourceType,
    TaskPlan,
)
from app.validation.result_verifier import ExecutionVerifier


def _extract_id(response: Dict[str, Any]) -> Optional[int]:
    if "value" in response and isinstance(response["value"], dict):
        return response["value"].get("id")
    return response.get("id")


def _strip_nones(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _strip_nones(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_strip_nones(item) for item in value if item is not None]
    return value


@dataclass
class ExecutionContext:
    ids: Dict[str, int] = field(default_factory=dict)
    records: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def remember(self, alias: str, response: Dict[str, Any]) -> Optional[int]:
        resource_id = _extract_id(response)
        if resource_id is not None:
            self.ids[alias] = int(resource_id)
        self.records[alias] = response
        return resource_id


class ExecutionEngine:
    """Executes a validated plan while reusing ids from prior steps."""

    def __init__(self, verifier: ExecutionVerifier) -> None:
        self._verifier = verifier

    def _resolve_refs(self, payload: Any, context: ExecutionContext) -> Any:
        if isinstance(payload, str) and payload.startswith("ref:"):
            alias = payload.split(":", 1)[1]
            return context.ids.get(alias)
        if isinstance(payload, list):
            return [self._resolve_refs(item, context) for item in payload]
        if isinstance(payload, dict):
            return {key: self._resolve_refs(value, context) for key, value in payload.items()}
        return payload

    def _ensure_entity(self, client: TripletexClient, step: PlanStep, context: ExecutionContext) -> ExecutionStepReport:
        if "id" in step.lookup:
            resource_id = int(step.lookup["id"])
            context.ids[step.id] = resource_id
            return ExecutionStepReport(
                step_id=step.id,
                action=step.action,
                resource=step.resource,
                resource_id=resource_id,
                performed=False,
            )

        lookup = _strip_nones(self._resolve_refs(step.lookup, context))
        existing = client.find_single(step.resource, lookup)
        if existing:
            resource_id = context.remember(step.id, existing)
            return ExecutionStepReport(
                step_id=step.id,
                action=step.action,
                resource=step.resource,
                resource_id=resource_id,
                performed=False,
                response=existing,
            )

        payload = _strip_nones(self._resolve_refs(step.payload, context))
        created = client.create_resource(step.resource, payload)
        resource_id = context.remember(step.id, created)
        return ExecutionStepReport(
            step_id=step.id,
            action=step.action,
            resource=step.resource,
            resource_id=resource_id,
            performed=True,
            response=created,
        )

    def _update_entity(self, client: TripletexClient, step: PlanStep, context: ExecutionContext) -> ExecutionStepReport:
        lookup = _strip_nones(self._resolve_refs(step.lookup, context))
        target = client.find_single(step.resource, lookup)
        if target is None:
            raise TripletexApiError(404, "No {0} matched update lookup".format(step.resource.value))

        merged = dict(target)
        merged.update(_strip_nones(self._resolve_refs(step.payload, context)))
        response = client.update_resource(step.resource, int(target["id"]), merged)
        resource_id = context.remember(step.id, response if response else target)
        return ExecutionStepReport(
            step_id=step.id,
            action=step.action,
            resource=step.resource,
            resource_id=resource_id or int(target["id"]),
            performed=True,
            response=response,
        )

    def _delete_entity(self, client: TripletexClient, step: PlanStep, context: ExecutionContext) -> ExecutionStepReport:
        lookup = _strip_nones(self._resolve_refs(step.lookup, context))
        target_id = lookup.get("id")
        if target_id is None:
            existing = client.find_single(step.resource, lookup)
            if existing is None:
                return ExecutionStepReport(
                    step_id=step.id,
                    action=step.action,
                    resource=step.resource,
                    performed=False,
                )
            target_id = int(existing["id"])

        client.delete_resource(step.resource, int(target_id))
        context.ids[step.id] = int(target_id)
        return ExecutionStepReport(
            step_id=step.id,
            action=step.action,
            resource=step.resource,
            resource_id=int(target_id),
            performed=True,
        )

    def _create_write_step(self, client: TripletexClient, step: PlanStep, context: ExecutionContext) -> ExecutionStepReport:
        payload = _strip_nones(self._resolve_refs(step.payload, context))
        if step.action == PlanAction.CREATE_ORDER:
            response = client.create_resource(ResourceType.ORDER, payload)
        elif step.action == PlanAction.CREATE_INVOICE:
            response = client.create_resource(ResourceType.INVOICE, payload)
        elif step.action == PlanAction.CREATE_CREDIT_NOTE:
            invoice_id = payload.pop("invoiceId", None)
            if invoice_id is None:
                raise TripletexApiError(400, "create_credit_note step requires invoiceId in payload")
            response = client.create_credit_note(int(invoice_id), payload)
        elif step.action == PlanAction.CREATE_VOUCHER:
            response = client.create_resource(ResourceType.VOUCHER, payload)
        else:
            response = client.create_resource(step.resource, payload)

        resource_id = context.remember(step.id, response)
        return ExecutionStepReport(
            step_id=step.id,
            action=step.action,
            resource=step.resource,
            resource_id=resource_id,
            performed=True,
            response=response,
        )

    def execute(self, client: TripletexClient, plan: TaskPlan) -> ExecutionReport:
        context = ExecutionContext()
        report = ExecutionReport(task_type=plan.task_type)
        for step in plan.steps:
            if step.action == PlanAction.ENSURE_ENTITY:
                step_report = self._ensure_entity(client, step, context)
            elif step.action == PlanAction.CREATE_ENTITY:
                step_report = self._create_write_step(client, step, context)
            elif step.action == PlanAction.UPDATE_ENTITY:
                step_report = self._update_entity(client, step, context)
            elif step.action == PlanAction.DELETE_ENTITY:
                step_report = self._delete_entity(client, step, context)
            elif step.action in {
                PlanAction.CREATE_ORDER,
                PlanAction.CREATE_INVOICE,
                PlanAction.CREATE_CREDIT_NOTE,
                PlanAction.CREATE_VOUCHER,
            }:
                step_report = self._create_write_step(client, step, context)
            else:
                raise TripletexApiError(500, "Unsupported plan action {0}".format(step.action.value))

            if self._verifier.should_verify(step, plan.verification_mode):
                step_report.verified = self._verifier.verify(client, step, step_report)
            report.steps.append(step_report)

        report.api_calls = len(client.call_log)
        return report
