import uuid

import pytest
from pydantic import ValidationError

from app.models.enums import CommandType
from app.schemas.job import JobCreateSchema


class TestJobCreateSchema:
    def test_payload_defaults_to_empty_dict(self):
        data = JobCreateSchema(
            external_id="test-1",
            command_type=CommandType.PING,
            host_ids=[uuid.uuid4()],
        )
        assert data.payload == {}

    def test_empty_external_id_rejected(self):
        with pytest.raises(ValidationError):
            JobCreateSchema(
                external_id="",
                command_type=CommandType.PING,
                host_ids=[uuid.uuid4()],
            )

    def test_empty_host_ids_rejected(self):
        with pytest.raises(ValidationError):
            JobCreateSchema(
                external_id="test-1",
                command_type=CommandType.PING,
                host_ids=[],
            )

    def test_external_id_max_length(self):
        with pytest.raises(ValidationError):
            JobCreateSchema(
                external_id="x" * 256,
                command_type=CommandType.PING,
                host_ids=[uuid.uuid4()],
            )

    def test_external_id_at_max_length_accepted(self):
        data = JobCreateSchema(
            external_id="x" * 255,
            command_type=CommandType.PING,
            host_ids=[uuid.uuid4()],
        )
        assert len(data.external_id) == 255
