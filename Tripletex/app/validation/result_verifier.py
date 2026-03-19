from app.api.tripletex_client import TripletexClient
from app.domain.models import ExecutionStepReport, PlanAction, PlanStep, VerificationMode


class ExecutionVerifier:
    """Runs GET verification only when the plan explicitly needs it."""

    def should_verify(self, step: PlanStep, mode: VerificationMode) -> bool:
        return step.verify or mode == VerificationMode.CONFIRM_WRITE

    def verify(self, client: TripletexClient, step: PlanStep, report: ExecutionStepReport) -> bool:
        if report.resource_id is None:
            return False
        if step.action not in {
            PlanAction.ENSURE_ENTITY,
            PlanAction.CREATE_ENTITY,
            PlanAction.UPDATE_ENTITY,
            PlanAction.CREATE_ORDER,
            PlanAction.CREATE_INVOICE,
            PlanAction.CREATE_CREDIT_NOTE,
            PlanAction.CREATE_VOUCHER,
        }:
            return False
        return client.exists(step.resource, int(report.resource_id))
