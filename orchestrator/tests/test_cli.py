from __future__ import annotations

import json

from video_flow.cli import _storage_warning, run


def test_validate_command_returns_zero(valid_script_data, write_script, capsys):
    exit_code = run(["--json", "validate", str(write_script(valid_script_data))])

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["valid"] is True
    assert payload["project_id"] == "test-project"


def test_validate_failure_emits_local_event_attributes(valid_script_data, write_script, capsys):
    valid_script_data["duration_seconds"] = 16

    exit_code = run(["--json", "validate", str(write_script(valid_script_data))])

    problem = json.loads(capsys.readouterr().err)
    assert exit_code == 2
    assert problem["event"] == "EVT:script_validation_failed"
    assert problem["project_id"] == "test-project"
    assert problem["error_path"] == "$['duration_seconds']"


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


def test_probe_rejects_non_loopback_endpoint_without_network(capsys):
    exit_code = run(["--json", "probe", "--comfy-url", "http://example.com:8188"])

    problem = json.loads(capsys.readouterr().err)
    assert exit_code == 10
    assert problem["type"] == "/errors/endpoint-not-approved"


def test_storage_warning_after_run_count_threshold(tmp_path):
    for index in range(3):
        run_dir = tmp_path / "projects" / "demo" / "runs" / str(index)
        run_dir.mkdir(parents=True)
        (run_dir / "run.json").write_text("{}", encoding="utf-8")

    warning = _storage_warning(tmp_path, run_limit=2)

    assert warning is not None
    assert "runs=3" in warning
