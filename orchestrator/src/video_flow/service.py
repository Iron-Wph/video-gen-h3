from __future__ import annotations

from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .adapters import ComfyAdapter
from .errors import (
    VideoFlowError,
    cost_confirmation_required,
    node_incompatible,
    output_missing,
    render_failed,
    render_timeout,
    shot_not_ready,
)
from .lock import paid_render_lock
from .media import cleanup_staged_media, stage_script_media, staged_media_directory
from .models import JobStatus, VideoScript
from .project import materialize_shot, require_shot_render_ready
from .schema import load_script, resolve_image_asset
from .store import RunStore
from .workflow import build_workflow, required_nodes

APPROVED_H3_ORIGINS = frozenset({"https://metaso.cn"})
_SECRET_FIELD_NAMES = frozenset({"api_key", "apikey", "authorization", "secret", "token"})


def script_summary(script: VideoScript) -> dict[str, Any]:
    return {
        "project_id": script.project_id,
        "title": script.title,
        "prompt": script.prompt,
        **script.public_spec(),
    }


def _secret_field_path(value: object, *, prefix: str) -> str | None:
    if isinstance(value, dict):
        for key, item in value.items():
            field_name = str(key).lower().replace("-", "_")
            item_path = f"{prefix}.{key}"
            if field_name in _SECRET_FIELD_NAMES and item is not None and item != "":
                return item_path
            found = _secret_field_path(item, prefix=item_path)
            if found:
                return found
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found = _secret_field_path(item, prefix=f"{prefix}[{index}]")
            if found:
                return found
    return None


def _scan_submission_payloads(
    script: VideoScript,
    workflow: dict[str, Any],
) -> tuple[int, str | None]:
    payloads = (
        ("script.yaml", asdict(script)),
        ("pending-workflow.json", workflow),
    )
    for file_path, payload in payloads:
        if _secret_field_path(payload, prefix="$"):
            return len(payloads), file_path
    return len(payloads), None


async def render_script(
    script_path: Path,
    *,
    adapter: ComfyAdapter,
    repo_root: Path,
    confirm_cost: bool,
    enforce_paid_lock: bool = False,
    project_shot_id: str | None = None,
) -> RunStore:
    script = load_script(script_path)
    if script.project_shot_id is not None and project_shot_id != script.project_shot_id:
        raise shot_not_ready(
            "A materialized project shot must be rendered with 'project render-shot' so "
            "keyframe approval and shot order are enforced."
        )
    if project_shot_id is not None and script.project_shot_id != project_shot_id:
        raise shot_not_ready("The materialized script does not match the requested project shot.")
    store = RunStore(repo_root, script, shot_id=project_shot_id)
    try:
        probe = await adapter.probe()
        missing = required_nodes(script) - probe.available_nodes
        if missing:
            detail = "Missing required ComfyUI nodes: " + ", ".join(sorted(missing))
            store.transition(JobStatus.FAILED, error={"type": "/errors/node-incompatible"})
            raise node_incompatible(detail)
        if not probe.configured:
            store.transition(JobStatus.FAILED, error={"type": "/errors/secret-missing"})
            raise VideoFlowError(
                "/errors/secret-missing",
                "MiniMax H3 credential is missing",
                "The ComfyUI process reports configured=false.",
                4,
            )
        if probe.base_url_origin not in APPROVED_H3_ORIGINS:
            store.transition(
                JobStatus.FAILED,
                error={"type": "/errors/endpoint-not-approved"},
            )
            raise VideoFlowError(
                "/errors/endpoint-not-approved",
                "MiniMax H3 endpoint is not approved",
                "The configured service origin is not approved for paid submission.",
                5,
            )
        if not confirm_cost:
            raise cost_confirmation_required()
        if project_shot_id:
            store.record_event(
                "EVT:shot_cost_approved",
                project_id=script.project_id,
                shot_id=project_shot_id,
                duration_seconds=script.duration_seconds,
                resolution=script.resolution,
            )

        lock = paid_render_lock(repo_root, store.run_id) if enforce_paid_lock else nullcontext()
        with lock:
            staged_media, staged_dir = stage_script_media(
                repo_root,
                script_path,
                script,
                store.run_id,
            )
            uploaded_images: dict[str, str] = {}
            try:
                for asset in script.image_assets():
                    local_path = resolve_image_asset(script_path, asset)
                    uploaded_images[asset.path] = await adapter.upload_image(
                        local_path,
                        project_id=script.project_id,
                        run_id=store.run_id,
                    )
            except Exception:
                cleanup_staged_media(staged_dir)
                raise
            try:
                workflow = build_workflow(
                    script,
                    store.run_id,
                    uploaded_images,
                    staged_media,
                )
            except Exception:
                cleanup_staged_media(staged_dir)
                raise
            scanned_file_count, secret_file_path = _scan_submission_payloads(script, workflow)
            if secret_file_path:
                store.record_event(
                    "EVT:secret_guard_failed",
                    file_path=secret_file_path,
                )
                cleanup_staged_media(staged_dir)
                raise VideoFlowError(
                    "/errors/secret-guard-failed",
                    "Workflow contains a credential",
                    "No workflow was submitted.",
                    6,
                )
            store.record_event(
                "EVT:secret_guard_passed",
                scanned_file_count=scanned_file_count,
                base_url_origin=probe.base_url_origin,
            )
            try:
                async for event in adapter.render(workflow, store.run_id):
                    if event.status is JobStatus.QUEUED:
                        store.transition(JobStatus.QUEUED, prompt_id=event.prompt_id)
                        if project_shot_id:
                            store.record_event(
                                "EVT:render_queued",
                                project_id=script.project_id,
                                shot_id=project_shot_id,
                                prompt_id=event.prompt_id,
                            )
                    elif event.status is JobStatus.RUNNING:
                        store.transition(JobStatus.RUNNING, prompt_id=event.prompt_id)
                    elif event.status is JobStatus.SUCCEEDED:
                        if not event.video_bytes:
                            store.transition(
                                JobStatus.FAILED,
                                prompt_id=event.prompt_id,
                                error={"type": "/errors/output-missing"},
                            )
                            raise output_missing("ComfyUI reported success without a video output.")
                        artifact = store.write_video(script.output_name, event.video_bytes)
                        if event.output_metadata:
                            artifact["source"] = event.output_metadata.get("source")
                        store.transition(
                            JobStatus.SUCCEEDED,
                            prompt_id=event.prompt_id,
                            artifact=artifact,
                        )
                    elif event.status in {JobStatus.FAILED, JobStatus.TIMED_OUT}:
                        store.transition(
                            event.status,
                            prompt_id=event.prompt_id,
                            error={
                                "type": (
                                    "/errors/render-timeout"
                                    if event.status is JobStatus.TIMED_OUT
                                    else "/errors/render-failed"
                                )
                            },
                        )
                        detail = event.error_detail or f"Render ended as {event.status}."
                        if event.status is JobStatus.TIMED_OUT:
                            raise render_timeout(detail)
                        raise render_failed(detail)
            finally:
                if store.status is not JobStatus.TIMED_OUT:
                    cleanup_staged_media(staged_dir)
        if store.status is not JobStatus.SUCCEEDED:
            raise render_failed("ComfyUI event stream ended before a terminal result.")
        return store
    except VideoFlowError as exc:
        if store.status is JobStatus.PREPARED and exc.error_type != (
            "/errors/cost-confirmation-required"
        ):
            store.transition(JobStatus.FAILED, error={"type": exc.error_type})
        exc.run_id = store.run_id
        raise
    except Exception as exc:
        if store.status in {JobStatus.PREPARED, JobStatus.QUEUED, JobStatus.RUNNING}:
            store.transition(JobStatus.FAILED, error={"type": "/errors/render-failed"})
        error = render_failed(str(exc))
        error.run_id = store.run_id
        raise error from exc


async def render_project_shot(
    project_path: Path,
    shot_id: str,
    *,
    adapter: ComfyAdapter,
    repo_root: Path,
    confirm_cost: bool,
    enforce_paid_lock: bool = False,
) -> RunStore:
    require_shot_render_ready(project_path, shot_id, repo_root=repo_root)
    script_path = materialize_shot(project_path, shot_id)
    return await render_script(
        script_path,
        adapter=adapter,
        repo_root=repo_root,
        confirm_cost=confirm_cost,
        enforce_paid_lock=enforce_paid_lock,
        project_shot_id=shot_id,
    )


async def recover_run(record_path: Path, *, adapter: ComfyAdapter) -> RunStore:
    store = RunStore.open(record_path)
    if store.status is not JobStatus.TIMED_OUT:
        return store
    record = store.as_dict()
    staged_dir = _recovery_staged_directory(store, record)
    prompt_id = record.get("prompt_id")
    if not isinstance(prompt_id, str) or not prompt_id:
        error = render_failed("Timed-out run has no prompt_id for history recovery.")
        error.run_id = store.run_id
        raise error
    try:
        event = await adapter.recover(prompt_id)
    except Exception as exc:
        error = render_failed("ComfyUI history recovery failed without resubmitting.")
        error.run_id = store.run_id
        raise error from exc
    if event is None:
        return store
    if event.status is JobStatus.FAILED:
        store.transition(
            JobStatus.FAILED,
            prompt_id=prompt_id,
            error={"type": "/errors/render-failed"},
        )
        cleanup_staged_media(staged_dir)
        return store
    if event.status is not JobStatus.SUCCEEDED or not event.video_bytes:
        error = output_missing("Recovered history has no downloadable video output.")
        error.run_id = store.run_id
        raise error
    output_name = str(record["spec"]["output_name"])
    if Path(output_name).name != output_name or not output_name.endswith(".mp4"):
        error = output_missing("Recovered run has an invalid local output name.")
        error.run_id = store.run_id
        raise error
    artifact = store.write_video(output_name, event.video_bytes)
    if event.output_metadata:
        artifact["source"] = event.output_metadata.get("source")
    store.transition(JobStatus.SUCCEEDED, prompt_id=prompt_id, artifact=artifact)
    cleanup_staged_media(staged_dir)
    return store


def _recovery_staged_directory(store: RunStore, record: dict[str, Any]) -> Path | None:
    project_id = record.get("project_id")
    source = store.record_path.resolve()
    if (
        not isinstance(project_id, str)
        or source.name != "run.json"
        or len(source.parents) < 5
        or source.parents[0].name != store.run_id
        or source.parents[1].name != "runs"
        or source.parents[2].name != project_id
        or source.parents[3].name != "projects"
    ):
        return None
    return staged_media_directory(source.parents[4], project_id, store.run_id)
