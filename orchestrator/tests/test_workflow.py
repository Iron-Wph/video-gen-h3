from __future__ import annotations

from video_flow.models import VideoScript
from video_flow.workflow import build_t2v_workflow


def test_workflow_maps_script_without_a_token(valid_script_data):
    script = VideoScript.from_mapping(valid_script_data)

    workflow = build_t2v_workflow(script, "run-123")

    assert workflow["1"]["class_type"] == "MiniMaxH3KeyNode"
    assert workflow["1"]["inputs"] == {"base_url": "", "token": ""}
    assert workflow["2"]["inputs"]["prompt"] == script.prompt
    assert workflow["2"]["inputs"]["duration"] == 5
    assert workflow["2"]["inputs"]["key"] == ["1", 0]
    assert workflow["3"]["inputs"]["video"] == ["2", 0]
    assert "run-123" in workflow["3"]["inputs"]["filename_prefix"]
