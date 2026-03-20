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
        PlanAction.ENSURE_ENTITY,
        PlanAction.ENSURE_ENTITY,
        PlanAction.CREATE_ORDER,
        PlanAction.CREATE_INVOICE,
    ]
    assert plan.steps[-1].payload["orders"][0]["id"] == "ref:order_main"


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


def test_project_prompt_extracts_org_number_and_project_manager_email() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create the project "Analysis Oakwood" linked to the customer Oakwood Ltd (org no. 849612913). The project manager is Lucy Taylor (lucy.taylor@example.org).',
        [],
    )

    assert plan.task_type == TaskType.CREATE_PROJECT
    assert plan.steps[0].lookup["organizationNumber"] == "849612913"
    assert plan.steps[0].payload["name"] == "Oakwood Ltd"
    assert plan.steps[1].payload["projectManager"]["email"] == "lucy.taylor@example.org"
    assert "startDate" in plan.steps[1].payload


def test_customer_create_includes_org_number() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Create customer Oakwood Ltd (org no. 849612913)",
        [],
    )

    assert plan.task_type == TaskType.CREATE_CUSTOMER
    assert plan.steps[0].payload["organizationNumber"] == "849612913"
    assert plan.steps[0].payload["name"] == "Oakwood Ltd"


def test_customer_update_uses_org_number_in_lookup() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Update customer Oakwood Ltd (org no. 849612913) with email info@oakwood.com",
        [],
    )

    assert plan.task_type == TaskType.UPDATE_CUSTOMER
    assert plan.steps[0].lookup["organizationNumber"] == "849612913"
    assert plan.steps[0].payload["email"] == "info@oakwood.com"
