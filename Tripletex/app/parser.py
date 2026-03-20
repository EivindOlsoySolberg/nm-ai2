from typing import List

from app.domain.models import AttachmentEnvelope, TaskPlan
from app.planning.fallback import RuleFallbackPlanner


def parse_prompt_to_plan(prompt: str, attachments: List[AttachmentEnvelope]) -> TaskPlan:
    """Compatibility wrapper for local debugging without the full service stack."""
    return RuleFallbackPlanner().build_plan(prompt, attachments)
