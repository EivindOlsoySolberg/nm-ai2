from typing import Dict, List, Set

from app.domain.errors import PlanValidationError
from app.domain.models import PlanAction, PlanStep, ResourceType, TaskPlan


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
        ResourceType.TRAVEL_EXPENSE,
    },
    PlanAction.DELETE_ENTITY: {
        ResourceType.TRAVEL_EXPENSE,
        ResourceType.VOUCHER,
    },
    PlanAction.CREATE_ORDER: {ResourceType.ORDER},
    PlanAction.CREATE_INVOICE: {ResourceType.INVOICE},
    PlanAction.CREATE_VOUCHER: {ResourceType.VOUCHER},
}


def _detect_cycles(steps: List[PlanStep]) -> None:
    """Raise PlanValidationError if the dependency graph contains a cycle."""
    adjacency: Dict[str, List[str]] = {step.id: list(step.depends_on) for step in steps}
    visited: Set[str] = set()
    in_stack: Set[str] = set()

    def _dfs(node: str) -> None:
        visited.add(node)
        in_stack.add(node)
        for neighbour in adjacency.get(node, []):
            if neighbour in in_stack:
                raise PlanValidationError(
                    "Dependency cycle detected involving step {0}".format(neighbour)
                )
            if neighbour not in visited:
                _dfs(neighbour)
        in_stack.discard(node)

    for step_id in adjacency:
        if step_id not in visited:
            _dfs(step_id)


def _find_ref_strings(value: object) -> Set[str]:
    """Collect all ``ref:<alias>`` strings from a nested dict/list payload."""
    refs: Set[str] = set()
    if isinstance(value, str) and value.startswith("ref:"):
        refs.add(value.split(":", 1)[1])
    elif isinstance(value, dict):
        for item in value.values():
            refs.update(_find_ref_strings(item))
    elif isinstance(value, list):
        for item in value:
            refs.update(_find_ref_strings(item))
    return refs


class PlanValidator:
    """Validates structure, action/resource combinations, and dependency graph."""

    def validate(self, plan: TaskPlan) -> TaskPlan:
        step_ids: Set[str] = set()
        step_order: Dict[str, int] = {}
        for index, step in enumerate(plan.steps):
            if step.id in step_ids:
                raise PlanValidationError("Duplicate step id: {0}".format(step.id))
            step_ids.add(step.id)
            step_order[step.id] = index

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

        _detect_cycles(plan.steps)

        for step in plan.steps:
            refs = _find_ref_strings(step.payload)
            refs.update(_find_ref_strings(step.lookup))
            for alias in refs:
                if alias not in step_ids:
                    raise PlanValidationError(
                        "Step {0} references unknown alias ref:{1}".format(step.id, alias)
                    )
                if step_order[alias] >= step_order[step.id]:
                    raise PlanValidationError(
                        "Step {0} references ref:{1} before it is available".format(step.id, alias)
                    )
                if alias not in step.depends_on:
                    raise PlanValidationError(
                        "Step {0} must depend on ref:{1}".format(step.id, alias)
                    )

        return plan
