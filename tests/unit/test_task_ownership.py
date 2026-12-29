import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.api.routes import research

OWNER = SimpleNamespace(id=uuid.uuid4())


@pytest.mark.asyncio
async def test_other_users_task_is_not_found(monkeypatch):
    monkeypatch.setattr(research, "AsyncResult", lambda *a, **k: pytest.fail("must not look up"))
    with pytest.raises(HTTPException) as exc:
        await research.get_task_status(f"{uuid.uuid4()}.abc", current_user=OWNER)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_owner_sees_task_status(monkeypatch):
    monkeypatch.setattr(research, "AsyncResult", lambda *a, **k: SimpleNamespace(state="PENDING"))
    status = await research.get_task_status(f"{OWNER.id}.abc", current_user=OWNER)
    assert status.status == "queued"
