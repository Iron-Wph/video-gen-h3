from __future__ import annotations

from pathlib import Path
from typing import Any

from .adapters import REQUIRED_NODES, ComfyAdapter
from .errors import VideoFlowError, cost_confirmation_required, node_incompatible, render_failed
from .models import JobStatus, VideoScript
from .schema import load_script
from .store import RunStore
from .workflow import build_t2v_workflow


def script_summary(script: VideoScript) -> dict[str, Any]:
    return {
        "project_id": script.project_id,
        "title": script.title,
        "prompt": script.prompt,
        **script.public_spec(),
    }


async def render_script(
    script_path: Path,
    *,
    adapter: ComfyAdapter,
    repo_root: Path,
    confirm_cost: bool,
) -> RunStore:
    script = load_script(script_path)
    store = RunStore(repo_root, script)
    try:
        probe = await adapter.probe()
        missing = REQUIRED_NODES - probe.available_nodes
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
        if not confirm_cost:
            raise cost_confirmation_required()

        workflow = build_t2v_workflow(script, store.run_id)
        async for event in adapter.render(workflow, store.run_id):
            if event.status is JobStatus.QUEUED:
                store.transition(JobStatus.QUEUED, prompt_id=event.prompt_id)
            elif event.status is JobStatus.RUNNING:
                store.transition(JobStatus.RUNNING, prompt_id=event.prompt_id)
            elif event.status is JobStatus.SUCCEEDED:
                if not event.video_bytes:
                    store.transition(
                        JobStatus.FAILED,
                        prompt_id=event.prompt_id,
                        error={"type": "/errors/output-missing"},
                    )
                    raise render_failed("ComfyUI reported success without a video output.")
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
                raise render_failed(event.error_detail or f"Render ended as {event.status}.")
        if store.status is not JobStatus.SUCCEEDED:
            raise render_failed("ComfyUI event stream ended before a terminal result.")
        return store
    except VideoFlowError:
        raise
    except Exception as exc:
        if store.status in {JobStatus.PREPARED, JobStatus.QUEUED, JobStatus.RUNNING}:
            store.transition(JobStatus.FAILED, error={"type": "/errors/render-failed"})
        raise render_failed(str(exc)) from exc
