from __future__ import annotations

import json
import uuid

import pytest

from video_flow.adapters import FakeComfyAdapter
from video_flow.errors import VideoFlowError
from video_flow.models import JobStatus
from video_flow.service import render_script


async def test_cost_gate_prevents_submission(tmp_path, valid_script_data, write_script):
    adapter = FakeComfyAdapter()

    with pytest.raises(VideoFlowError) as raised:
        await render_script(
            write_script(valid_script_data),
            adapter=adapter,
            repo_root=tmp_path,
            confirm_cost=False,
        )

    assert raised.value.error_type == "/errors/cost-confirmation-required"
    assert adapter.submission_count == 0
    records = list((tmp_path / "projects" / "test-project" / "runs").glob("*/run.json"))
    assert len(records) == 1
    assert json.loads(records[0].read_text())["status"] == "prepared"


async def test_fake_render_writes_video_and_sanitized_record(
    tmp_path, valid_script_data, write_script
):
    adapter = FakeComfyAdapter()
    marker = "synthetic-" + "credential-" + str(uuid.uuid4())

    store = await render_script(
        write_script(valid_script_data),
        adapter=adapter,
        repo_root=tmp_path,
        confirm_cost=True,
    )

    record_text = store.record_path.read_text(encoding="utf-8")
    record = json.loads(record_text)
    artifact = tmp_path / "projects" / "test-project" / "runs" / store.run_id / "paper-boat.mp4"
    assert adapter.submission_count == 1
    assert store.status is JobStatus.SUCCEEDED
    assert artifact.stat().st_size > 0
    assert record["status"] == "succeeded"
    assert record["prompt_id"]
    assert record["script_sha256"]
    assert "prompt" not in record
    assert marker not in record_text
    assert [event["status"] for event in record["events"]] == [
        "prepared",
        "queued",
        "running",
        "succeeded",
    ]
