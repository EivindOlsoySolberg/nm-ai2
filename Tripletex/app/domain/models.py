from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class TaskType(str, Enum):
    CREATE_EMPLOYEE = "create_employee"
    UPDATE_EMPLOYEE = "update_employee"
    DELETE_EMPLOYEE = "delete_employee"
    CREATE_CUSTOMER = "create_customer"
    UPDATE_CUSTOMER = "update_customer"
    DELETE_CUSTOMER = "delete_customer"
    CREATE_PRODUCT = "create_product"
    UPDATE_PRODUCT = "update_product"
    CREATE_PROJECT = "create_project"
    UPDATE_PROJECT = "update_project"
    DELETE_PROJECT = "delete_project"
    CREATE_DEPARTMENT = "create_department"
    UPDATE_DEPARTMENT = "update_department"
    CREATE_ORDER = "create_order"
    DELETE_ORDER = "delete_order"
    CREATE_INVOICE = "create_invoice"
    DELETE_INVOICE = "delete_invoice"
    CREATE_PAYMENT = "create_payment"
    CREATE_TRAVEL_EXPENSE = "create_travel_expense"
    UPDATE_TRAVEL_EXPENSE = "update_travel_expense"
    DELETE_TRAVEL_EXPENSE = "delete_travel_expense"
    DELETE_VOUCHER = "delete_voucher"
    UNSUPPORTED = "unsupported"


class ResourceType(str, Enum):
    EMPLOYEE = "employee"
    CUSTOMER = "customer"
    PRODUCT = "product"
    PROJECT = "project"
    DEPARTMENT = "department"
    ORDER = "order"
    INVOICE = "invoice"
    TRAVEL_EXPENSE = "travelExpense"
    VOUCHER = "ledger/voucher"


class PlanAction(str, Enum):
    ENSURE_ENTITY = "ensure_entity"
    CREATE_ENTITY = "create_entity"
    UPDATE_ENTITY = "update_entity"
    DELETE_ENTITY = "delete_entity"
    CREATE_ORDER = "create_order"
    CREATE_INVOICE = "create_invoice"
    CREATE_VOUCHER = "create_voucher"


class VerificationMode(str, Enum):
    NONE = "none"
    MINIMAL = "minimal"
    CONFIRM_WRITE = "confirm_write"


class FilePayload(BaseModel):
    filename: str
    content_base64: str
    mime_type: str


class TripletexCredentials(BaseModel):
    base_url: HttpUrl
    session_token: str


class SolveRequest(BaseModel):
    prompt: str
    files: List[FilePayload] = Field(default_factory=list)
    tripletex_credentials: TripletexCredentials


class SolveResponse(BaseModel):
    status: str = "completed"


class AttachmentEnvelope(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    filename: str
    mime_type: str
    content: bytes
    extracted_text: Optional[str] = None
    data_url: Optional[str] = None


class PlanStep(BaseModel):
    id: str
    action: PlanAction
    resource: ResourceType
    lookup: Dict[str, Any] = Field(default_factory=dict)
    payload: Dict[str, Any] = Field(default_factory=dict)
    depends_on: List[str] = Field(default_factory=list)
    verify: bool = False


class TaskPlan(BaseModel):
    task_type: TaskType
    summary: str
    confidence: float = 0.0
    verification_mode: VerificationMode = VerificationMode.MINIMAL
    steps: List[PlanStep] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class ExecutionStepReport(BaseModel):
    step_id: str
    action: PlanAction
    resource: ResourceType
    resource_id: Optional[int] = None
    performed: bool = True
    verified: bool = False
    response: Optional[Dict[str, Any]] = None


class ExecutionReport(BaseModel):
    task_type: TaskType
    api_calls: int = 0
    steps: List[ExecutionStepReport] = Field(default_factory=list)
