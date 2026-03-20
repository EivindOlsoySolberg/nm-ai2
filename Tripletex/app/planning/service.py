from typing import List

from app.domain.models import AttachmentEnvelope, TaskPlan
from app.llm.openai_planner import OpenAiPlanningInterpreter
from app.logging_utils import get_logger
from app.planning.fallback import RuleFallbackPlanner
from app.validation.plan_validator import PlanValidator


logger = get_logger("tripletex-agent.planning")


class PlanningService:
    """Builds a validated execution plan from prompt + attachments."""

    def __init__(
        self,
        *,
        llm_interpreter: OpenAiPlanningInterpreter,
        fallback_planner: RuleFallbackPlanner,
        validator: PlanValidator,
    ) -> None:
        self._llm_interpreter = llm_interpreter
        self._fallback_planner = fallback_planner
        self._validator = validator

    def build_plan(self, prompt: str, attachments: List[AttachmentEnvelope]) -> TaskPlan:
        llm_plan = None
        try:
            llm_plan = self._llm_interpreter.interpret(prompt, attachments)
        except Exception as exc:
            logger.warning("llm_plan_failed error=%s", exc)

        if llm_plan is not None:
            return self._validator.validate(llm_plan)

        fallback_plan = self._fallback_planner.build_plan(prompt, attachments)
        return self._validator.validate(fallback_plan)

    def close(self) -> None:
        self._llm_interpreter.close()
