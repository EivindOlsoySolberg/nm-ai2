import json
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.domain.errors import LlmPlanningError
from app.domain.models import (
    AttachmentEnvelope,
    PlanAction,
    PlanStep,
    ResourceType,
    TaskPlan,
    TaskType,
    VerificationMode,
)
from app.files.ingestion import summarize_attachments


TASK_TYPES = [task.value for task in TaskType]
ACTIONS = [action.value for action in PlanAction]
RESOURCES = [resource.value for resource in ResourceType]
VERIFICATION_MODES = [mode.value for mode in VerificationMode]

PLAN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "task_type": {"type": "string", "enum": TASK_TYPES},
        "summary": {"type": "string"},
        "confidence": {"type": "number"},
        "verification_mode": {"type": "string", "enum": VERIFICATION_MODES},
        "notes": {"type": "array", "items": {"type": "string"}},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string"},
                    "action": {"type": "string", "enum": ACTIONS},
                    "resource": {"type": "string", "enum": RESOURCES},
                    "lookup": {"type": "object", "additionalProperties": True},
                    "payload": {"type": "object", "additionalProperties": True},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "verify": {"type": "boolean"},
                },
                "required": ["id", "action", "resource", "lookup", "payload", "depends_on", "verify"],
            },
        },
    },
    "required": ["task_type", "summary", "confidence", "verification_mode", "notes", "steps"],
}

SYSTEM_PROMPT = """You are planning Tripletex accounting tasks for a controlled execution engine.
Return only JSON that matches the provided schema.

Rules:
- Never output direct HTTP requests.
- Minimize total Tripletex API calls.
- Prefer ensure_entity when the target may already exist.
- Use create_order for orders and create_invoice for invoices.
- Use create_credit_note for credit notes and invoice reversals. The payload must include invoiceId.
- Use create_voucher for payment-like ledger postings.
- Use create_entity/update_entity/delete_entity only with supported resources.
- When a previous step creates or ensures a record, reference that id later with strings like ref:customer_main.
- Supported resources: employee, customer, product, project, department, order, invoice, travelExpense, ledger/voucher.
- Handle Norwegian, English, Spanish, Portuguese, Nynorsk, German, and French.
- Use attachment content when relevant.
- For employee role/access changes, use update_entity with the employee resource and include fields like roles or isAccountAdministrator.
- For department accounting module activation, include hasAccounting: true in the payload.
- If the task is unclear, return task_type unsupported with an empty steps list and explain the gap in notes.

Tripletex employee roles (use in update_entity payload under roles list with id):
- ROLE_ACCOUNTANT: id=1
- ROLE_ACCOUNT_ADMIN: id=2 (kontoadministrator)
- ROLE_DEPARTMENT_ADMIN: id=3 (avdelingsadministrator)
"""


class OpenAiPlanningInterpreter:
    """LLM-backed structured planner using the Responses API."""

    def __init__(self) -> None:
        self._client = httpx.Client(timeout=settings.openai_timeout_seconds, trust_env=False)

    def close(self) -> None:
        self._client.close()

    def interpret(self, prompt: str, attachments: List[AttachmentEnvelope]) -> Optional[TaskPlan]:
        if not settings.openai_api_key:
            return None

        content_blocks: List[Dict[str, Any]] = [{"type": "input_text", "text": prompt}]
        attachment_summary = summarize_attachments(attachments)
        if attachment_summary:
            content_blocks.append(
                {"type": "input_text", "text": "Attachment summary:\n{0}".format(attachment_summary)}
            )
        for attachment in attachments:
            if attachment.data_url:
                content_blocks.append({"type": "input_image", "image_url": attachment.data_url})

        payload = {
            "model": settings.openai_model,
            "input": [
                {"role": "system", "content": [{"type": "input_text", "text": SYSTEM_PROMPT}]},
                {"role": "user", "content": content_blocks},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "tripletex_execution_plan",
                    "schema": PLAN_SCHEMA,
                    "strict": True,
                }
            },
        }
        headers = {
            "Authorization": "Bearer {0}".format(settings.openai_api_key),
            "Content-Type": "application/json",
        }
        response = self._client.post(
            "{0}/responses".format(settings.openai_base_url.rstrip("/")),
            headers=headers,
            json=payload,
        )
        if response.is_error:
            raise LlmPlanningError(
                "OpenAI planning request failed with status {0}".format(response.status_code)
            )

        data = response.json()
        text_output = data.get("output_text")
        if not text_output:
            for item in data.get("output", []):
                for content in item.get("content", []):
                    if content.get("type") == "output_text" and content.get("text"):
                        text_output = content["text"]
                        break
                if text_output:
                    break
        if not text_output:
            raise LlmPlanningError("OpenAI planner returned no structured output")

        parsed = json.loads(text_output)
        return TaskPlan(
            task_type=TaskType(parsed["task_type"]),
            summary=parsed["summary"],
            confidence=float(parsed["confidence"]),
            verification_mode=VerificationMode(parsed["verification_mode"]),
            notes=list(parsed["notes"]),
            steps=[
                PlanStep(
                    id=step["id"],
                    action=PlanAction(step["action"]),
                    resource=ResourceType(step["resource"]),
                    lookup=dict(step["lookup"]),
                    payload=dict(step["payload"]),
                    depends_on=list(step["depends_on"]),
                    verify=bool(step["verify"]),
                )
                for step in parsed["steps"]
            ],
        )
