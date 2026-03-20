from app.domain.models import PlanAction, ResourceType, TaskType
from app.planning.fallback import (
    RuleFallbackPlanner,
    _extract_amount,
    _extract_quantity,
)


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


# ── Amount extraction correctness ─────────────────────────────────────────────

def test_amount_extraction_ignores_date_components() -> None:
    """Date parts (e.g. '15' from 2026-04-15) must not be mistaken for price."""
    amount = _extract_amount("product Consulting 1500 on 2026-04-01 due 2026-04-15")
    assert amount == 1500.0


def test_amount_extraction_ignores_quantity_keyword() -> None:
    """When 'quantity 3' follows a price, the amount should be the price, not 3."""
    amount = _extract_amount('product "Widget" 200 quantity 3')
    assert amount == 200.0


def test_amount_extraction_handles_quantity_antall() -> None:
    """Norwegian 'antall' should also be stripped before amount extraction."""
    amount = _extract_amount('produkt "Dings" 750 antall 5')
    assert amount == 750.0


def test_amount_extraction_handles_stk() -> None:
    """Norwegian 'stk' (pieces) should be stripped before amount extraction."""
    amount = _extract_amount("produkt Widget 200 5 stk")
    assert amount == 200.0


def test_amount_extraction_with_currency_marker() -> None:
    """Amount followed by 'kr' or 'NOK' should be preferred."""
    amount = _extract_amount("betaling 1500 kr for faktura 42")
    assert amount == 1500.0


# ── Quantity extraction ─────────────────────────────────────────────────────

def test_quantity_extraction_stk_pattern() -> None:
    """Norwegian '5 stk' should be recognized as quantity."""
    qty = _extract_quantity("5 stk Widget til 200 kr", "Widget")
    assert qty == 5


def test_quantity_extraction_stykk_pattern() -> None:
    qty = _extract_quantity("bestill 3 stykk", None)
    assert qty == 3


# ── Norwegian 'bestill' keyword ──────────────────────────────────────────────

def test_bestill_routes_to_order() -> None:
    """Norwegian 'bestill' should be recognized as a create action for orders."""
    plan = RuleFallbackPlanner().build_plan(
        'Bestill ordre for kunde "Firma AS" med produkt "Vare" 300',
        [],
    )
    assert plan.task_type == TaskType.CREATE_ORDER
    assert plan.steps[2].action == PlanAction.CREATE_ORDER


def test_bestilling_keyword_routes_to_order() -> None:
    """'bestilling' in ENTITY_MAP should help detect order entity."""
    plan = RuleFallbackPlanner().build_plan(
        'Opprett bestilling for kunde "Firma AS" med produkt "Vare" 300',
        [],
    )
    assert plan.task_type == TaskType.CREATE_ORDER


# ── Department creation includes departmentNumber ─────────────────────────────

def test_department_creation_includes_department_number() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Create department "Sales"',
        [],
    )
    assert plan.task_type == TaskType.CREATE_DEPARTMENT
    assert "departmentNumber" in plan.steps[0].payload
    assert plan.steps[0].payload["name"] == "Sales"


# ── Name cleaning ──────────────────────────────────────────────────────────────

def test_product_name_does_not_include_trailing_number() -> None:
    """When product name is unquoted and followed by a price, the price must not leak into the name."""
    plan = RuleFallbackPlanner().build_plan(
        'Create order for customer "Acme" with product Consulting 1500',
        [],
    )
    assert plan.task_type == TaskType.CREATE_ORDER
    product_name = plan.steps[1].payload["name"]
    assert "1500" not in product_name


def test_product_name_does_not_include_price_keyword() -> None:
    plan = RuleFallbackPlanner().build_plan(
        'Opprett ordre for kunde "Firma" med produkt Konsultering pris 1500',
        [],
    )
    assert plan.task_type == TaskType.CREATE_ORDER
    product_name = plan.steps[1].payload["name"]
    assert "pris" not in product_name
    assert "1500" not in product_name


# ── Invoice amount correctness with dates ──────────────────────────────────────

def test_invoice_product_price_not_from_date() -> None:
    """Product price must not be a date component like 15 from 2026-04-15."""
    plan = RuleFallbackPlanner().build_plan(
        'Create invoice for customer "Acme AS" with product "Consulting" 1500 on 2026-04-01 due 2026-04-15',
        [],
    )
    assert plan.task_type == TaskType.CREATE_INVOICE
    # Product price should be 1500, not 15 or any date component
    assert plan.steps[1].payload["priceExcludingVatCurrency"] == 1500.0


# ── Order with quantity doesn't corrupt price ─────────────────────────────────

def test_order_price_not_quantity() -> None:
    """When 'quantity 3' follows a price of 200, the product price should be 200."""
    plan = RuleFallbackPlanner().build_plan(
        'Create order for customer "Big Corp" with product "Widget" 200 quantity 3',
        [],
    )
    assert plan.task_type == TaskType.CREATE_ORDER
    assert plan.steps[1].payload["priceExcludingVatCurrency"] == 200.0
    assert plan.steps[2].payload["orderLines"][0]["count"] == 3


# ── Innbetaling (payment synonym) ──────────────────────────────────────────

def test_innbetaling_routes_to_payment() -> None:
    plan = RuleFallbackPlanner().build_plan(
        "Registrer innbetaling på 2000 for faktura 55",
        [],
    )
    assert plan.task_type == TaskType.CREATE_PAYMENT
    assert plan.steps[0].payload["amount"] == 2000.0

