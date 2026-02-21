import logging

from app.db.sync_session import get_sync_session
from app.services import execution_service
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="app.workers.tasks.execute_on_host", acks_late=True)
def execute_on_host(self, execution_id: str) -> None:
    """Dispatch-after-commit: retry fires AFTER session.begin() commits."""
    logger.info("execute_on_host started, execution_id=%s task_id=%s", execution_id, self.request.id)

    with get_sync_session() as session:
        with session.begin():
            retry_delay = execution_service.process_execution(session, execution_id)

    # Dispatch retry AFTER commit
    if retry_delay is not None:
        logger.info(
            "Dispatching retry, execution_id=%s delay=%.1f", execution_id, retry_delay,
        )
        execute_on_host.apply_async((execution_id,), countdown=retry_delay)

    logger.info("execute_on_host completed, execution_id=%s", execution_id)
