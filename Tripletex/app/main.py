from contextlib import asynccontextmanager
from typing import Dict, Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, status

from app.application.service import SolveService
from app.config import settings
from app.domain.errors import PlanValidationError, TripletexApiError
from app.domain.models import SolveRequest, SolveResponse
from app.execution.engine import ExecutionEngine
from app.llm.openai_planner import OpenAiPlanningInterpreter
from app.logging_utils import get_logger
from app.planning.fallback import RuleFallbackPlanner
from app.planning.service import PlanningService
from app.validation.plan_validator import PlanValidator
from app.validation.result_verifier import ExecutionVerifier


logger = get_logger()


def require_api_key(authorization: Optional[str] = Header(default=None)) -> None:
    if not settings.api_key:
        return
    expected = "Bearer {0}".format(settings.api_key)
    if authorization != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")


def get_client_transport() -> Optional[httpx.BaseTransport]:
    return None


def build_solve_service() -> SolveService:
    planner = PlanningService(
        llm_interpreter=OpenAiPlanningInterpreter(),
        fallback_planner=RuleFallbackPlanner(),
        validator=PlanValidator(),
    )
    executor = ExecutionEngine(verifier=ExecutionVerifier())
    return SolveService(planner=planner, executor=executor)


solve_service = build_solve_service()

@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        yield
    finally:
        solve_service.close()


app = FastAPI(title="Tripletex Agent", version="0.2.0", lifespan=lifespan)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/solve", response_model=SolveResponse, dependencies=[Depends(require_api_key)])
def solve(
    request: SolveRequest,
    transport: Optional[httpx.BaseTransport] = Depends(get_client_transport),
) -> SolveResponse:
    try:
        solve_service.solve(request, transport=transport)
    except PlanValidationError as exc:
        logger.exception("solve_failed plan_validation_error=%s", exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except TripletexApiError as exc:
        logger.exception("solve_failed tripletex_api_error=%s", exc)
        status_code = exc.status_code
        if status_code == 599 or not 400 <= status_code <= 599:
            status_code = status.HTTP_502_BAD_GATEWAY
        raise HTTPException(
            status_code=status_code,
            detail=exc.message,
        ) from exc
    except Exception as exc:
        logger.exception("solve_failed error=%s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Agent execution failed",
        ) from exc
    return SolveResponse()
