"""상태값이 컬럼 길이를 넘지 않는지 — SQLite 테스트는 VARCHAR 길이를 검사하지 않아 MySQL 에서만 터진다."""

from __future__ import annotations

import pytest
from sqlalchemy import String

from app.db.models import DeletionRequest, MemoryEvent, MemorySpace, Upload

CASES = [
    (Upload, "status", ("pending", "processing", "needs_mapping", "done", "failed")),
    (DeletionRequest, "status", ("pending", "awaiting_owner", "processing", "done", "failed")),
    (MemorySpace, "status", ("active", "archived", "deleting")),
    (MemoryEvent, "event_type", ("daily", "outing", "trip", "anniversary")),
]


@pytest.mark.parametrize(("model", "column", "values"), CASES)
def test_status_values_fit_column(model: type, column: str, values: tuple[str, ...]) -> None:
    col_type = model.__table__.c[column].type
    assert isinstance(col_type, String) and col_type.length is not None
    assert max(len(v) for v in values) <= col_type.length
