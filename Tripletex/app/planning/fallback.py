import re
import unicodedata
from datetime import date, timedelta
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
    "skapa",
    "opret",
    "maak",
]
UPDATE_WORDS = ["oppdater", "endre", "set", "update", "actualizar", "aktualisieren", "mettre", "uppdatera", "opdater"]
DELETE_WORDS = ["slett", "fjern", "delete", "remove", "borrar", "supprimer", "loschen", "ta bort", "slet", "verwijder"]
PAYMENT_WORDS = ["betaling", "payment", "payer", "pagamento", "pago", "zahlung", "betalning", "betaling"]

ENTITY_MAP = {
    "employee": ["ansatt", "employee", "empleado", "mitarbeiter", "angestellte", "employe", "medarbeider", "ansatte"],
    "customer": ["kunde", "customer", "cliente", "client", "kund", "klient"],
    "product": ["produkt", "product", "producto", "produto", "artikel", "vare"],
    "project": ["prosjekt", "project", "proyecto", "projekt", "projet", "proyek"],
    "department": ["avdeling", "department", "departamento", "abteilung", "departement", "afdeling"],
    "invoice": ["faktura", "invoice", "factura", "rechnung", "facture", "fatura", "fakturera"],
    "order": ["ordre", "order", "pedido", "bestellung", "commande", "bestilling", "ordine"],
    "travelExpense": ["reiseregning", "travel expense", "expense report", "utlegg", "spesen", "reisekostnader", "reseersattning"],
    "voucher": ["bilag", "voucher", "ledger", "journal", "postering", "kontering"],
}


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _contains_any(text: str, words: List[str]) -> bool:
    return any(word in text for word in words)


CORRECTION_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in [
        "korriger",
        "rettelse",
        "korreksjon",
        "correct",
        "correction",
        "corregir",
        "korrigera",
        "storno",
        "reverser",
        "reverse",
        "kreditnota",
        "credit note",
        "annuller",
        "cancel",
        "feil",
        "error",
    ]) + r")\b"
)


def _contains_any_word(text: str, words: List[str]) -> bool:
    """Word-boundary aware matching to avoid substring false positives."""
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b")
    return bool(pattern.search(text))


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
    for marker in (" med ", " with ", " som ", " for ", " og ", " and ", ",", "."):
        if marker in value:
            value = value.split(marker, 1)[0]
    return value.strip(" .,:;")


def _extract_person_name(prompt: str) -> Optional[str]:
    for pattern in (
        r"(?:navn|name)\s+([^\n,\.]+)",
        r"(?:ansatt|employee|empleado|mitarbeiter)(?:\s+(?:med|named|kalt|called))?\s+([^\n,\.]+)",
    ):
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            return _clean_name(match.group(1))
    return None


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
    if CORRECTION_RE.search(normalized_prompt):
        return "correction"

    if _contains_any(normalized_prompt, PAYMENT_WORDS):
        return "payment"

    priority = [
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
    for entity in priority:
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

        if entity == "customer" and _contains_any(normalized, UPDATE_WORDS):
            name = _extract_named_entity(task_prompt, ENTITY_MAP["customer"]) or _extract_quoted(task_prompt) or "Unknown Customer"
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
                        lookup={"name": name},
                        payload=payload,
                    )
                ],
            )

        if entity == "customer":
            name = _extract_named_entity(task_prompt, ENTITY_MAP["customer"]) or _extract_quoted(task_prompt) or "Unknown Customer"
            payload = {"name": name, "isCustomer": True}
            if email:
                payload["email"] = email
            if phone:
                payload["phoneNumber"] = phone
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

        if entity == "project":
            project_name = _extract_named_entity(task_prompt, ENTITY_MAP["project"]) or _extract_quoted(task_prompt) or "Unknown Project"
            customer_name = _extract_named_entity(task_prompt, ENTITY_MAP["customer"])
            steps = []
            if customer_name:
                steps.append(
                    _step(
                        "customer_main",
                        PlanAction.CREATE_ENTITY,
                        ResourceType.CUSTOMER,
                        payload={"name": customer_name, "isCustomer": True},
                    )
                )
            payload = {"name": project_name, "startDate": observed_date}
            if customer_name:
                payload["customer"] = {"id": "ref:customer_main"}
            steps.append(
                _step(
                    "project_create",
                    PlanAction.CREATE_ENTITY,
                    ResourceType.PROJECT,
                    payload=payload,
                    depends_on=["customer_main"] if customer_name else [],
                )
            )
            return TaskPlan(
                task_type=TaskType.CREATE_PROJECT,
                summary="Create project",
                confidence=0.67,
                steps=steps,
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

        if entity == "travelExpense" and _contains_any(normalized, DELETE_WORDS):
            expense_id = _extract_number_after(task_prompt, ENTITY_MAP["travelExpense"])
            return TaskPlan(
                task_type=TaskType.DELETE_TRAVEL_EXPENSE,
                summary="Delete travel expense",
                confidence=0.63,
                steps=[
                    _step(
                        "travel_expense_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.TRAVEL_EXPENSE,
                        lookup={"id": expense_id} if expense_id is not None else {},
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

        if entity == "voucher" and _contains_any(normalized, DELETE_WORDS):
            voucher_id = _extract_number_after(task_prompt, ENTITY_MAP["voucher"])
            return TaskPlan(
                task_type=TaskType.DELETE_VOUCHER,
                summary="Delete voucher",
                confidence=0.60,
                steps=[
                    _step(
                        "voucher_delete",
                        PlanAction.DELETE_ENTITY,
                        ResourceType.VOUCHER,
                        lookup={"id": voucher_id} if voucher_id is not None else {},
                    )
                ],
            )

        if entity == "payment":
            payload: Dict[str, object] = {"description": "Payment", "voucherDate": observed_date}
            if amount is not None:
                payload["amount"] = amount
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

        if entity in {"order", "invoice"}:
            customer_name = _extract_named_entity(task_prompt, ENTITY_MAP["customer"]) or "Unknown Customer"
            product_name = _extract_named_entity(task_prompt, ENTITY_MAP["product"]) or "Generic Product"
            due_date = (date.today() + timedelta(days=30)).isoformat()
            steps = [
                _step(
                    "customer_main",
                    PlanAction.CREATE_ENTITY,
                    ResourceType.CUSTOMER,
                    payload={"name": customer_name, "isCustomer": True},
                ),
                _step(
                    "product_main",
                    PlanAction.CREATE_ENTITY,
                    ResourceType.PRODUCT,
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
                            "invoiceDueDate": due_date,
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

        if entity == "correction":
            # Determine what is being corrected and route accordingly
            sub_entity = None
            for candidate in ["invoice", "voucher", "employee", "customer", "order"]:
                if _contains_any(normalized, ENTITY_MAP.get(candidate, [])):
                    sub_entity = candidate
                    break

            if sub_entity == "invoice":
                invoice_id = _extract_number_after(task_prompt, ENTITY_MAP["invoice"])
                payload: Dict[str, object] = {"description": "Correction", "voucherDate": observed_date}
                if amount is not None:
                    payload["amount"] = amount
                if invoice_id is not None:
                    payload["invoiceNumber"] = invoice_id
                return TaskPlan(
                    task_type=TaskType.CORRECTIONS,
                    summary="Correct invoice via credit voucher",
                    confidence=0.60,
                    steps=[
                        _step(
                            "correction_voucher",
                            PlanAction.CREATE_VOUCHER,
                            ResourceType.VOUCHER,
                            payload=payload,
                        )
                    ],
                    notes=["Fallback planner mapped correction intent to a credit voucher workflow."],
                )

            if sub_entity == "voucher":
                voucher_id = _extract_number_after(task_prompt, ENTITY_MAP["voucher"])
                return TaskPlan(
                    task_type=TaskType.CORRECTIONS,
                    summary="Delete incorrect voucher",
                    confidence=0.58,
                    steps=[
                        _step(
                            "voucher_delete",
                            PlanAction.DELETE_ENTITY,
                            ResourceType.VOUCHER,
                            lookup={"id": voucher_id} if voucher_id is not None else {},
                        )
                    ],
                    notes=["Fallback planner mapped correction intent to voucher deletion."],
                )

            if sub_entity in {"employee", "customer"}:
                resource = ResourceType.EMPLOYEE if sub_entity == "employee" else ResourceType.CUSTOMER
                full_name = _extract_person_name(task_prompt) if sub_entity == "employee" else None
                name = full_name or _extract_named_entity(task_prompt, ENTITY_MAP.get(sub_entity, [])) or _extract_quoted(task_prompt) or "Unknown"
                update_payload: Dict[str, object] = {}
                if email:
                    update_payload["email"] = email
                if phone:
                    key = "mobilePhoneNumber" if sub_entity == "employee" else "phoneNumber"
                    update_payload[key] = phone
                if sub_entity == "employee":
                    first_name, last_name = _split_name(name, email)
                    lookup: Dict[str, object] = {"firstName": first_name, "lastName": last_name}
                else:
                    lookup = {"name": name}
                if not update_payload:
                    update_payload = {"name": name}
                return TaskPlan(
                    task_type=TaskType.CORRECTIONS,
                    summary="Correct {0} record".format(sub_entity),
                    confidence=0.60,
                    steps=[
                        _step(
                            "correction_update",
                            PlanAction.UPDATE_ENTITY,
                            resource,
                            lookup=lookup,
                            payload=update_payload,
                        )
                    ],
                )

            # Generic correction: create a reversal voucher
            payload = {"description": "Correction entry", "voucherDate": observed_date}
            if amount is not None:
                payload["amount"] = amount
            return TaskPlan(
                task_type=TaskType.CORRECTIONS,
                summary="Generic correction voucher",
                confidence=0.50,
                steps=[
                    _step(
                        "correction_voucher",
                        PlanAction.CREATE_VOUCHER,
                        ResourceType.VOUCHER,
                        payload=payload,
                    )
                ],
                notes=["Fallback planner used generic voucher for unspecified correction."],
            )

        return TaskPlan(
            task_type=TaskType.UNSUPPORTED,
            summary="Unsupported task",
            confidence=0.0,
            verification_mode=VerificationMode.NONE,
            notes=["Fallback planner could not map the prompt to a supported workflow."],
        )
