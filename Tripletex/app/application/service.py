from typing import Optional

import httpx

from app.api.tripletex_client import TripletexClient
from app.config import settings
from app.domain.errors import TripletexApiError
from app.domain.models import SolveRequest
from app.execution.engine import ExecutionEngine
from app.files.ingestion import decode_attachments
from app.logging_utils import get_logger
from app.planning.service import PlanningService


logger = get_logger("tripletex-agent.solve")


class SolveService:
    """Application service coordinating parse, plan, execute, and logging."""

    def __init__(self, planner: PlanningService, executor: ExecutionEngine) -> None:
        self._planner = planner
        self._executor = executor

    def solve(self, request: SolveRequest, *, transport: Optional[httpx.BaseTransport] = None) -> None:
        attachments = decode_attachments(request.files)
        plan = self._planner.build_plan(request.prompt, attachments)
        logger.info(
            "plan_ready task_type=%s confidence=%.2f steps=%s notes=%s",
            plan.task_type.value,
            plan.confidence,
            len(plan.steps),
            len(plan.notes),
        )
        if not plan.steps:
            return

        client = TripletexClient(
            base_url=str(request.tripletex_credentials.base_url),
            session_token=request.tripletex_credentials.session_token,
            verify_tls=settings.verify_tls,
            transport=transport,
        )
        try:
            report = self._executor.execute(client, plan)
            logger.info(
                "execution_complete task_type=%s api_calls=%s steps=%s",
                report.task_type.value,
                report.api_calls,
                len(report.steps),
            )
        except TripletexApiError as exc:
            logger.error(
                "execution_api_error status=%s message=%s retryable=%s calls_so_far=%s",
                exc.status_code,
                exc.message,
                exc.retryable,
                len(client.call_log),
            )
            raise
        finally:
            client.close()

    def close(self) -> None:
        self._planner.close()
