import os
import pytest

from app.domain.models import AttachmentEnvelope, TaskPlan
from app.llm.openai_planner import OpenAiPlanningInterpreter

# This marker skips tests in this file if the OPENAI_API_KEY environment variable is not set.
# These tests make real calls to the OpenAI API to generate plans, which are then captured in snapshots.
# To update snapshots, run: pytest --snapshot-update
requires_openai = pytest.mark.skipif(
    not os.getenv("OPENAI_API_KEY"), reason="OPENAI_API_KEY environment variable not set"
)


@requires_openai
def test_plan_for_create_customer_and_invoice(snapshot):
    """
    Golden test for a multi-step, Tier 2 task.
    Tests the LLM's ability to:
    1. Understand a Norwegian prompt for a multi-step task.
    2. Create a plan to first create a customer.
    3. Create a plan to then create an invoice for that new customer.
    4. Use references to link the two steps.
    """
    # 1. Setup
    interpreter = OpenAiPlanningInterpreter()
    prompt = (
        'Opprett en ny kunde "Baker Hansen AS" med e-post "kontakt@bakerhansen.no" og '
        "organisasjonsnummer 987654321. Send dem deretter en faktura på 1500 NOK for "
        '"Rådgivningstjenester".'
    )
    attachments = []

    # 2. Execute
    plan: TaskPlan = interpreter.interpret(prompt, attachments)

    # 3. Assert
    # The first time this test is run, it will create a snapshot file.
    # Subsequent runs will compare the output to this file.
    # If the LLM's output changes, the test will fail.
    # Use .model_dump() to get a serializable dict from the Pydantic model.
    snapshot.assert_match(plan.model_dump(mode="json"), "create_customer_and_invoice_plan.json")

    # Close the client to avoid resource warnings
    interpreter.close()
