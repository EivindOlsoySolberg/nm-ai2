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


def test_employee_prompt_maps_account_admin_role_to_user_type() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Opprett en ansatt med navn Ola Nordmann og e-post ola@example.org. Han skal være kontoadministrator.",
        [],
    )

    assert plan.task_type == TaskType.CREATE_EMPLOYEE
    assert plan.steps[0].payload["userType"] == 1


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


# ── Unsupported flows ────────────────────────────────────────────────────────

def test_delete_employee_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan("Slett ansatt Kari Nordmann", [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_delete_customer_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan("Delete customer Oakwood Ltd", [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_delete_project_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan('Slett prosjekt "Gammelt Prosjekt"', [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_delete_invoice_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan("Delete invoice 77", [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_delete_order_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan("Delete order 33", [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_update_product_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan('Update product "Consulting" price 750', [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_update_project_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan('Oppdater prosjekt "Nytt HQ" prosjektleder lucy@example.com', [])
    assert plan.task_type == TaskType.UNSUPPORTED


def test_update_department_prompt_is_rejected_as_unsupported() -> None:
    plan = RuleFallbackPlanner().build_plan('Update department "Sales" to enable accounting', [])
    assert plan.task_type == TaskType.UNSUPPORTED


# ── Entity detection ──────────────────────────────────────────────────────────

def test_employee_detected_before_project_when_appears_first() -> None:
    """An 'add employee' prompt that also mentions a project should route to employee."""
    plan = RuleFallbackPlanner().build_plan(
        "Add employee John Doe to the sales project",
        [],
    )

    assert plan.task_type == TaskType.CREATE_EMPLOYEE


def test_earliest_action_word_is_used_for_entity_anchor() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Please delete invoice 77 and do not create a customer',
        [],
    )

    assert plan.task_type == TaskType.UNSUPPORTED


def test_create_order_prompt_routes_correctly() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create order for customer "Big Corp" with product "Widget" 200',
        [],
    )

    assert plan.task_type == TaskType.CREATE_ORDER
    assert plan.steps[0].resource == ResourceType.CUSTOMER
    assert plan.steps[1].resource == ResourceType.PRODUCT
    assert plan.steps[2].action == PlanAction.CREATE_ORDER


def test_invoice_prompt_uses_customer_org_number_in_ensure_lookup() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create invoice for customer "Oakwood Ltd" (org no. 849612913) with product "Consulting" 1500',
        [],
    )

    assert plan.task_type == TaskType.CREATE_INVOICE
    assert plan.steps[0].lookup["organizationNumber"] == "849612913"
    assert plan.steps[0].payload["organizationNumber"] == "849612913"


def test_order_prompt_extracts_line_quantity() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create order for customer "Big Corp" with product "Widget" 200 quantity 3',
        [],
    )

    assert plan.task_type == TaskType.CREATE_ORDER
    assert plan.steps[2].payload["orderLines"][0]["count"] == 3


def test_invoice_prompt_uses_second_date_as_due_date() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create invoice for customer "Acme AS" with product "Consulting" 1500 on 2026-04-01 due 2026-04-15',
        [],
    )

    assert plan.task_type == TaskType.CREATE_INVOICE
    assert plan.steps[2].payload["orderDate"] == "2026-04-01"
    assert plan.steps[3].payload["invoiceDate"] == "2026-04-01"
    assert plan.steps[3].payload["invoiceDueDate"] == "2026-04-15"

