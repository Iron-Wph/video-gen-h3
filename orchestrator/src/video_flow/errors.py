from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class VideoFlowError(Exception):
    error_type: str
    title: str
    detail: str
    exit_code: int
    extra: dict[str, Any] | None = None
    run_id: str | None = None

    def __str__(self) -> str:
        return self.detail

    def as_problem(self, run_id: str | None = None) -> dict[str, Any]:
        problem: dict[str, Any] = {
            "type": self.error_type,
            "title": self.title,
            "detail": self.detail,
        }
        resolved_run_id = run_id or self.run_id
        if resolved_run_id:
            problem["instance"] = f"/runs/{resolved_run_id}"
            problem["run_id"] = resolved_run_id
        if self.extra:
            problem.update(self.extra)
        return problem


def script_invalid(
    detail: str,
    *,
    project_id: str = "unknown",
    error_path: str = "$",
) -> VideoFlowError:
    extra: dict[str, Any] = {
        "event": "EVT:script_validation_failed",
        "project_id": project_id,
        "error_path": error_path,
    }
    return VideoFlowError(
        "/errors/script-invalid",
        "Video script is invalid",
        detail,
        2,
        extra,
    )


def cost_confirmation_required() -> VideoFlowError:
    return VideoFlowError(
        "/errors/cost-confirmation-required",
        "Paid generation confirmation is required",
        "No workflow was submitted. Re-run with --confirm-cost after reviewing the prompt.",
        3,
    )


def node_incompatible(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/node-incompatible",
        "ComfyUI node contract is incompatible",
        detail,
        11,
    )


def render_failed(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/render-failed",
        "Video generation failed",
        detail,
        20,
    )


def queue_rejected(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/queue-rejected",
        "ComfyUI rejected the workflow",
        detail,
        12,
    )


def render_timeout(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/render-timeout",
        "Video generation timed out",
        detail,
        21,
    )


def output_missing(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/output-missing",
        "ComfyUI produced no downloadable video",
        detail,
        22,
    )


def reference_invalid(detail: str, *, error_path: str = "$.inputs") -> VideoFlowError:
    return VideoFlowError(
        "/errors/reference-invalid",
        "Reference image is invalid",
        detail,
        23,
        {"error_path": error_path},
    )


def reference_upload_failed(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/reference-upload-failed",
        "Reference image upload failed",
        detail,
        24,
    )


def media_invalid(detail: str, *, error_path: str = "$.inputs") -> VideoFlowError:
    return VideoFlowError(
        "/errors/media-invalid",
        "Reference media is invalid",
        detail,
        25,
        {"error_path": error_path},
    )


def media_stage_failed(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/media-stage-failed",
        "Reference media staging failed",
        detail,
        26,
    )


def keyframe_approval_required(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/keyframe-approval-required",
        "A current keyframe approval is required",
        detail,
        27,
    )


def project_invalid(detail: str, *, error_path: str = "$") -> VideoFlowError:
    return VideoFlowError(
        "/errors/project-invalid",
        "Video production project is invalid",
        detail,
        30,
        {"error_path": error_path},
    )


def shot_not_ready(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/shot-not-ready",
        "Shot is not ready to render",
        detail,
        31,
    )


def template_unsafe(detail: str) -> VideoFlowError:
    return VideoFlowError(
        "/errors/template-unsafe",
        "Project template is unsafe",
        detail,
        32,
    )


def assembly_source_invalid(
    detail: str,
    *,
    assembly_id: str | None = None,
) -> VideoFlowError:
    return VideoFlowError(
        "/errors/assembly-source-invalid",
        "Assembly source is invalid",
        detail,
        40,
        {"assembly_id": assembly_id} if assembly_id else None,
    )


def assembly_failed(
    detail: str,
    *,
    assembly_id: str | None = None,
) -> VideoFlowError:
    return VideoFlowError(
        "/errors/assembly-failed",
        "Local video assembly failed",
        detail,
        41,
        {"assembly_id": assembly_id} if assembly_id else None,
    )


def comfy_unreachable() -> VideoFlowError:
    return VideoFlowError(
        "/errors/comfy-unreachable",
        "Local ComfyUI is unreachable",
        "The loopback ComfyUI connection failed; no automatic resubmission occurred.",
        10,
    )
