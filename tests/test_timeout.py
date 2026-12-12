import asyncio
import os
import time

import pytest

from ra import agent


@pytest.mark.skipif(os.name != "nt", reason="Windows process-tree kill")
def test_time_limit_stops_stuck_run(tmp_path, monkeypatch):
    fake = tmp_path / "fake_claude.cmd"
    fake.write_text("@echo off\r\nping -n 60 127.0.0.1 > nul\r\n")
    monkeypatch.setattr(agent, "_claude", lambda: str(fake))
    start = time.time()
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(asyncio.wait_for(agent._run([], "hi", tmp_path), timeout=2))
    assert time.time() - start < 15  # stopped, not waited out
