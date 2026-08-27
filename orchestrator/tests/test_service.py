from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

import video_flow.service as service_module
from video_flow.adapters import FakeComfyAdapter
from video_flow.errors import VideoFlowError, queue_rejected
from video_flow.models import JobStatus, ProbeResult, RenderEvent
from video_flow.schema import load_script
from video_flow.service import recover_run, render_script
from video_flow.store import RunStore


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
    assert raised.value.run_id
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
    assert record["artifact"]["sha256"] == hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert record["status"] == "succeeded"
    assert record["prompt_id"]
    assert record["script_sha256"]
    assert "prompt" not in record
    assert marker not in record_text
    assert [event["status"] for event in record["events"] if "status" in event] == [
        "prepared",
        "queued",
        "running",
        "succeeded",
    ]
    assert {event.get("event") for event in record["events"]} >= {
        "EVT:script_validated",
        "EVT:secret_guard_passed",
        "EVT:render_succeeded",
    }
    events = {event.get("event"): event for event in record["events"] if event.get("event")}
    assert events["EVT:script_validated"]["project_id"] == "test-project"
    assert events["EVT:script_validated"]["schema_version"] == 1
    assert events["EVT:secret_guard_passed"]["run_id"] == store.run_id
    assert events["EVT:secret_guard_passed"]["scanned_file_count"] == 2
    assert events["EVT:render_succeeded"]["run_id"] == store.run_id
    assert events["EVT:render_succeeded"]["duration_seconds"] == 5
    assert events["EVT:render_succeeded"]["resolution"] == "768P"
    assert events["EVT:render_succeeded"]["elapsed_seconds"] >= 0


def test_project_shot_binding_changes_the_audit_hash(tmp_path, valid_script_data, write_script):
    standalone_script = load_script(write_script(valid_script_data))
    project_script = replace(standalone_script, project_shot_id="SC01_SH01")

    standalone = RunStore(tmp_path / "standalone", standalone_script)
    project_bound = RunStore(
        tmp_path / "project-bound",
        project_script,
        shot_id="SC01_SH01",
    )

    assert standalone.as_dict()["script_sha256"] != project_bound.as_dict()["script_sha256"]
    assert "project_shot_id" not in standalone.as_dict()["spec"]
    assert project_bound.as_dict()["spec"]["project_shot_id"] == "SC01_SH01"


async def test_reference_images_are_uploaded_and_wired_before_submission(
    tmp_path, valid_script_data, write_script
):
    script_path = write_script(valid_script_data)
    character_bytes = b"character-reference"
    composition_bytes = b"composition-reference"
    (script_path.parent / "character.png").write_bytes(character_bytes)
    (script_path.parent / "composition.png").write_bytes(composition_bytes)
    valid_script_data.update(
        {
            "schema_version": 2,
            "generation_mode": "reference_to_video",
            "prompt": "Image 1 locks identity. Image 2 locks composition.",
            "inputs": {
                "reference_images": [
                    {
                        "path": "character.png",
                        "sha256": hashlib.sha256(character_bytes).hexdigest(),
                        "purpose": "character_identity",
                    },
                    {
                        "path": "composition.png",
                        "sha256": hashlib.sha256(composition_bytes).hexdigest(),
                        "purpose": "composition",
                    },
                ]
            },
        }
    )
    adapter = FakeComfyAdapter()

    await render_script(
        write_script(valid_script_data),
        adapter=adapter,
        repo_root=tmp_path,
        confirm_cost=True,
    )

    assert adapter.upload_count == 2
    assert adapter.uploaded_images == [character_bytes, composition_bytes]
    assert adapter.last_workflow is not None
    generation = next(
        node
        for node in adapter.last_workflow.values()
        if node["class_type"] == "MiniMaxH3ReferenceToVideoNode"
    )
    assert generation["inputs"]["reference_images.image_0"][0] == "2"
    assert generation["inputs"]["reference_images.image_1"][0] == "3"


async def test_reference_media_is_staged_wired_and_cleaned_after_success(
    tmp_path,
    valid_script_data,
    write_script,
    make_video,
    make_audio,
):
    script_path = write_script(valid_script_data)
    video = make_video(script_path.parent / "motion.mp4", duration=2.0, fps=24)
    audio = make_audio(script_path.parent / "timing.wav", duration=2.0)
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "prompt": "Use Video 1 movement and Audio 1 timing.",
            "inputs": {
                "reference_videos": [
                    {
                        "kind": "video",
                        "path": video.name,
                        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "purpose": "motion",
                    }
                ],
                "reference_audios": [
                    {
                        "kind": "audio",
                        "path": audio.name,
                        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
                        "purpose": "timing",
                    }
                ],
            },
        }
    )
    adapter = FakeComfyAdapter()

    await render_script(
        write_script(valid_script_data),
        adapter=adapter,
        repo_root=tmp_path,
        confirm_cost=True,
    )

    assert adapter.last_workflow is not None
    classes = {node["class_type"] for node in adapter.last_workflow.values()}
    assert {"LoadVideo", "LoadAudio", "MiniMaxH3ReferenceToVideoNode"} <= classes
    stage_root = tmp_path / ".runtime" / "ComfyUI" / "input" / "video_flow"
    assert not list(stage_root.glob("test-project/*"))


class FilesystemImageUploadAdapter(FakeComfyAdapter):
    def __init__(self, repo_root: Path) -> None:
        super().__init__()
        self.repo_root = repo_root

    async def upload_image(self, path: Path, *, project_id: str, run_id: str) -> str:
        target = (
            self.repo_root / ".runtime" / "ComfyUI" / "input" / "video_flow" / project_id / run_id
        )
        target.mkdir(parents=True, exist_ok=True)
        (target / path.name).write_bytes(path.read_bytes())
        return f"video_flow/{project_id}/{run_id}/{path.name}"


async def test_reference_image_upload_shares_run_directory_with_staged_media(
    tmp_path,
    valid_script_data,
    write_script,
    make_video,
):
    script_path = write_script(valid_script_data)
    image = script_path.parent / "composition.png"
    image.write_bytes(b"composition-reference")
    video = make_video(script_path.parent / "motion.mp4", duration=2.0, fps=24)
    valid_script_data.update(
        {
            "schema_version": 3,
            "generation_mode": "reference_to_video",
            "prompt": "Image 1 locks composition. Video 1 controls motion.",
            "inputs": {
                "reference_images": [
                    {
                        "path": image.name,
                        "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
                        "purpose": "composition",
                    }
                ],
                "reference_videos": [
                    {
                        "kind": "video",
                        "path": video.name,
                        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                        "purpose": "motion",
                    }
                ],
            },
        }
    )
    adapter = FilesystemImageUploadAdapter(tmp_path)

    store = await render_script(
        write_script(valid_script_data),
        adapter=adapter,
        repo_root=tmp_path,
        confirm_cost=True,
    )

    assert store.status is JobStatus.SUCCEEDED
    assert adapter.last_workflow is not None
    classes = {node["class_type"] for node in adapter.last_workflow.values()}
    assert {"LoadImage", "LoadVideo", "MiniMaxH3ReferenceToVideoNode"} <= classes
    stage_root = tmp_path / ".runtime" / "ComfyUI" / "input" / "video_flow"
    assert not list(stage_root.glob("test-project/*"))


class UnapprovedOriginAdapter(FakeComfyAdapter):
    async def probe(self) -> ProbeResult:
        return ProbeResult(
            configured=True,
            base_url_origin="https://example.invalid",
            available_nodes=frozenset(
                {"MiniMaxH3KeyNode", "MiniMaxH3TextToVideoNode", "SaveVideo"}
            ),
        )


class MissingCredentialAdapter(FakeComfyAdapter):
    async def probe(self) -> ProbeResult:
        return ProbeResult(
            configured=False,
            base_url_origin="https://metaso.cn",
            available_nodes=frozenset(
                {"MiniMaxH3KeyNode", "MiniMaxH3TextToVideoNode", "SaveVideo"}
            ),
        )


class QueueRejectedAdapter(FakeComfyAdapter):
    async def render(self, workflow, run_id):
        del workflow, run_id
        self.submission_count += 1
        if False:
            yield RenderEvent(JobStatus.QUEUED)
        raise queue_rejected("Synthetic queue rejection.")


class TimeoutAdapter(FakeComfyAdapter):
    async def render(self, workflow, run_id):
        del workflow, run_id
        self.submission_count += 1
        yield RenderEvent(JobStatus.QUEUED, prompt_id="timeout-prompt")
        yield RenderEvent(JobStatus.RUNNING, prompt_id="timeout-prompt")
        yield RenderEvent(JobStatus.TIMED_OUT, prompt_id="timeout-prompt")


class FailedRecoveryAdapter(FakeComfyAdapter):
    async def recover(self, prompt_id):
        return RenderEvent(JobStatus.FAILED, prompt_id=prompt_id)


async def test_unapproved_h3_origin_stops_before_submission(
    tmp_path, valid_script_data, write_script
):
    adapter = UnapprovedOriginAdapter()

    with pytest.raises(VideoFlowError) as raised:
        await render_script(
            write_script(valid_script_data),
            adapter=adapter,
            repo_root=tmp_path,
            confirm_cost=True,
        )

    assert raised.value.error_type == "/errors/endpoint-not-approved"
    assert raised.value.run_id
    assert adapter.submission_count == 0


async def test_missing_credential_is_not_reported_as_secret_scan_hit(
    tmp_path, valid_script_data, write_script
):
    adapter = MissingCredentialAdapter()

    with pytest.raises(VideoFlowError) as raised:
        await render_script(
            write_script(valid_script_data),
            adapter=adapter,
            repo_root=tmp_path,
            confirm_cost=True,
        )

    record = json.loads(
        (
            tmp_path / "projects" / "test-project" / "runs" / raised.value.run_id / "run.json"
        ).read_text()
    )
    assert "EVT:secret_guard_failed" not in {event.get("event") for event in record["events"]}


async def test_secret_scan_hit_stops_before_submission_without_recording_value(
    tmp_path, valid_script_data, write_script, monkeypatch
):
    adapter = FakeComfyAdapter()
    original_builder = service_module.build_workflow
    marker = "synthetic-credential-" + str(uuid.uuid4())

    def unsafe_builder(script, run_id, uploaded_images, staged_media=None):
        workflow = original_builder(script, run_id, uploaded_images, staged_media)
        workflow["1"]["inputs"]["token"] = marker
        return workflow

    monkeypatch.setattr(service_module, "build_workflow", unsafe_builder)

    with pytest.raises(VideoFlowError) as raised:
        await render_script(
            write_script(valid_script_data),
            adapter=adapter,
            repo_root=tmp_path,
            confirm_cost=True,
        )

    record_text = (
        tmp_path / "projects" / "test-project" / "runs" / raised.value.run_id / "run.json"
    ).read_text()
    record = json.loads(record_text)
    failed_event = next(
        event for event in record["events"] if event.get("event") == "EVT:secret_guard_failed"
    )
    assert failed_event["file_path"] == "pending-workflow.json"
    assert marker not in record_text
    assert adapter.submission_count == 0


@pytest.mark.parametrize(
    ("adapter", "error_type", "stored_status"),
    [
        (QueueRejectedAdapter(), "/errors/queue-rejected", "failed"),
        (TimeoutAdapter(), "/errors/render-timeout", "timed_out"),
    ],
)
async def test_render_failures_keep_specific_problem_and_run_id(
    tmp_path, valid_script_data, write_script, adapter, error_type, stored_status
):
    with pytest.raises(VideoFlowError) as raised:
        await render_script(
            write_script(valid_script_data),
            adapter=adapter,
            repo_root=tmp_path,
            confirm_cost=True,
        )

    assert raised.value.error_type == error_type
    assert raised.value.run_id
    problem = raised.value.as_problem()
    assert problem["run_id"] == raised.value.run_id
    record = json.loads(
        (
            tmp_path / "projects" / "test-project" / "runs" / raised.value.run_id / "run.json"
        ).read_text()
    )
    assert record["status"] == stored_status
    failed_event = next(
        event for event in reversed(record["events"]) if event.get("event") == "EVT:render_failed"
    )
    assert failed_event["run_id"] == raised.value.run_id
    assert failed_event["stable_error_type"] == error_type
    assert failed_event["status"] == stored_status


async def test_status_recovery_advances_timed_out_run_without_resubmit(
    tmp_path, valid_script_data, write_script
):
    script = load_script(write_script(valid_script_data))
    store = RunStore(tmp_path, script)
    store.transition(JobStatus.QUEUED, prompt_id="recover-prompt")
    store.transition(JobStatus.RUNNING, prompt_id="recover-prompt")
    store.transition(JobStatus.TIMED_OUT, prompt_id="recover-prompt")
    staged_dir = (
        tmp_path / ".runtime" / "ComfyUI" / "input" / "video_flow" / "test-project" / store.run_id
    )
    staged_dir.mkdir(parents=True)
    (staged_dir / "reference.mp4").write_bytes(b"preserved-until-recovery")
    adapter = FakeComfyAdapter()

    recovered = await recover_run(store.record_path, adapter=adapter)

    assert recovered.status is JobStatus.SUCCEEDED
    assert recovered.as_dict()["prompt_id"] == "recover-prompt"
    assert recovered.as_dict()["artifact"]["size_bytes"] > 0
    assert adapter.submission_count == 0
    assert not staged_dir.exists()


async def test_failed_recovery_cleans_preserved_staging(tmp_path, valid_script_data, write_script):
    script = load_script(write_script(valid_script_data))
    store = RunStore(tmp_path, script)
    store.transition(JobStatus.QUEUED, prompt_id="failed-recovery")
    store.transition(JobStatus.RUNNING, prompt_id="failed-recovery")
    store.transition(JobStatus.TIMED_OUT, prompt_id="failed-recovery")
    staged_dir = (
        tmp_path / ".runtime" / "ComfyUI" / "input" / "video_flow" / "test-project" / store.run_id
    )
    staged_dir.mkdir(parents=True)
    (staged_dir / "reference.mp4").write_bytes(b"preserved-until-recovery")

    recovered = await recover_run(store.record_path, adapter=FailedRecoveryAdapter())

    assert recovered.status is JobStatus.FAILED
    assert not staged_dir.exists()
