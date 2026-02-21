from unittest.mock import MagicMock

import pytest

from app.exceptions import InvalidTransitionError
from app.models.enums import ALLOWED_TRANSITIONS, TERMINAL_STATUSES, ExecutionStatus
from app.services.execution_service import transition_to


def _make_execution(status: ExecutionStatus) -> MagicMock:
    """Create a mock Execution with the given status."""
    execution = MagicMock()
    execution.status = status
    return execution


class TestTransitionTo:
    @pytest.mark.parametrize("terminal_status", list(TERMINAL_STATUSES))
    def test_terminal_status_cannot_transition(self, terminal_status: ExecutionStatus):
        exe = _make_execution(terminal_status)
        for target in ExecutionStatus:
            if target == terminal_status:
                continue
            with pytest.raises(InvalidTransitionError):
                transition_to(exe, target)

    def test_invalid_transition_raises(self):
        exe = _make_execution(ExecutionStatus.NEW)
        with pytest.raises(InvalidTransitionError, match="Cannot transition"):
            transition_to(exe, ExecutionStatus.RUNNING)

    def test_all_allowed_transitions_work(self):
        for from_status, allowed_set in ALLOWED_TRANSITIONS.items():
            for to_status in allowed_set:
                exe = _make_execution(from_status)
                transition_to(exe, to_status)
                assert exe.status == to_status
