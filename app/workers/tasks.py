import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.execute_on_host")
def execute_on_host(execution_id: str) -> dict:
    logger.info("execute_on_host called, execution_id=%s", execution_id)
    return {"execution_id": execution_id, "status": "placeholder"}
