from __future__ import annotations

import json

import pytest

from video_flow.errors import VideoFlowError
from video_flow.lock import paid_render_lock


def test_second_paid_render_cannot_acquire_global_lock(tmp_path):
    with paid_render_lock(tmp_path, "first-run"):
        metadata = json.loads((tmp_path / ".runtime" / "render.lock").read_text())
        assert metadata["run_id"] == "first-run"
        with pytest.raises(VideoFlowError) as raised:
            with paid_render_lock(tmp_path, "second-run"):
                raise AssertionError("second render unexpectedly acquired lock")

    assert raised.value.error_type == "/errors/render-busy"
