from typing import Set

from app.domain.errors import PlanValidationError
from app.domain.models import PlanAction, ResourceType, TaskPlan


ACTION_RESOURCE_RULES = {
    PlanAction.ENSURE_ENTITY: {
        ResourceType.EMPLOYEE,
        ResourceType.CUSTOMER,
        ResourceType.PRODUCT,
        ResourceType.PROJECT,
        ResourceType.DEPARTMENT,
        ResourceType.TRAVEL_EXPENSE,
    },
    PlanAction.CREATE_ENTITY: {
        ResourceType.EMPLOYEE,
        ResourceType.CUSTOMER,
        ResourceType.PRODUCT,
        ResourceType.PROJECT,
        ResourceType.DEPARTMENT,
        ResourceType.TRAVEL_EXPENSE,
    },
    PlanAction.UPDATE_ENTITY: {
        ResourceType.EMPLOYEE,
        ResourceType.CUSTOMER,
        ResourceType.PROJECT,
        ResourceType.DEPARTMENT,
        ResourceType.TRAVEL_EXPENSE,
    },
    PlanAction.DELETE_ENTITY: {
        ResourceType.EMPLOYEE,
        ResourceType.CUSTOMER,
        ResourceType.DEPARTMENT,
        ResourceType.TRAVEL_EXPENSE,
        ResourceType.VOUCHER,
    },
    PlanAction.CREATE_ORDER: {ResourceType.ORDER},
    PlanAction.CREATE_INVOICE: {ResourceType.INVOICE},
    PlanAction.CREATE_VOUCHER: {ResourceType.VOUCHER},
}


class PlanValidator:
    """Validates structure and supported action/resource combinations."""

    def validate(self, plan: TaskPlan) -> TaskPlan:
        step_ids: Set[str] = set()
        for step in plan.steps:
            if step.id in step_ids:
                raise PlanValidationError("Duplicate step id: {0}".format(step.id))
            step_ids.add(step.id)

            allowed_resources = ACTION_RESOURCE_RULES.get(step.action, set())
            if step.resource not in allowed_resources:
                raise PlanValidationError(
                    "Unsupported action/resource combination: {0} -> {1}".format(
                        step.action.value, step.resource.value
                    )
                )

            if step.action in {PlanAction.ENSURE_ENTITY, PlanAction.UPDATE_ENTITY, PlanAction.DELETE_ENTITY}:
                if not step.lookup:
                    raise PlanValidationError(
                        "Step {0} requires lookup data for {1}".format(step.id, step.action.value)
                    )

            if step.action in {
                PlanAction.CREATE_ENTITY,
                PlanAction.UPDATE_ENTITY,
                PlanAction.CREATE_ORDER,
                PlanAction.CREATE_INVOICE,
                PlanAction.CREATE_VOUCHER,
            } and not step.payload:
                raise PlanValidationError(
                    "Step {0} requires payload data for {1}".format(step.id, step.action.value)
                )

        if plan.task_type.value != "unsupported" and not plan.steps:
            raise PlanValidationError("Non-unsupported plans must contain at least one step")

        for step in plan.steps:
            for dependency in step.depends_on:
                if dependency == step.id:
                    raise PlanValidationError("Step {0} cannot depend on itself".format(step.id))
                if dependency not in step_ids:
                    raise PlanValidationError(
                        "Step {0} depends on unknown step {1}".format(step.id, dependency)
                    )

        return plan
