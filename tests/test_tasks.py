from unittest.mock import MagicMock, patch

from app.workers.tasks import execute_on_host


class TestExecuteOnHostTask:
    @patch("app.workers.tasks.execution_service")
    @patch("app.workers.tasks.get_sync_session")
    def test_success_no_retry(self, mock_get_session, mock_exec_svc):
        mock_session = MagicMock()
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)
        mock_exec_svc.process_execution.return_value = None

        execute_on_host("test-exec-id")

        mock_exec_svc.process_execution.assert_called_once_with(mock_session, "test-exec-id")

    @patch("app.workers.tasks.execute_on_host.apply_async")
    @patch("app.workers.tasks.execution_service")
    @patch("app.workers.tasks.get_sync_session")
    def test_retry_dispatched_after_commit(self, mock_get_session, mock_exec_svc, mock_apply_async):
        call_order = []
        mock_session = MagicMock()
        mock_begin_cm = MagicMock()
        mock_begin_cm.__enter__ = MagicMock(return_value=None)
        mock_begin_cm.__exit__ = MagicMock(
            side_effect=lambda *a: call_order.append("session.begin.__exit__")
        )
        mock_session.begin.return_value = mock_begin_cm
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)
        mock_exec_svc.process_execution.return_value = 4.5
        mock_apply_async.side_effect = lambda *a, **kw: call_order.append("apply_async")

        execute_on_host("test-exec-id")

        mock_apply_async.assert_called_once_with(("test-exec-id",), countdown=4.5)
        assert call_order == ["session.begin.__exit__", "apply_async"]

    @patch("app.workers.tasks.execute_on_host.apply_async")
    @patch("app.workers.tasks.execution_service")
    @patch("app.workers.tasks.get_sync_session")
    def test_no_retry_when_none_returned(self, mock_get_session, mock_exec_svc, mock_apply_async):
        mock_session = MagicMock()
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)
        mock_exec_svc.process_execution.return_value = None

        execute_on_host("test-exec-id")

        mock_apply_async.assert_not_called()

    def test_task_has_acks_late(self):
        assert execute_on_host.acks_late is True
