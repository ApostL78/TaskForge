import enum


class CommandType(str, enum.Enum):
    PING = "PING"
    RESTART_SERVICE = "RESTART_SERVICE"
    DEPLOY = "DEPLOY"
    RUN_SCRIPT = "RUN_SCRIPT"


class ExecutionStatus(str, enum.Enum):
    NEW = "NEW"
    WAIT_APPROVAL = "WAIT_APPROVAL"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class ApprovalStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


ALLOWED_TRANSITIONS = {
    ExecutionStatus.NEW: {
        ExecutionStatus.WAIT_APPROVAL,
        ExecutionStatus.QUEUED,
        ExecutionStatus.BLOCKED,
    },
    ExecutionStatus.WAIT_APPROVAL: {
        ExecutionStatus.QUEUED,
        ExecutionStatus.CANCELLED,
    },
    ExecutionStatus.QUEUED: {ExecutionStatus.RUNNING},
    ExecutionStatus.RUNNING: {
        ExecutionStatus.SUCCESS,
        ExecutionStatus.FAILED,
        ExecutionStatus.TIMEOUT,
    },
}

TERMINAL_STATUSES = {
    ExecutionStatus.SUCCESS,
    ExecutionStatus.FAILED,
    ExecutionStatus.TIMEOUT,
    ExecutionStatus.CANCELLED,
    ExecutionStatus.BLOCKED,
}
