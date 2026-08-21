from __future__ import annotations

import pytest

from video_flow.errors import VideoFlowError
from video_flow.schema import load_script


def test_valid_script_loads(valid_script_data, write_script):
    script = load_script(write_script(valid_script_data))

    assert script.project_id == "test-project"
    assert script.duration_seconds == 5
    assert script.resolution == "768P"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("duration_seconds", 16),
        ("resolution", "4K"),
        ("ratio", "adaptive"),
        ("output_name", "unsafe/name.mp4"),
    ],
)
def test_invalid_field_reports_path(valid_script_data, write_script, field, value):
    valid_script_data[field] = value

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.error_type == "/errors/script-invalid"
    assert raised.value.extra == {
        "event": "EVT:script_validation_failed",
        "project_id": "test-project",
        "error_path": f"$['{field}']",
    }


def test_extra_field_is_rejected(valid_script_data, write_script):
    valid_script_data["token"] = "must-not-be-accepted"

    with pytest.raises(VideoFlowError) as raised:
        load_script(write_script(valid_script_data))

    assert raised.value.exit_code == 2
    assert raised.value.extra == {
        "event": "EVT:script_validation_failed",
        "project_id": "test-project",
        "error_path": "$",
    }
