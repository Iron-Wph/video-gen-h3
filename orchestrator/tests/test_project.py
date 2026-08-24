from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from video_flow.adapters import FakeComfyAdapter
from video_flow.errors import VideoFlowError
from video_flow.project import (
    approve_asset,
    instantiate_template,
    load_project,
    materialize_shot,
    next_shot,
    project_status,
    project_summary,
    require_shot_keyframe_approval,
    save_template,
)
from video_flow.schema import load_script
from video_flow.service import render_project_shot, render_script


def _write_project(root: Path, *, project_id: str = "dance-project") -> Path:
    asset = root / "assets" / "cat.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"approved-cat-keyframe")
    project = {
        "project_schema_version": 1,
        "project_id": project_id,
        "title": "Orange cat dance",
        "source_idea": "An orange cat performs one dance beat.",
        "target_duration_seconds": 5,
        "ratio": "16:9",
        "resolution": "768P",
        "watermark": False,
        "continuity": {
            "identity_locks": [
                {
                    "subject_id": "orange-cat",
                    "identity_string": "A round orange tabby with a white muzzle and green collar.",
                }
            ],
            "rules": ["Keep the green collar and white muzzle unchanged."],
            "state_ledger": ["SC01_SH01 starts and ends in the same living room."],
        },
        "assets": [
            {
                "asset_id": "cat-keyframe",
                "kind": "image",
                "path": "assets/cat.png",
                "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
                "purpose": "composition",
            }
        ],
        "shots": [
            {
                "shot_id": "SC01_SH01",
                "beat": "The dance begins and lands on a held pose.",
                "pivot": "Both front paws rise and the dance resolves into a held pose.",
                "story_function": "Introduce the cat and complete one readable dance beat.",
                "cut_duration_seconds": 5,
                "generation_duration_seconds": 5,
                "trim_in_seconds": 0,
                "shot_size": "MS",
                "camera_angle": "eye level",
                "camera_behavior": "locked camera",
                "primary_action": "The cat steps left, steps right, then raises both front paws.",
                "start_state": "Cat centered on the rug with all paws down.",
                "end_state": "Cat centered with both front paws raised.",
                "transition_to_next": "end",
                "has_legible_face": True,
                "keyframe_asset_id": "cat-keyframe",
                "script_path": "shots/SC01_SH01/script.yaml",
                "render": {
                    "generation_mode": "first_last_frame",
                    "prompt": "Locked camera. The orange cat performs one simple dance beat.",
                    "first_frame_asset_id": "cat-keyframe",
                },
            }
        ],
        "assembly": {"output_name": "orange-cat-cut.mp4", "fps": 24, "transition": "hard_cut"},
    }
    path = root / "project.yaml"
    path.write_text(yaml.safe_dump(project, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


def _write_two_shot_t2v_project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    project = {
        "project_schema_version": 1,
        "project_id": "two-shot-project",
        "title": "Two shot paper boat",
        "source_idea": "A paper boat crosses a puddle and reaches a drain.",
        "target_duration_seconds": 10,
        "ratio": "16:9",
        "resolution": "768P",
        "watermark": False,
        "continuity": {"identity_locks": [], "rules": [], "state_ledger": []},
        "assets": [],
        "shots": [
            {
                "shot_id": "SC01_SH01",
                "beat": "The boat enters the puddle.",
                "pivot": "The boat reaches frame right, motivating the cut.",
                "story_function": "Establish the boat and direction of travel.",
                "cut_duration_seconds": 5,
                "generation_duration_seconds": 5,
                "trim_in_seconds": 0,
                "shot_size": "WS",
                "camera_angle": "eye level",
                "camera_behavior": "locked camera",
                "primary_action": "The boat glides from left to right.",
                "start_state": "Boat at frame left.",
                "end_state": "Boat at frame right.",
                "transition_to_next": "cut_on_action",
                "has_legible_face": False,
                "script_path": "shots/SC01_SH01/script.yaml",
                "render": {
                    "generation_mode": "text_to_video",
                    "prompt": "Wide locked shot. A paper boat glides left to right.",
                },
            },
            {
                "shot_id": "SC01_SH02",
                "beat": "The boat stops beside the drain.",
                "pivot": "The boat becomes still beside the drain and ends the journey.",
                "story_function": "Resolve the journey on a clear resting image.",
                "cut_duration_seconds": 5,
                "generation_duration_seconds": 5,
                "trim_in_seconds": 0,
                "shot_size": "MS",
                "camera_angle": "low angle",
                "camera_behavior": "slow push in",
                "primary_action": "The boat slows and stops beside the drain.",
                "start_state": "Boat moving toward the drain.",
                "end_state": "Boat rests beside the drain.",
                "transition_to_next": "end",
                "has_legible_face": False,
                "script_path": "shots/SC01_SH02/script.yaml",
                "render": {
                    "generation_mode": "text_to_video",
                    "prompt": "Medium low shot. The paper boat slows beside the drain.",
                },
            },
        ],
        "assembly": {"output_name": "paper-boat-cut.mp4", "fps": 24, "transition": "hard_cut"},
    }
    path = root / "project.yaml"
    path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")
    return path


def test_project_validates_and_reports_shot_plan(tmp_path):
    project = load_project(_write_project(tmp_path))

    summary = project_summary(project)

    assert summary["shot_count"] == 1
    assert summary["planned_duration_seconds"] == 5
    assert summary["shots"][0]["camera_behavior"] == "locked camera"


def test_materialized_shot_is_self_contained_and_schema_valid(tmp_path):
    project_path = _write_project(tmp_path)

    script_path = materialize_shot(project_path, "SC01_SH01")
    script = load_script(script_path)

    assert script.generation_mode == "first_last_frame"
    assert script.project_shot_id == "SC01_SH01"
    assert script.inputs.first_frame is not None
    assert script.inputs.first_frame.path == "assets/cat-keyframe.png"
    assert (script_path.parent / script.inputs.first_frame.path).is_file()


def test_keyframe_approval_is_bound_to_current_hash(tmp_path):
    project_path = _write_project(tmp_path)
    project = load_project(project_path)

    with pytest.raises(VideoFlowError) as raised:
        require_shot_keyframe_approval(project_path, project["shots"][0])
    assert raised.value.error_type == "/errors/keyframe-approval-required"

    event = approve_asset(project_path, "cat-keyframe")
    require_shot_keyframe_approval(project_path, project["shots"][0])
    assert event["event"] == "EVT:asset_approved"

    asset_path = tmp_path / "assets" / "cat.png"
    asset_path.write_bytes(b"changed-cat-keyframe")
    raw = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    raw["assets"][0]["sha256"] = hashlib.sha256(asset_path.read_bytes()).hexdigest()
    project_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    changed = load_project(project_path)
    with pytest.raises(VideoFlowError) as changed_error:
        require_shot_keyframe_approval(project_path, changed["shots"][0])
    assert changed_error.value.error_type == "/errors/keyframe-approval-required"


def test_first_last_frame_requires_current_approval_for_both_images(tmp_path):
    project_path = _write_project(tmp_path)
    last_frame = tmp_path / "assets" / "cat-last.png"
    last_frame.write_bytes(b"approved-cat-last-frame")
    raw = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    raw["assets"].append(
        {
            "asset_id": "cat-last",
            "kind": "image",
            "path": "assets/cat-last.png",
            "sha256": hashlib.sha256(last_frame.read_bytes()).hexdigest(),
            "purpose": "composition",
        }
    )
    raw["shots"][0]["render"]["last_frame_asset_id"] = "cat-last"
    project_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    approve_asset(project_path, "cat-keyframe")
    project = load_project(project_path)
    with pytest.raises(VideoFlowError) as missing_last:
        require_shot_keyframe_approval(project_path, project["shots"][0])
    assert missing_last.value.error_type == "/errors/keyframe-approval-required"
    assert "cat-last" in missing_last.value.detail
    assert project_status(project_path, repo_root=tmp_path / "repo")["shots"][0]["status"] == (
        "needs_keyframe_approval"
    )

    approve_asset(project_path, "cat-last")
    require_shot_keyframe_approval(project_path, project["shots"][0])
    assert project_status(project_path, repo_root=tmp_path / "repo")["shots"][0]["status"] == (
        "awaiting_approval"
    )

    last_frame.write_bytes(b"changed-cat-last-frame")
    raw = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    raw["assets"][1]["sha256"] = hashlib.sha256(last_frame.read_bytes()).hexdigest()
    project_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    changed = load_project(project_path)
    with pytest.raises(VideoFlowError) as changed_last:
        require_shot_keyframe_approval(project_path, changed["shots"][0])
    assert changed_last.value.error_type == "/errors/keyframe-approval-required"
    assert "cat-last" in changed_last.value.detail


def test_template_round_trip_excludes_runs_and_approvals(tmp_path):
    source = tmp_path / "source"
    project_path = _write_project(source)
    approve_asset(project_path, "cat-keyframe")
    run_dir = source / "runs" / "do-not-copy"
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(json.dumps({"status": "succeeded"}), encoding="utf-8")
    repo_root = tmp_path / "repo"

    template_root = save_template(project_path, "cat-dance", repo_root=repo_root)
    new_project_path = instantiate_template(
        "cat-dance",
        tmp_path / "new-project",
        repo_root=repo_root,
        project_id="new-cat-dance",
        title="New cat dance",
        source_idea="Reuse the structure with a new creative direction.",
    )

    instantiated = load_project(new_project_path)
    assert instantiated["project_id"] == "new-cat-dance"
    assert instantiated["title"] == "New cat dance"
    assert not (template_root / "approvals.jsonl").exists()
    assert not (template_root / "runs").exists()
    assert not (new_project_path.parent / "approvals.jsonl").exists()
    assert not (new_project_path.parent / "runs").exists()


def test_project_rejects_mechanical_duration_mismatch(tmp_path):
    project_path = _write_project(tmp_path)
    raw = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    raw["target_duration_seconds"] = 30
    project_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(VideoFlowError) as raised:
        load_project(project_path)

    assert raised.value.error_type == "/errors/project-invalid"
    assert raised.value.extra == {"error_path": "$.target_duration_seconds"}


def test_project_requires_a_declared_pivot_for_every_shot(tmp_path):
    project_path = _write_project(tmp_path)
    raw = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    del raw["shots"][0]["pivot"]
    project_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(VideoFlowError) as raised:
        load_project(project_path)

    assert raised.value.error_type == "/errors/project-invalid"
    assert raised.value.extra == {"error_path": "$['shots'][0]"}


def test_face_first_last_frame_keyframe_must_be_the_first_frame(tmp_path):
    project_path = _write_project(tmp_path)
    last_frame = tmp_path / "assets" / "cat-last.png"
    last_frame.write_bytes(b"different-last-frame")
    raw = yaml.safe_load(project_path.read_text(encoding="utf-8"))
    raw["assets"].append(
        {
            "asset_id": "cat-last",
            "kind": "image",
            "path": "assets/cat-last.png",
            "sha256": hashlib.sha256(last_frame.read_bytes()).hexdigest(),
            "purpose": "composition",
        }
    )
    raw["shots"][0]["keyframe_asset_id"] = "cat-last"
    raw["shots"][0]["render"]["last_frame_asset_id"] = "cat-last"
    project_path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    with pytest.raises(VideoFlowError) as raised:
        load_project(project_path)

    assert raised.value.error_type == "/errors/project-invalid"
    assert raised.value.extra == {"error_path": "$.shots[0].keyframe_asset_id"}


async def test_project_advances_one_shot_at_a_time_with_fresh_cost_confirmation(tmp_path):
    project_path = _write_two_shot_t2v_project(tmp_path / "creative")
    repo_root = tmp_path / "repo"
    adapter = FakeComfyAdapter()

    initial = next_shot(project_path, repo_root=repo_root)
    assert initial["candidate"]["shot_id"] == "SC01_SH01"
    assert initial["candidate"]["status"] == "awaiting_approval"
    assert initial["submits_workflow"] is False
    assert adapter.submission_count == 0

    first = await render_project_shot(
        project_path,
        "SC01_SH01",
        adapter=adapter,
        repo_root=repo_root,
        confirm_cost=True,
    )
    after_first = next_shot(project_path, repo_root=repo_root)
    assert first.status == "succeeded"
    assert adapter.submission_count == 1
    assert after_first["candidate"]["shot_id"] == "SC01_SH02"
    assert after_first["candidate"]["status"] == "awaiting_approval"
    assert adapter.submission_count == 1

    with pytest.raises(VideoFlowError) as unconfirmed:
        await render_project_shot(
            project_path,
            "SC01_SH02",
            adapter=adapter,
            repo_root=repo_root,
            confirm_cost=False,
        )
    assert unconfirmed.value.error_type == "/errors/cost-confirmation-required"
    assert adapter.submission_count == 1

    second = await render_project_shot(
        project_path,
        "SC01_SH02",
        adapter=adapter,
        repo_root=repo_root,
        confirm_cost=True,
    )
    final = project_status(project_path, repo_root=repo_root)
    assert second.status == "succeeded"
    assert adapter.submission_count == 2
    assert final["status"] == "ready_to_assemble"
    assert final["succeeded_shots"] == 2


async def test_later_shot_cannot_render_before_prior_shot(tmp_path):
    project_path = _write_two_shot_t2v_project(tmp_path / "creative")
    adapter = FakeComfyAdapter()

    with pytest.raises(VideoFlowError) as raised:
        await render_project_shot(
            project_path,
            "SC01_SH02",
            adapter=adapter,
            repo_root=tmp_path / "repo",
            confirm_cost=True,
        )

    assert raised.value.error_type == "/errors/shot-not-ready"
    assert adapter.submission_count == 0


async def test_face_shot_without_current_keyframe_approval_never_submits(tmp_path):
    project_path = _write_project(tmp_path / "creative")
    adapter = FakeComfyAdapter()

    with pytest.raises(VideoFlowError) as raised:
        await render_project_shot(
            project_path,
            "SC01_SH01",
            adapter=adapter,
            repo_root=tmp_path / "repo",
            confirm_cost=True,
        )

    assert raised.value.error_type == "/errors/keyframe-approval-required"
    assert adapter.submission_count == 0
    assert not (tmp_path / "repo" / "projects" / "dance-project" / "runs").exists()


async def test_materialized_project_script_cannot_bypass_project_render_gate(tmp_path):
    project_path = _write_project(tmp_path / "creative")
    script_path = materialize_shot(project_path, "SC01_SH01")
    adapter = FakeComfyAdapter()
    repo_root = tmp_path / "repo"

    with pytest.raises(VideoFlowError) as raised:
        await render_script(
            script_path,
            adapter=adapter,
            repo_root=repo_root,
            confirm_cost=True,
        )

    assert raised.value.error_type == "/errors/shot-not-ready"
    assert adapter.submission_count == 0
    assert not (repo_root / "projects" / "dance-project" / "runs").exists()


async def test_render_shot_events_bind_cost_and_queue_to_one_shot(tmp_path):
    project_path = _write_two_shot_t2v_project(tmp_path / "creative")
    adapter = FakeComfyAdapter()

    store = await render_project_shot(
        project_path,
        "SC01_SH01",
        adapter=adapter,
        repo_root=tmp_path / "repo",
        confirm_cost=True,
    )

    events = {event.get("event"): event for event in store.as_dict()["events"]}
    assert store.as_dict()["shot_id"] == "SC01_SH01"
    assert events["EVT:shot_cost_approved"]["shot_id"] == "SC01_SH01"
    assert events["EVT:shot_cost_approved"]["duration_seconds"] == 5
    assert events["EVT:render_queued"]["shot_id"] == "SC01_SH01"
    assert events["EVT:render_queued"]["prompt_id"] == store.as_dict()["prompt_id"]
