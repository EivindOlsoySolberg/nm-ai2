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


def test_payment_amount_extracted_as_monetary_value_not_invoice_ref() -> None:
    """The payment amount (1500) must not be confused with the invoice number (42)."""
    plan = RuleFallbackPlanner().build_plan(
        "Registrer betaling på 1500 for faktura 42",
        [],
    )

    assert plan.steps[0].payload["amount"] == 1500.0
    assert plan.steps[0].payload["invoiceNumber"] == 42


def test_payment_amount_extracted_from_english_prompt() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Register payment of 2500 for invoice 99",
        [],
    )

    assert plan.task_type == TaskType.CREATE_PAYMENT
    assert plan.steps[0].payload["amount"] == 2500.0
    assert plan.steps[0].payload["invoiceNumber"] == 99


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


# ── Delete flows ─────────────────────────────────────────────────────────────

def test_delete_employee_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Slett ansatt Kari Nordmann",
        [],
    )

    assert plan.task_type == TaskType.DELETE_EMPLOYEE
    assert plan.steps[0].action == PlanAction.DELETE_ENTITY
    assert plan.steps[0].resource == ResourceType.EMPLOYEE
    assert plan.steps[0].lookup["firstName"] == "Kari"
    assert plan.steps[0].lookup["lastName"] == "Nordmann"


def test_delete_customer_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Delete customer Oakwood Ltd",
        [],
    )

    assert plan.task_type == TaskType.DELETE_CUSTOMER
    assert plan.steps[0].action == PlanAction.DELETE_ENTITY
    assert plan.steps[0].resource == ResourceType.CUSTOMER
    assert plan.steps[0].lookup["name"] == "Oakwood Ltd"


def test_delete_project_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Slett prosjekt "Gammelt Prosjekt"',
        [],
    )

    assert plan.task_type == TaskType.DELETE_PROJECT
    assert plan.steps[0].action == PlanAction.DELETE_ENTITY
    assert plan.steps[0].resource == ResourceType.PROJECT


def test_delete_travel_expense_maps_to_correct_plan() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Slett reiseregning 55",
        [],
    )

    assert plan.task_type == TaskType.DELETE_TRAVEL_EXPENSE
    assert plan.steps[0].lookup["id"] == 55


def test_delete_voucher_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Slett bilag 12",
        [],
    )

    assert plan.task_type == TaskType.DELETE_VOUCHER
    assert plan.steps[0].lookup["id"] == 12


def test_delete_invoice_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Delete invoice 77",
        [],
    )

    assert plan.task_type == TaskType.DELETE_INVOICE
    assert plan.steps[0].action == PlanAction.DELETE_ENTITY
    assert plan.steps[0].resource == ResourceType.INVOICE
    assert plan.steps[0].lookup["id"] == 77


def test_delete_order_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Delete order 33",
        [],
    )

    assert plan.task_type == TaskType.DELETE_ORDER
    assert plan.steps[0].action == PlanAction.DELETE_ENTITY
    assert plan.steps[0].resource == ResourceType.ORDER
    assert plan.steps[0].lookup["id"] == 33


# ── Update flows ─────────────────────────────────────────────────────────────

def test_update_product_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Update product "Consulting" price 750',
        [],
    )

    assert plan.task_type == TaskType.UPDATE_PRODUCT
    assert plan.steps[0].action == PlanAction.UPDATE_ENTITY
    assert plan.steps[0].resource == ResourceType.PRODUCT
    assert plan.steps[0].lookup["name"] == "Consulting"
    assert plan.steps[0].payload["priceExcludingVatCurrency"] == 750.0


def test_update_project_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Oppdater prosjekt "Nytt HQ" prosjektleder lucy@example.com',
        [],
    )

    assert plan.task_type == TaskType.UPDATE_PROJECT
    assert plan.steps[0].action == PlanAction.UPDATE_ENTITY
    assert plan.steps[0].resource == ResourceType.PROJECT
    assert plan.steps[0].payload["projectManager"]["email"] == "lucy@example.com"


def test_update_department_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Update department "Sales" to enable accounting',
        [],
    )

    assert plan.task_type == TaskType.UPDATE_DEPARTMENT
    assert plan.steps[0].action == PlanAction.UPDATE_ENTITY
    assert plan.steps[0].resource == ResourceType.DEPARTMENT
    assert plan.steps[0].payload.get("hasAccounting") is True


# ── Entity detection ──────────────────────────────────────────────────────────

def test_employee_detected_before_project_when_appears_first() -> None:
    """An 'add employee' prompt that also mentions a project should route to employee."""
    plan = RuleFallbackPlanner().build_plan(
        "Add employee John Doe to the sales project",
        [],
    )

    assert plan.task_type == TaskType.CREATE_EMPLOYEE


def test_create_order_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create order for customer "Big Corp" with product "Widget" 200',
        [],
    )

    assert plan.task_type == TaskType.CREATE_ORDER
    assert plan.steps[0].resource == ResourceType.CUSTOMER
    assert plan.steps[1].resource == ResourceType.PRODUCT
    assert plan.steps[2].action == PlanAction.CREATE_ORDER

