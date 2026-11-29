import asyncio

import pytest

from feedstream import main as main_module
from feedstream import worker as worker_module


@pytest.mark.asyncio
async def test_lifespan_starts_nothing_by_default(monkeypatch):
    """Separate-process deployments (Fly, Docker Compose) must be unaffected."""
    started = {"worker": 0, "retention": 0}

    async def fake_run(**kwargs):
        started["worker"] += 1

    async def fake_retention():
        started["retention"] += 1

    monkeypatch.setattr(worker_module, "run", fake_run)
    monkeypatch.setattr(main_module, "retention_loop", fake_retention)

    async with main_module.lifespan(main_module.app):
        pass

    assert started == {"worker": 0, "retention": 0}


@pytest.mark.asyncio
async def test_lifespan_runs_and_stops_embedded_tasks(monkeypatch):
    """Single-process hosting: worker and retention run inside the API."""
    worker_started = asyncio.Event()
    worker_stopped = asyncio.Event()

    async def fake_run(*, install_signal_handlers=True):
        assert install_signal_handlers is False, "uvicorn owns signal handling here"
        worker_started.set()
        try:
            await asyncio.sleep(3600)
        finally:
            worker_stopped.set()

    async def fake_retention():
        await asyncio.sleep(3600)

    monkeypatch.setattr(worker_module, "run", fake_run)
    monkeypatch.setattr(main_module, "retention_loop", fake_retention)
    monkeypatch.setattr(main_module.settings, "enable_embedded_worker", True)
    monkeypatch.setattr(main_module.settings, "enable_embedded_retention", True)
    worker_module._shutdown.clear()

    async with main_module.lifespan(main_module.app):
        await asyncio.wait_for(worker_started.wait(), timeout=1)

    assert worker_stopped.is_set()
    assert worker_module._shutdown.is_set()
    worker_module._shutdown.clear()
