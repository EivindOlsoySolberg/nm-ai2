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

ROLE_MAP = {
    "kontoadministrator": 1,
    "account administrator": 1,
    "account manager": 1,
}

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
DELETE_WORDS = ["slett", "fjern", "delete", "remove", "borrar", "supprimer", "loschen", "losch"]
PAYMENT_WORDS = ["betaling", "payment", "payer", "pagamento", "pago", "zahlung", "innbetaling"]

ENTITY_MAP = {
    "employee": ["ansatt", "tilsett", "employee", "empleado", "mitarbeiter", "employe"],
    "customer": ["kunde", "customer", "cliente", "client"],
    "product": ["produkt", "product", "producto", "produto"],
    "project": ["prosjekt", "project", "proyecto", "projekt", "projet"],
    "department": ["avdeling", "department", "departamento", "abteilung", "departement"],
    "invoice": ["faktura", "invoice", "factura", "rechnung", "facture"],
    "order": ["ordre", "bestilling", "order", "pedido", "bestellung", "commande"],
    "travelExpense": ["reiseregning", "travel expense", "expense report", "utlegg", "spesen", "reisekostnad"],
    "voucher": ["bilag", "voucher", "ledger", "journal"],
}


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _contains_any(text: str, words: List[str]) -> bool:
    if not words:
        return False
    combined = re.compile(
        r"(?:^|\W)(?:" + "|".join(re.escape(w) for w in words) + r")(?:\W|$)"
    )
    return bool(combined.search(text))


def _extract_email(prompt: str) -> Optional[str]:
    match = EMAIL_RE.search(prompt)
    return match.group(0) if match else None


def _extract_phone(prompt: str) -> Optional[str]:
    match = PHONE_RE.search(prompt)
    if not match:
        return None
    return match.group(0).replace(" ", "")


def _extract_first_date(prompt: str) -> Optional[str]:
    dates = _extract_dates(prompt)
    if dates:
        return dates[0]
    return None


def _extract_dates(prompt: str) -> List[str]:
    values: List[str] = []
    for iso in ISO_DATE_RE.finditer(prompt):
        values.append(iso.group(1))
    for local in LOCAL_DATE_RE.finditer(prompt):
        values.append("{0}-{1}-{2}".format(local.group(3), local.group(2), local.group(1)))
    return values


def _extract_amount(prompt: str) -> Optional[float]:
    # Strip ISO dates (e.g. 2026-04-01) and local dates (01.04.2026) so their
    # numeric components are never mistaken for monetary amounts.
    cleaned = ISO_DATE_RE.sub("", prompt)
    cleaned = LOCAL_DATE_RE.sub("", cleaned)
    # Strip organisation-number patterns so 9-digit org numbers are ignored.
    cleaned = ORG_NO_RE.sub("", cleaned)
    # Strip quantity/count expressions so "quantity 3" doesn't override price.
    cleaned = re.sub(
        r"(?:count|quantity|antall|mengde|anzahl|x)\s*[:=]?\s*\d+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    matches = NUMBER_RE.findall(cleaned)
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


def _extract_quantity(prompt: str, product_name: Optional[str]) -> int:
    if product_name:
        quoted_product = re.escape(product_name)
        patterns = (
            r"(\d+)\s+(?:x\s+)?{0}\b".format(quoted_product),
            r"{0}\s+x?\s*(\d+)\b".format(quoted_product),
        )
        for pattern in patterns:
            match = re.search(pattern, prompt, re.IGNORECASE)
            if match:
                return max(1, int(match.group(1)))

    generic_patterns = (
        r"(?:count|quantity|antall)\s*[:=]?\s*(\d+)",
        r"\bx\s*(\d+)\b",
    )
    for pattern in generic_patterns:
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            return max(1, int(match.group(1)))
    return 1


def _extract_employee_user_type(normalized_prompt: str) -> Optional[int]:
    for phrase, user_type in ROLE_MAP.items():
        if phrase in normalized_prompt:
            return user_type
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
    normalized = _normalize(task_prompt)
    pm_keywords = ["project manager", "prosjektleder"]
    pm_pos: Optional[int] = None
    for kw in pm_keywords:
        idx = normalized.find(kw)
        if idx != -1:
            pm_pos = idx
            break

    if pm_pos is None:
        return None

    # Pick the first email that appears AFTER the PM keyword so a customer
    # email earlier in the prompt is not mistaken for the PM email.
    for match in EMAIL_RE.finditer(task_prompt):
        if match.start() > pm_pos:
            return {"email": match.group(0)}

    if email:
        return {"email": email}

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

    # Find the earliest action verb in the prompt so we can anchor entity search
    action_pos = 0
    earliest_action_pos: Optional[int] = None
    all_action_words = CREATE_WORDS + UPDATE_WORDS + DELETE_WORDS
    for word in all_action_words:
        idx = normalized_prompt.find(word)
        if idx != -1 and (earliest_action_pos is None or idx < earliest_action_pos):
            earliest_action_pos = idx
    if earliest_action_pos is not None:
        action_pos = earliest_action_pos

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

        supported_delete_entities = {"travelExpense", "voucher"}
        supported_update_entities = {"employee", "customer", "travelExpense"}

        if _contains_any(normalized, DELETE_WORDS) and entity not in supported_delete_entities:
            return TaskPlan(
                task_type=TaskType.UNSUPPORTED,
                summary="Unsupported task",
                confidence=0.0,
                verification_mode=VerificationMode.NONE,
                notes=["Fallback planner does not support delete for this Tripletex resource."],
            )

        if _contains_any(normalized, UPDATE_WORDS) and entity not in supported_update_entities:
            return TaskPlan(
                task_type=TaskType.UNSUPPORTED,
                summary="Unsupported task",
                confidence=0.0,
                verification_mode=VerificationMode.NONE,
                notes=["Fallback planner does not support update for this Tripletex resource."],
            )

        # ── EMPLOYEE ────────────────────────────────────────────────────────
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
            user_type = _extract_employee_user_type(normalized)
            if user_type is not None:
                payload["userType"] = user_type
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
        if entity in {"order", "invoice"}:
            customer_name = _extract_named_entity(task_prompt, ENTITY_MAP["customer"]) or "Unknown Customer"
            product_name = _extract_named_entity(task_prompt, ENTITY_MAP["product"]) or "Generic Product"
            quantity = _extract_quantity(task_prompt, product_name)
            dates = _extract_dates(task_prompt)
            order_date = dates[0] if dates else observed_date
            invoice_due_date = dates[1] if len(dates) > 1 else observed_date
            steps = [
                _step(
                    "customer_main",
                    PlanAction.ENSURE_ENTITY,
                    ResourceType.CUSTOMER,
                    lookup={
                        **({"name": customer_name} if customer_name else {}),
                        **({"organizationNumber": org_number} if org_number else {}),
                    },
                    payload={
                        "name": customer_name,
                        "isCustomer": True,
                        **({"organizationNumber": org_number} if org_number else {}),
                    },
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
                        "orderDate": order_date,
                        "deliveryDate": order_date,
                        "orderLines": [{"product": {"id": "ref:product_main"}, "count": quantity}],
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
                            "invoiceDate": order_date,
                            "invoiceDueDate": invoice_due_date,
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
