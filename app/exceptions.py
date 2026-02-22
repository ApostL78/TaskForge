class TaskForgeError(Exception):
    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class JobNotFoundError(TaskForgeError):
    status_code = 404
    error_code = "JOB_NOT_FOUND"


class HostNotFoundError(TaskForgeError):
    status_code = 404
    error_code = "HOST_NOT_FOUND"


class InvalidTransitionError(TaskForgeError):
    status_code = 409
    error_code = "INVALID_TRANSITION"


class ApprovalAlreadyDecidedError(TaskForgeError):
    status_code = 409
    error_code = "APPROVAL_ALREADY_DECIDED"


class BlockNotFoundError(TaskForgeError):
    status_code = 404
    error_code = "BLOCK_NOT_FOUND"
