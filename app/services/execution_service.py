from app.exceptions import InvalidTransitionError
from app.models.enums import ALLOWED_TRANSITIONS, ExecutionStatus
from app.models.execution import Execution


def transition_to(execution: Execution, new_status: ExecutionStatus) -> None:
    """Enforce state machine. Raises InvalidTransitionError on invalid transition."""
    allowed = ALLOWED_TRANSITIONS.get(execution.status, set())
    if new_status not in allowed:
        raise InvalidTransitionError(
            f"Cannot transition from {execution.status.value} to {new_status.value}"
        )
    execution.status = new_status
