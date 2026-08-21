from __future__ import annotations

import json

import yaml

from video_flow.cli import _storage_warning, run


def _write_t2v_project(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    project = {
        "project_schema_version": 1,
        "project_id": "cli-project",
        "title": "CLI project",
        "source_idea": "A paper boat crosses a puddle.",
        "target_duration_seconds": 5,
        "ratio": "16:9",
        "resolution": "768P",
        "watermark": False,
        "continuity": {"identity_locks": [], "rules": [], "state_ledger": []},
        "assets": [],
        "shots": [
            {
                "shot_id": "SC01_SH01",
                "beat": "The boat crosses.",
                "pivot": "The boat reaches the opposite edge and the movement resolves.",
                "story_function": "Establish and complete the movement.",
                "cut_duration_seconds": 5,
                "generation_duration_seconds": 5,
                "trim_in_seconds": 0,
                "shot_size": "WS",
                "camera_angle": "eye level",
                "camera_behavior": "locked camera",
                "primary_action": "The paper boat moves left to right.",
                "start_state": "Boat at frame left.",
                "end_state": "Boat at frame right.",
                "transition_to_next": "end",
                "has_legible_face": False,
                "script_path": "shots/SC01_SH01/script.yaml",
                "render": {
                    "generation_mode": "text_to_video",
                    "prompt": "One continuous locked wide shot of a paper boat crossing a puddle.",
                },
            }
        ],
        "assembly": {"output_name": "boat-cut.mp4", "fps": 24, "transition": "hard_cut"},
    }
    path = tmp_path / "project.yaml"
    path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")
    return path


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


def test_project_validate_and_materialize_commands(tmp_path, capsys):
    project_path = _write_t2v_project(tmp_path)

    validate_exit = run(["--json", "project", "validate", str(project_path)])
    validate_payload = json.loads(capsys.readouterr().out)
    materialize_exit = run(["--json", "project", "materialize", str(project_path), "SC01_SH01"])
    materialize_payload = json.loads(capsys.readouterr().out)

    assert validate_exit == 0
    assert validate_payload["shot_count"] == 1
    assert materialize_exit == 0
    assert materialize_payload["shot_id"] == "SC01_SH01"
    assert (tmp_path / "shots" / "SC01_SH01" / "script.yaml").is_file()


def test_project_next_status_and_render_shot_commands(tmp_path, capsys):
    project_path = _write_t2v_project(tmp_path / "creative")
    repo_root = tmp_path / "repo"

    next_exit = run(
        [
            "--json",
            "project",
            "next",
            str(project_path),
            "--repo-root",
            str(repo_root),
        ]
    )
    next_payload = json.loads(capsys.readouterr().out)
    assert next_exit == 0
    assert next_payload["candidate"]["shot_id"] == "SC01_SH01"
    assert next_payload["candidate"]["status"] == "awaiting_approval"
    assert next_payload["submits_workflow"] is False

    no_cost_exit = run(
        [
            "--json",
            "project",
            "render-shot",
            str(project_path),
            "SC01_SH01",
            "--fake",
            "--repo-root",
            str(repo_root),
        ]
    )
    no_cost_problem = json.loads(capsys.readouterr().err)
    assert no_cost_exit == 3
    assert no_cost_problem["type"] == "/errors/cost-confirmation-required"
    assert no_cost_problem["review"]["shot_id"] == "SC01_SH01"

    render_exit = run(
        [
            "--json",
            "project",
            "render-shot",
            str(project_path),
            "SC01_SH01",
            "--fake",
            "--confirm-cost",
            "--repo-root",
            str(repo_root),
        ]
    )
    render_payload = json.loads(capsys.readouterr().out)
    assert render_exit == 0
    assert render_payload["status"] == "succeeded"

    status_exit = run(
        [
            "--json",
            "project",
            "status",
            str(project_path),
            "--repo-root",
            str(repo_root),
        ]
    )
    status_payload = json.loads(capsys.readouterr().out)
    assert status_exit == 0
    assert status_payload["status"] == "ready_to_assemble"
