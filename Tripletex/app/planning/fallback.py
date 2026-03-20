import re
import unicodedata
from datetime import date
from typing import Dict, List, Optional, Tuple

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


EMAIL_RE = re.compile(r"[\w.\-+]+@[\w.\-]+\.\w+")
PHONE_RE = re.compile(r"(?:\+\d{1,3}\s?)?(?:\d[\s-]?){7,15}\d")
ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
LOCAL_DATE_RE = re.compile(r"\b(\d{2})[./](\d{2})[./](\d{4})\b")
NUMBER_RE = re.compile(r"(\d+(?:[.,]\d{1,2})?)")
QUOTED_RE = re.compile(r"['\"]([^'\"]+)['\"]")
ORG_NO_RE = re.compile(r"(?:org(?:anization)?\s*(?:no|number|nr)|orgnr)[\s.:]*([0-9]{9})", re.IGNORECASE)
# Matches amounts that look monetary: number optionally followed by currency symbol/word
AMOUNT_RE = re.compile(r"(\d+(?:[.,]\d{1,2})?)\s*(?:kr|nok|eur|usd|gbp)?", re.IGNORECASE)

CREATE_WORDS = [
    "opprett",
    "registrer",
    "lag",
    "create",
    "add",
    "new",
    "ny",
    "crear",
    "criar",
    "erstellen",
    "creer",
]
UPDATE_WORDS = ["oppdater", "endre", "set", "update", "actualizar", "aktualisieren", "mettre"]
DELETE_WORDS = ["slett", "fjern", "delete", "remove", "borrar", "supprimer", "loschen"]
PAYMENT_WORDS = ["betaling", "payment", "payer", "pagamento", "pago", "zahlung"]

ENTITY_MAP = {
    "employee": ["ansatt", "employee", "empleado", "mitarbeiter", "employe"],
    "customer": ["kunde", "customer", "cliente", "client"],
    "product": ["produkt", "product", "producto", "produto"],
    "project": ["prosjekt", "project", "proyecto", "projekt", "projet"],
    "department": ["avdeling", "department", "departamento", "abteilung", "departement"],
    "invoice": ["faktura", "invoice", "factura", "rechnung", "facture"],
    "order": ["ordre", "order", "pedido", "bestellung", "commande"],
    "travelExpense": ["reiseregning", "travel expense", "expense report", "utlegg", "spesen"],
    "voucher": ["bilag", "voucher", "ledger", "journal"],
}


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _contains_any(text: str, words: List[str]) -> bool:
    return any(word in text for word in words)


def _extract_email(prompt: str) -> Optional[str]:
    match = EMAIL_RE.search(prompt)
    return match.group(0) if match else None


def _extract_phone(prompt: str) -> Optional[str]:
    match = PHONE_RE.search(prompt)
    if not match:
        return None
    return match.group(0).replace(" ", "")


def _extract_first_date(prompt: str) -> Optional[str]:
    iso = ISO_DATE_RE.search(prompt)
    if iso:
        return iso.group(1)
    local = LOCAL_DATE_RE.search(prompt)
    if local:
        return "{0}-{1}-{2}".format(local.group(3), local.group(2), local.group(1))
    return None


def _extract_amount(prompt: str) -> Optional[float]:
    matches = NUMBER_RE.findall(prompt)
    if not matches:
        return None
    return float(matches[-1].replace(",", "."))


def _extract_payment_amount(prompt: str) -> Optional[float]:
    """Extract the monetary amount from a payment prompt.

    Payment prompts usually state the amount before a reference to an invoice,
    e.g. "Registrer betaling på 1500 for faktura 42".  We want 1500, not 42.
    Strategy: find the first number that precedes any invoice/reference keyword,
    or fall back to the first number in the prompt.
    """
    normalized = _normalize(prompt)
    # Try to find a number that comes before invoice/reference keywords.
    # Double braces {{...}} in the format string produce literal {1,2} in the
    # compiled regex (needed for the quantifier) while {0} is the format slot.
    invoice_keywords = ENTITY_MAP["invoice"]
    invoice_alts = "|".join(re.escape(k) for k in invoice_keywords)
    amount_before_invoice = re.compile(
        r"(\d+(?:[.,]\d{{1,2}})?)\s*(?:kr|nok|eur|usd|gbp)?\s*(?:for\s+)?(?:{0})".format(invoice_alts),
        re.IGNORECASE,
    )
    match = amount_before_invoice.search(normalized)
    if match:
        return float(match.group(1).replace(",", "."))
    # Fall back: first number in the prompt
    matches = NUMBER_RE.findall(prompt)
    if matches:
        return float(matches[0].replace(",", "."))
    return None


def _extract_org_number(prompt: str) -> Optional[str]:
    match = ORG_NO_RE.search(prompt)
    if match:
        return match.group(1)
    return None


def _extract_number_after(prompt: str, keywords: List[str]) -> Optional[int]:
    normalized = _normalize(prompt)
    pattern = re.compile(
        r"(?:{0})(?:\s+(?:id|nr|nummer|number|no))?[\s:]*([0-9]+)".format(
            "|".join(re.escape(keyword) for keyword in keywords)
        )
    )
    match = pattern.search(normalized)
    if match:
        return int(match.group(1))
    return None


def _extract_quoted(prompt: str) -> Optional[str]:
    match = QUOTED_RE.search(prompt)
    return match.group(1).strip() if match else None


def _clean_name(value: str) -> str:
    value = re.sub(r"\(\s*org(?:anization)?\s*(?:no|number|nr)[^)]*\)", "", value, flags=re.IGNORECASE)
    for marker in (" med ", " with ", " som ", " for ", " og ", " and ", ",", "."):
        if marker in value:
            value = value.split(marker, 1)[0]
    return value.strip(" .,:;")


def _extract_person_name(prompt: str) -> Optional[str]:
    for pattern in (
        r"(?:navn|name)\s+([^\n,\.]+)",
        r"(?:ansatt|employee|empleado|mitarbeiter)(?:\s+(?:med|named|kalt|called))?\s+([^\n,\.]+)",
        r"(?:add|opprett|registrer|lag|create)\s+(?:an?\s+)?(?:ansatt|employee)\s+([^\n,\.]+)",
    ):
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            candidate = _clean_name(match.group(1))
            # Skip if the candidate looks like a keyword or is too short
            if candidate and len(candidate) > 1 and not _contains_any(
                _normalize(candidate), ["med", "with", "email", "e-post", "phone", "og", "and"]
            ):
                return candidate
    return None


def _extract_project_manager(task_prompt: str, email: Optional[str]) -> Optional[Dict[str, object]]:
    if "project manager" not in _normalize(task_prompt) and "prosjektleder" not in _normalize(task_prompt):
        return None

    manager_email = email
    if manager_email:
        return {"email": manager_email}

    manager_name = _extract_named_entity(task_prompt, ["project manager", "prosjektleder", "manager"])
    if manager_name:
        return {"displayName": manager_name}
    return None


def _extract_customer_name(task_prompt: str) -> Optional[str]:
    org_pattern = re.search(
        r"(?:customer|kunde)\s+(.+?)\s*\(\s*org(?:anization)?\s*(?:no|number|nr)",
        task_prompt,
        re.IGNORECASE,
    )
    if org_pattern:
        return _clean_name(org_pattern.group(1))
    return _extract_named_entity(task_prompt, ENTITY_MAP["customer"])


def _extract_named_entity(prompt: str, keywords: List[str]) -> Optional[str]:
    keyword_pattern = "|".join(re.escape(keyword) for keyword in keywords)
    quoted = re.search(r"(?:{0})[^\n\"']*['\"]([^'\"]+)['\"]".format(keyword_pattern), prompt, re.IGNORECASE)
    if quoted:
        return _clean_name(quoted.group(1))

    plain = re.search(
        r"(?:{0})(?:\s+(?:med|named|name|kalt|called|for))?\s+([^\n,\.]+)".format(keyword_pattern),
        prompt,
        re.IGNORECASE,
    )
    if plain:
        return _clean_name(plain.group(1))
    return None


def _split_name(name: Optional[str], email: Optional[str]) -> Tuple[str, str]:
    if name:
        parts = name.split()
        if len(parts) == 1:
            return parts[0], "Unknown"
        return parts[0], " ".join(parts[1:])
    if email:
        stem = email.split("@", 1)[0].replace(".", " ").replace("_", " ").replace("-", " ")
        bits = [piece.capitalize() for piece in stem.split() if piece]
        if len(bits) >= 2:
            return bits[0], " ".join(bits[1:])
        if bits:
            return bits[0], "Unknown"
    return "Unknown", "Unknown"


def _entity_from_prompt(normalized_prompt: str) -> Optional[str]:
    if _contains_any(normalized_prompt, PAYMENT_WORDS):
        return "payment"

    # Find the position of the first action verb so we can anchor entity search
    action_pos = 0
    all_action_words = CREATE_WORDS + UPDATE_WORDS + DELETE_WORDS
    for word in all_action_words:
        idx = normalized_prompt.find(word)
        if idx != -1:
            action_pos = idx
            break

    # Return the entity whose keyword appears earliest in the prompt after
    # the action verb.  This handles "create employee John for project X"
    # correctly (employee comes before project).
    best_pos = len(normalized_prompt) + 1
    best_entity: Optional[str] = None
    for entity, keywords in ENTITY_MAP.items():
        for kw in keywords:
            idx = normalized_prompt.find(kw, action_pos)
            if idx != -1 and idx < best_pos:
                best_pos = idx
                best_entity = entity

    if best_entity:
        return best_entity

    # Fallback: fixed priority when no action verb found
    fallback_priority = [
        "project",
        "invoice",
        "order",
        "travelExpense",
        "voucher",
        "employee",
        "product",
        "department",
        "customer",
    ]
    for entity in fallback_priority:
        if _contains_any(normalized_prompt, ENTITY_MAP[entity]):
            return entity
    return None


def _step(
    step_id: str,
    action: PlanAction,
    resource: ResourceType,
    *,
    lookup: Optional[Dict[str, object]] = None,
    payload: Optional[Dict[str, object]] = None,
    depends_on: Optional[List[str]] = None,
    verify: bool = False,
) -> PlanStep:
    return PlanStep(
        id=step_id,
        action=action,
        resource=resource,
        lookup=lookup or {},
        payload=payload or {},
        depends_on=depends_on or [],
        verify=verify,
    )


class RuleFallbackPlanner:
    """Deterministic backup planner when the LLM path is unavailable."""

    def build_plan(self, prompt: str, attachments: List[AttachmentEnvelope]) -> TaskPlan:
        normalized = _normalize(prompt)
        entity = _entity_from_prompt(normalized)
        attachment_summary = summarize_attachments(attachments)
        task_prompt = prompt if not attachment_summary else "{0}\n\n{1}".format(prompt, attachment_summary)
        today = date.today().isoformat()
        email = _extract_email(task_prompt)
        phone = _extract_phone(task_prompt)
        observed_date = _extract_first_date(task_prompt) or today
        amount = _extract_amount(task_prompt)
        org_number = _extract_org_number(task_prompt)

        # ── EMPLOYEE ────────────────────────────────────────────────────────
        if entity == "employee" and _contains_any(normalized, DELETE_WORDS):
            full_name = _extract_person_name(task_prompt)
            first_name, last_name = _split_name(full_name, email)
            lookup: Dict[str, object] = {"firstName": first_name, "lastName": last_name}
            if email:
                lookup["email"] = email
            return TaskPlan(
                task_type=TaskType.DELETE_EMPLOYEE,
                summary="Delete employee",
                confidence=0.66,
                steps=[
                    _step(
                        "employee_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.EMPLOYEE,
                        lookup=lookup,
                    )
                ],
            )

        if entity == "employee" and _contains_any(normalized, UPDATE_WORDS):
            full_name = _extract_person_name(task_prompt)
            first_name, last_name = _split_name(full_name, email)
            payload: Dict[str, object] = {}
            if email:
                payload["email"] = email
            if phone:
                payload["mobilePhoneNumber"] = phone
            return TaskPlan(
                task_type=TaskType.UPDATE_EMPLOYEE,
                summary="Update employee",
                confidence=0.68,
                verification_mode=VerificationMode.MINIMAL,
                steps=[
                    _step(
                        "employee_update",
                        PlanAction.UPDATE_ENTITY,
                        ResourceType.EMPLOYEE,
                        lookup={"firstName": first_name, "lastName": last_name},
                        payload=payload,
                    )
                ],
            )

        if entity == "employee":
            full_name = _extract_person_name(task_prompt)
            first_name, last_name = _split_name(full_name, email)
            payload = {"firstName": first_name, "lastName": last_name}
            if email:
                payload["email"] = email
            if phone:
                payload["mobilePhoneNumber"] = phone
            return TaskPlan(
                task_type=TaskType.CREATE_EMPLOYEE,
                summary="Create employee",
                confidence=0.68,
                verification_mode=VerificationMode.MINIMAL,
                steps=[
                    _step(
                        "employee_create",
                        PlanAction.CREATE_ENTITY,
                        ResourceType.EMPLOYEE,
                        payload=payload,
                    )
                ],
            )

        # ── CUSTOMER ─────────────────────────────────────────────────────────
        if entity == "customer" and _contains_any(normalized, DELETE_WORDS):
            name = _extract_customer_name(task_prompt) or _extract_quoted(task_prompt) or "Unknown Customer"
            lookup = {"name": name}
            if org_number:
                lookup["organizationNumber"] = org_number
            return TaskPlan(
                task_type=TaskType.DELETE_CUSTOMER,
                summary="Delete customer",
                confidence=0.64,
                steps=[
                    _step(
                        "customer_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.CUSTOMER,
                        lookup=lookup,
                    )
                ],
            )

        if entity == "customer" and _contains_any(normalized, UPDATE_WORDS):
            name = _extract_customer_name(task_prompt) or _extract_quoted(task_prompt) or "Unknown Customer"
            lookup = {"name": name}
            if org_number:
                lookup["organizationNumber"] = org_number
            payload = {}
            if email:
                payload["email"] = email
            if phone:
                payload["phoneNumber"] = phone
            return TaskPlan(
                task_type=TaskType.UPDATE_CUSTOMER,
                summary="Update customer",
                confidence=0.66,
                steps=[
                    _step(
                        "customer_update",
                        PlanAction.UPDATE_ENTITY,
                        ResourceType.CUSTOMER,
                        lookup=lookup,
                        payload=payload,
                    )
                ],
            )

        if entity == "customer":
            name = _extract_customer_name(task_prompt) or _extract_quoted(task_prompt) or "Unknown Customer"
            payload = {"name": name, "isCustomer": True}
            if email:
                payload["email"] = email
            if phone:
                payload["phoneNumber"] = phone
            if org_number:
                payload["organizationNumber"] = org_number
            return TaskPlan(
                task_type=TaskType.CREATE_CUSTOMER,
                summary="Create customer",
                confidence=0.66,
                steps=[
                    _step(
                        "customer_create",
                        PlanAction.CREATE_ENTITY,
                        ResourceType.CUSTOMER,
                        payload=payload,
                    )
                ],
            )

        # ── PRODUCT ──────────────────────────────────────────────────────────
        if entity == "product" and _contains_any(normalized, UPDATE_WORDS):
            name = _extract_named_entity(task_prompt, ENTITY_MAP["product"]) or _extract_quoted(task_prompt) or "Unknown Product"
            lookup = {"name": name}
            payload = {}
            if amount is not None:
                payload["priceExcludingVatCurrency"] = amount
            if not payload:
                payload["name"] = name
            return TaskPlan(
                task_type=TaskType.UPDATE_PRODUCT,
                summary="Update product",
                confidence=0.62,
                steps=[
                    _step(
                        "product_update",
                        PlanAction.UPDATE_ENTITY,
                        ResourceType.PRODUCT,
                        lookup=lookup,
                        payload=payload,
                    )
                ],
            )

        if entity == "product":
            name = _extract_named_entity(task_prompt, ENTITY_MAP["product"]) or _extract_quoted(task_prompt) or "Unknown Product"
            payload = {"name": name}
            if amount is not None:
                payload["priceExcludingVatCurrency"] = amount
            return TaskPlan(
                task_type=TaskType.CREATE_PRODUCT,
                summary="Create product",
                confidence=0.64,
                steps=[
                    _step(
                        "product_create",
                        PlanAction.CREATE_ENTITY,
                        ResourceType.PRODUCT,
                        payload=payload,
                    )
                ],
            )

        # ── PROJECT ──────────────────────────────────────────────────────────
        if entity == "project" and _contains_any(normalized, DELETE_WORDS):
            project_name = _extract_named_entity(task_prompt, ENTITY_MAP["project"]) or _extract_quoted(task_prompt)
            project_id = _extract_number_after(task_prompt, ENTITY_MAP["project"])
            if project_id:
                lookup = {"id": project_id}
            elif project_name:
                lookup = {"name": project_name}
            else:
                lookup = {}
            return TaskPlan(
                task_type=TaskType.DELETE_PROJECT,
                summary="Delete project",
                confidence=0.63,
                steps=[
                    _step(
                        "project_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.PROJECT,
                        lookup=lookup,
                    )
                ],
            )

        if entity == "project" and _contains_any(normalized, UPDATE_WORDS):
            project_name = _extract_named_entity(task_prompt, ENTITY_MAP["project"]) or _extract_quoted(task_prompt) or "Unknown Project"
            lookup = {"name": project_name}
            payload = {}
            if observed_date != today:
                payload["startDate"] = observed_date
            project_manager = _extract_project_manager(task_prompt, email)
            if project_manager:
                payload["projectManager"] = project_manager
            if not payload:
                payload["name"] = project_name
            return TaskPlan(
                task_type=TaskType.UPDATE_PROJECT,
                summary="Update project",
                confidence=0.62,
                steps=[
                    _step(
                        "project_update",
                        PlanAction.UPDATE_ENTITY,
                        ResourceType.PROJECT,
                        lookup=lookup,
                        payload=payload,
                    )
                ],
            )

        if entity == "project":
            project_name = _extract_named_entity(task_prompt, ENTITY_MAP["project"]) or _extract_quoted(task_prompt) or "Unknown Project"
            customer_name = _extract_customer_name(task_prompt)
            customer_lookup: Dict[str, object] = {}
            customer_payload: Dict[str, object] = {"isCustomer": True}
            if customer_name:
                customer_lookup["name"] = customer_name
                customer_payload["name"] = customer_name
            if org_number:
                customer_lookup["organizationNumber"] = org_number
                customer_payload["organizationNumber"] = org_number
            steps = []
            if customer_lookup:
                steps.append(
                    _step(
                        "customer_main",
                        PlanAction.ENSURE_ENTITY,
                        ResourceType.CUSTOMER,
                        lookup=customer_lookup,
                        payload=customer_payload,
                    )
                )
            payload = {"name": project_name, "startDate": observed_date}
            if customer_lookup:
                payload["customer"] = {"id": "ref:customer_main"}
            project_manager = _extract_project_manager(task_prompt, email)
            if project_manager:
                payload["projectManager"] = project_manager
            steps.append(
                _step(
                    "project_create",
                    PlanAction.CREATE_ENTITY,
                    ResourceType.PROJECT,
                    payload=payload,
                    depends_on=["customer_main"] if customer_lookup else [],
                )
            )
            return TaskPlan(
                task_type=TaskType.CREATE_PROJECT,
                summary="Create project",
                confidence=0.67,
                steps=steps,
            )

        # ── DEPARTMENT ────────────────────────────────────────────────────────
        if entity == "department" and _contains_any(normalized, UPDATE_WORDS):
            name = _extract_named_entity(task_prompt, ENTITY_MAP["department"]) or _extract_quoted(task_prompt) or "Unknown Department"
            lookup = {"name": name}
            payload = {}
            if "accounting" in normalized or "regnskap" in normalized:
                payload["hasAccounting"] = True
            if not payload:
                payload["name"] = name
            return TaskPlan(
                task_type=TaskType.UPDATE_DEPARTMENT,
                summary="Update department",
                confidence=0.62,
                steps=[
                    _step(
                        "department_update",
                        PlanAction.UPDATE_ENTITY,
                        ResourceType.DEPARTMENT,
                        lookup=lookup,
                        payload=payload,
                    )
                ],
            )

        if entity == "department":
            name = _extract_named_entity(task_prompt, ENTITY_MAP["department"]) or _extract_quoted(task_prompt) or "Unknown Department"
            payload = {"name": name}
            if "accounting" in normalized or "regnskap" in normalized:
                payload["hasAccounting"] = True
            return TaskPlan(
                task_type=TaskType.CREATE_DEPARTMENT,
                summary="Create department",
                confidence=0.64,
                steps=[
                    _step(
                        "department_create",
                        PlanAction.CREATE_ENTITY,
                        ResourceType.DEPARTMENT,
                        payload=payload,
                    )
                ],
            )

        # ── TRAVEL EXPENSE ───────────────────────────────────────────────────
        if entity == "travelExpense" and _contains_any(normalized, DELETE_WORDS):
            expense_id = _extract_number_after(task_prompt, ENTITY_MAP["travelExpense"]) or int(amount or 0)
            return TaskPlan(
                task_type=TaskType.DELETE_TRAVEL_EXPENSE,
                summary="Delete travel expense",
                confidence=0.63,
                steps=[
                    _step(
                        "travel_expense_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.TRAVEL_EXPENSE,
                        lookup={"id": expense_id} if expense_id else {},
                    )
                ],
            )

        if entity == "travelExpense" and _contains_any(normalized, UPDATE_WORDS):
            expense_id = _extract_number_after(task_prompt, ENTITY_MAP["travelExpense"])
            payload = {"expenseDate": observed_date}
            if amount is not None:
                payload["amount"] = amount
            return TaskPlan(
                task_type=TaskType.UPDATE_TRAVEL_EXPENSE,
                summary="Update travel expense",
                confidence=0.62,
                steps=[
                    _step(
                        "travel_expense_update",
                        PlanAction.UPDATE_ENTITY,
                        ResourceType.TRAVEL_EXPENSE,
                        lookup={"id": expense_id} if expense_id else {},
                        payload=payload,
                    )
                ],
            )

        if entity == "travelExpense":
            payload = {"expenseDate": observed_date}
            if amount is not None:
                payload["amount"] = amount
            return TaskPlan(
                task_type=TaskType.CREATE_TRAVEL_EXPENSE,
                summary="Create travel expense",
                confidence=0.62,
                steps=[
                    _step(
                        "travel_expense_create",
                        PlanAction.CREATE_ENTITY,
                        ResourceType.TRAVEL_EXPENSE,
                        payload=payload,
                    )
                ],
            )

        # ── VOUCHER ──────────────────────────────────────────────────────────
        if entity == "voucher" and _contains_any(normalized, DELETE_WORDS):
            voucher_id = _extract_number_after(task_prompt, ENTITY_MAP["voucher"]) or int(amount or 0)
            return TaskPlan(
                task_type=TaskType.DELETE_VOUCHER,
                summary="Delete voucher",
                confidence=0.60,
                steps=[
                    _step(
                        "voucher_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.VOUCHER,
                        lookup={"id": voucher_id} if voucher_id else {},
                    )
                ],
            )

        # ── PAYMENT ──────────────────────────────────────────────────────────
        if entity == "payment":
            payment_amount = _extract_payment_amount(task_prompt)
            payload = {"description": "Payment", "voucherDate": observed_date}
            if payment_amount is not None:
                payload["amount"] = payment_amount
            invoice_number = _extract_number_after(task_prompt, ENTITY_MAP["invoice"])
            if invoice_number is not None:
                payload["invoiceNumber"] = invoice_number
            return TaskPlan(
                task_type=TaskType.CREATE_PAYMENT,
                summary="Create payment voucher",
                confidence=0.58,
                steps=[
                    _step(
                        "payment_voucher",
                        PlanAction.CREATE_VOUCHER,
                        ResourceType.VOUCHER,
                        payload=payload,
                    )
                ],
                notes=["Fallback planner mapped payment intent to a voucher workflow."],
            )

        # ── ORDER / INVOICE ───────────────────────────────────────────────────
        if entity == "invoice" and _contains_any(normalized, DELETE_WORDS):
            invoice_id = _extract_number_after(task_prompt, ENTITY_MAP["invoice"]) or int(amount or 0)
            return TaskPlan(
                task_type=TaskType.DELETE_INVOICE,
                summary="Delete invoice",
                confidence=0.63,
                steps=[
                    _step(
                        "invoice_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.INVOICE,
                        lookup={"id": invoice_id} if invoice_id else {},
                    )
                ],
            )

        if entity == "order" and _contains_any(normalized, DELETE_WORDS):
            order_id = _extract_number_after(task_prompt, ENTITY_MAP["order"]) or int(amount or 0)
            return TaskPlan(
                task_type=TaskType.DELETE_ORDER,
                summary="Delete order",
                confidence=0.63,
                steps=[
                    _step(
                        "order_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.ORDER,
                        lookup={"id": order_id} if order_id else {},
                    )
                ],
            )

        if entity in {"order", "invoice"}:
            customer_name = _extract_named_entity(task_prompt, ENTITY_MAP["customer"]) or "Unknown Customer"
            product_name = _extract_named_entity(task_prompt, ENTITY_MAP["product"]) or "Generic Product"
            steps = [
                _step(
                    "customer_main",
                    PlanAction.ENSURE_ENTITY,
                    ResourceType.CUSTOMER,
                    lookup={"name": customer_name},
                    payload={"name": customer_name, "isCustomer": True},
                ),
                _step(
                    "product_main",
                    PlanAction.ENSURE_ENTITY,
                    ResourceType.PRODUCT,
                    lookup={"name": product_name},
                    payload={
                        "name": product_name,
                        "priceExcludingVatCurrency": amount if amount is not None else 0.0,
                    },
                ),
                _step(
                    "order_main",
                    PlanAction.CREATE_ORDER,
                    ResourceType.ORDER,
                    payload={
                        "customer": {"id": "ref:customer_main"},
                        "orderDate": observed_date,
                        "deliveryDate": observed_date,
                        "orderLines": [{"product": {"id": "ref:product_main"}, "count": 1}],
                    },
                    depends_on=["customer_main", "product_main"],
                ),
            ]
            if entity == "invoice":
                steps.append(
                    _step(
                        "invoice_main",
                        PlanAction.CREATE_INVOICE,
                        ResourceType.INVOICE,
                        payload={
                            "customer": {"id": "ref:customer_main"},
                            "orders": [{"id": "ref:order_main"}],
                            "invoiceDate": observed_date,
                            "invoiceDueDate": observed_date,
                        },
                        depends_on=["customer_main", "order_main"],
                    )
                )
                task_type = TaskType.CREATE_INVOICE
                summary = "Create invoice with linked order"
            else:
                task_type = TaskType.CREATE_ORDER
                summary = "Create order"
            return TaskPlan(
                task_type=task_type,
                summary=summary,
                confidence=0.70,
                verification_mode=VerificationMode.MINIMAL,
                steps=steps,
            )

        return TaskPlan(
            task_type=TaskType.UNSUPPORTED,
            summary="Unsupported task",
            confidence=0.0,
            verification_mode=VerificationMode.NONE,
            notes=["Fallback planner could not map the prompt to a supported workflow."],
        )
