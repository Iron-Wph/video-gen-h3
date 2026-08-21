from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from video_flow.adapters import FakeComfyAdapter
from video_flow.assembly import assemble_project
from video_flow.errors import VideoFlowError
from video_flow.project import (
    approve_asset,
    instantiate_template,
    next_shot,
    project_status,
    save_template,
)
from video_flow.service import render_project_shot


def _write_reference_project(root: Path, *, video: Path, audio: Path) -> Path:
    assets = root / "assets"
    assets.mkdir(parents=True)
    image = assets / "cat.png"
    image.write_bytes(b"synthetic-approved-orange-cat-keyframe")
    local_video = assets / "motion.mp4"
    local_video.write_bytes(video.read_bytes())
    local_audio = assets / "timing.wav"
    local_audio.write_bytes(audio.read_bytes())
    project = {
        "project_schema_version": 1,
        "project_id": "source-reference-project",
        "title": "Synthetic reference project",
        "source_idea": "An orange cat crosses a square stage in two beats.",
        "target_duration_seconds": 2,
        "ratio": "1:1",
        "resolution": "768P",
        "watermark": False,
        "continuity": {
            "identity_locks": [
                {
                    "subject_id": "orange-cat",
                    "identity_string": "A round orange tabby with a white muzzle and green collar.",
                }
            ],
            "rules": ["Keep the white muzzle, green collar, square stage, and camera-left key."],
            "state_ledger": ["SH01 ends with the cat centered; SH02 starts with the cat centered."],
        },
        "assets": [
            _asset("cat-keyframe", "image", image, "character_identity", root),
            _asset("motion-reference", "video", local_video, "motion", root),
            _asset("timing-reference", "audio", local_audio, "timing", root),
        ],
        "shots": [
            {
                "shot_id": "SC01_SH01",
                "beat": "The cat enters and reaches center stage.",
                "pivot": "The cat stops at center, creating the action cut point.",
                "story_function": "Establish identity, stage geography, and travel direction.",
                "cut_duration_seconds": 1,
                "generation_duration_seconds": 5,
                "trim_in_seconds": 0,
                "shot_size": "WS",
                "camera_angle": "eye level",
                "camera_behavior": "locked camera",
                "primary_action": "The cat walks from frame-left to center and stops.",
                "start_state": "Cat stands at frame-left, facing screen-right.",
                "end_state": "Cat stands centered, facing screen-right, all paws still.",
                "transition_to_next": "cut_on_action",
                "has_legible_face": True,
                "keyframe_asset_id": "cat-keyframe",
                "script_path": "shots/SC01_SH01/script.yaml",
                "render": {
                    "generation_mode": "first_last_frame",
                    "prompt": (
                        "Locked wide shot. The cat walks left to center and stops completely."
                    ),
                    "first_frame_asset_id": "cat-keyframe",
                },
            },
            {
                "shot_id": "SC01_SH02",
                "beat": "The cat completes one turn and holds its finish.",
                "pivot": "The turn resolves into a still front-facing pose.",
                "story_function": "Resolve the movement with a readable final pose.",
                "cut_duration_seconds": 1,
                "generation_duration_seconds": 5,
                "trim_in_seconds": 0.5,
                "shot_size": "MS",
                "camera_angle": "eye level",
                "camera_behavior": "slow push in",
                "primary_action": "The cat turns once toward camera and plants both front paws.",
                "start_state": "Cat stands centered, facing screen-right.",
                "end_state": "Cat faces camera at center, both front paws planted and still.",
                "transition_to_next": "end",
                "has_legible_face": True,
                "keyframe_asset_id": "cat-keyframe",
                "script_path": "shots/SC01_SH02/script.yaml",
                "render": {
                    "generation_mode": "reference_to_video",
                    "prompt": (
                        "Slow push in. Use Image 1 for identity, Video 1 for the single turn, "
                        "and Audio 1 only for timing. End facing camera and still."
                    ),
                    "reference_image_asset_ids": ["cat-keyframe"],
                    "reference_video_asset_ids": ["motion-reference"],
                    "reference_audio_asset_ids": ["timing-reference"],
                },
            },
        ],
        "assembly": {"output_name": "synthetic-cut.mp4", "fps": 24, "transition": "hard_cut"},
    }
    project_path = root / "project.yaml"
    project_path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")
    return project_path


def _asset(
    asset_id: str,
    kind: str,
    path: Path,
    purpose: str,
    project_root: Path,
) -> dict[str, str]:
    return {
        "asset_id": asset_id,
        "kind": kind,
        "path": str(path.relative_to(project_root)),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "purpose": purpose,
    }


async def test_template_to_approved_shots_to_local_cut_uses_zero_network_requests(
    tmp_path,
    make_video,
    make_audio,
):
    synthetic_video = make_video(tmp_path / "synthetic.mp4", duration=2, fps=24)
    synthetic_audio = make_audio(tmp_path / "synthetic.wav", duration=2)
    source_project = _write_reference_project(
        tmp_path / "source",
        video=synthetic_video,
        audio=synthetic_audio,
    )
    repo_root = tmp_path / "repo"
    save_template(source_project, "reference-sequence", repo_root=repo_root)
    project_path = instantiate_template(
        "reference-sequence",
        tmp_path / "instantiated",
        repo_root=repo_root,
        project_id="reusable-reference-project",
        title="Reusable reference project",
        source_idea="Reuse the two-beat structure with synthetic local references.",
    )

    before_approval = next_shot(project_path, repo_root=repo_root)
    assert before_approval["candidate"]["status"] == "needs_keyframe_approval"
    assert not (project_path.parent / "approvals.jsonl").exists()
    approve_asset(project_path, "cat-keyframe")

    valid_clip_bytes = synthetic_video.read_bytes()
    adapter = FakeComfyAdapter(video_bytes=valid_clip_bytes)
    first = await render_project_shot(
        project_path,
        "SC01_SH01",
        adapter=adapter,
        repo_root=repo_root,
        confirm_cost=True,
    )
    assert first.status == "succeeded"
    assert adapter.submission_count == 1
    assert first.as_dict()["artifact"]["source"] == "fake"
    assert first.as_dict()["artifact"]["sha256"] == hashlib.sha256(valid_clip_bytes).hexdigest()

    second_candidate = next_shot(project_path, repo_root=repo_root)
    assert second_candidate["candidate"]["shot_id"] == "SC01_SH02"
    assert second_candidate["candidate"]["status"] == "awaiting_approval"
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
    assert second.status == "succeeded"
    assert adapter.submission_count == 2
    assert adapter.upload_count == 2
    assert adapter.last_workflow is not None
    node_classes = {node["class_type"] for node in adapter.last_workflow.values()}
    assert {"LoadImage", "LoadVideo", "LoadAudio", "MiniMaxH3ReferenceToVideoNode"} <= (
        node_classes
    )
    assert not list(
        (repo_root / ".runtime" / "ComfyUI" / "input" / "video_flow").glob(
            "reusable-reference-project/*"
        )
    )

    assembly = assemble_project(project_path, repo_root=repo_root)
    manifest = json.loads(Path(assembly["manifest_path"]).read_text(encoding="utf-8"))
    assert assembly["status"] == "succeeded"
    assert manifest["duration_seconds"] == 2
    assert manifest["output"]["video_codec"] == "h264"
    assert manifest["output"]["audio_codec"] == "aac"
    assert project_status(project_path, repo_root=repo_root)["status"] == "succeeded"
    assert (
        sum(
            event.get("event") == "EVT:render_queued"
            for record_path in (
                repo_root / "projects" / "reusable-reference-project" / "runs"
            ).glob("*/run.json")
            for event in json.loads(record_path.read_text(encoding="utf-8"))["events"]
        )
        == 2
    )
