from __future__ import annotations

import json

from video_flow.cli import run


def test_validate_command_returns_zero(valid_script_data, write_script, capsys):
    exit_code = run(["--json", "validate", str(write_script(valid_script_data))])

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["valid"] is True
    assert payload["project_id"] == "test-project"


def test_fake_render_requires_cost_confirmation(tmp_path, valid_script_data, write_script, capsys):
    exit_code = run(
        [
            "--json",
            "render",
            str(write_script(valid_script_data)),
            "--fake",
            "--repo-root",
            str(tmp_path),
        ]
    )

    captured = capsys.readouterr()
    problem = json.loads(captured.err)
    assert exit_code == 3
    assert problem["type"] == "/errors/cost-confirmation-required"


def test_fake_render_command_returns_artifact(tmp_path, valid_script_data, write_script, capsys):
    exit_code = run(
        [
            "--json",
            "render",
            str(write_script(valid_script_data)),
            "--fake",
            "--confirm-cost",
            "--repo-root",
            str(tmp_path),
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["review"]["prompt"] == valid_script_data["prompt"]
    assert payload["status"] == "succeeded"
    assert payload["artifact"]["size_bytes"] > 0
