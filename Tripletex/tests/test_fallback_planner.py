from datetime import date, timedelta

from app.domain.models import PlanAction, ResourceType, TaskType
from app.planning.fallback import RuleFallbackPlanner


def test_employee_prompt_maps_to_create_employee_plan() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org",
        [],
    )

    assert plan.task_type == TaskType.CREATE_EMPLOYEE
    assert plan.steps[0].action == PlanAction.CREATE_ENTITY
    assert plan.steps[0].resource == ResourceType.EMPLOYEE
    assert plan.steps[0].payload["firstName"] == "Ola"


def test_invoice_prompt_builds_linked_multi_step_plan() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create invoice for customer "Acme AS" with product "Consulting" 1500',
        [],
    )

    assert plan.task_type == TaskType.CREATE_INVOICE
    assert [step.action for step in plan.steps] == [
        PlanAction.CREATE_ENTITY,
        PlanAction.CREATE_ENTITY,
        PlanAction.CREATE_ORDER,
        PlanAction.CREATE_INVOICE,
    ]
    invoice_step = plan.steps[-1]
    assert invoice_step.payload["orders"][0]["id"] == "ref:order_main"
    expected_due = (date.today() + timedelta(days=30)).isoformat()
    assert invoice_step.payload["invoiceDueDate"] == expected_due
    assert invoice_step.payload["invoiceDate"] != invoice_step.payload["invoiceDueDate"]


def test_payment_prompt_maps_to_voucher_workflow() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Registrer betaling på 1500 for faktura 42",
        [],
    )

    assert plan.task_type == TaskType.CREATE_PAYMENT
    assert plan.steps[0].action == PlanAction.CREATE_VOUCHER
    assert plan.steps[0].resource == ResourceType.VOUCHER
    assert plan.steps[0].payload["invoiceNumber"] == 42


def test_project_prompt_ensures_customer_before_project() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Lag prosjekt "Nytt HQ" for kunde "Acme AS"',
        [],
    )

    assert plan.task_type == TaskType.CREATE_PROJECT
    assert len(plan.steps) == 2
    assert plan.steps[0].resource == ResourceType.CUSTOMER
    assert plan.steps[1].resource == ResourceType.PROJECT
    assert plan.steps[1].payload["customer"]["id"] == "ref:customer_main"
    assert "startDate" in plan.steps[1].payload


def test_corrections_invoice_prompt_creates_voucher() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Korriger faktura 42 med beløp 500",
        [],
    )

    assert plan.task_type == TaskType.CORRECTIONS
    assert plan.steps[0].action == PlanAction.CREATE_VOUCHER
    assert plan.steps[0].resource == ResourceType.VOUCHER
    assert plan.steps[0].payload["invoiceNumber"] == 42


def test_corrections_voucher_delete_prompt() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Slett feil bilag 99",
        [],
    )

    assert plan.task_type == TaskType.CORRECTIONS
    assert plan.steps[0].action == PlanAction.DELETE_ENTITY
    assert plan.steps[0].resource == ResourceType.VOUCHER
    assert plan.steps[0].lookup["id"] == 99
