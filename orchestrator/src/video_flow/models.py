from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class GenerationMode(StrEnum):
    TEXT_TO_VIDEO = "text_to_video"
    FIRST_LAST_FRAME = "first_last_frame"
    REFERENCE_TO_VIDEO = "reference_to_video"


@dataclass(frozen=True, slots=True)
class ImageAsset:
    path: str
    sha256: str
    purpose: str | None = None


@dataclass(frozen=True, slots=True)
class MediaAsset:
    kind: str
    path: str
    sha256: str
    purpose: str


@dataclass(frozen=True, slots=True)
class VideoInputs:
    first_frame: ImageAsset | None = None
    last_frame: ImageAsset | None = None
    reference_images: tuple[ImageAsset, ...] = ()
    reference_videos: tuple[MediaAsset, ...] = ()
    reference_audios: tuple[MediaAsset, ...] = ()


@dataclass(frozen=True, slots=True)
class VideoScript:
    schema_version: int
    project_id: str
    title: str
    source_idea: str
    prompt: str
    duration_seconds: int
    ratio: str
    resolution: str
    watermark: bool
    output_name: str
    project_shot_id: str | None = None
    generation_mode: GenerationMode = GenerationMode.TEXT_TO_VIDEO
    inputs: VideoInputs = VideoInputs()

    @classmethod
    def from_mapping(cls, value: dict[str, Any]) -> VideoScript:
        normalized = dict(value)
        normalized["generation_mode"] = GenerationMode(
            normalized.pop("generation_mode", GenerationMode.TEXT_TO_VIDEO)
        )
        raw_inputs = normalized.pop("inputs", {}) or {}

        def image_asset(raw: dict[str, Any] | None) -> ImageAsset | None:
            return ImageAsset(**raw) if raw else None

        normalized["inputs"] = VideoInputs(
            first_frame=image_asset(raw_inputs.get("first_frame")),
            last_frame=image_asset(raw_inputs.get("last_frame")),
            reference_images=tuple(
                ImageAsset(**item) for item in raw_inputs.get("reference_images", [])
            ),
            reference_videos=tuple(
                MediaAsset(**item) for item in raw_inputs.get("reference_videos", [])
            ),
            reference_audios=tuple(
                MediaAsset(**item) for item in raw_inputs.get("reference_audios", [])
            ),
        )
        return cls(**normalized)

    def image_assets(self) -> tuple[ImageAsset, ...]:
        if self.generation_mode is GenerationMode.FIRST_LAST_FRAME:
            return tuple(
                asset
                for asset in (self.inputs.first_frame, self.inputs.last_frame)
                if asset is not None
            )
        if self.generation_mode is GenerationMode.REFERENCE_TO_VIDEO:
            return self.inputs.reference_images
        return ()

    def media_assets(self) -> tuple[MediaAsset, ...]:
        if self.generation_mode is GenerationMode.REFERENCE_TO_VIDEO:
            return self.inputs.reference_videos + self.inputs.reference_audios
        return ()

    def public_spec(self) -> dict[str, Any]:
        spec: dict[str, Any] = {
            "duration_seconds": self.duration_seconds,
            "ratio": self.ratio,
            "resolution": self.resolution,
            "watermark": self.watermark,
            "output_name": self.output_name,
            "generation_mode": self.generation_mode,
        }
        if self.project_shot_id is not None:
            spec["project_shot_id"] = self.project_shot_id
        if self.image_assets():
            spec["reference_images"] = [
                {
                    "path": asset.path,
                    "sha256_prefix": asset.sha256[:12],
                    "purpose": asset.purpose,
                }
                for asset in self.image_assets()
            ]
        if self.inputs.reference_videos:
            spec["reference_videos"] = [
                {
                    "path": asset.path,
                    "sha256_prefix": asset.sha256[:12],
                    "purpose": asset.purpose,
                }
                for asset in self.inputs.reference_videos
            ]
        if self.inputs.reference_audios:
            spec["reference_audios"] = [
                {
                    "path": asset.path,
                    "sha256_prefix": asset.sha256[:12],
                    "purpose": asset.purpose,
                }
                for asset in self.inputs.reference_audios
            ]
        return spec


class JobStatus(StrEnum):
    PREPARED = "prepared"
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True, slots=True)
class ProbeResult:
    configured: bool
    base_url_origin: str
    available_nodes: frozenset[str]


@dataclass(frozen=True, slots=True)
class RenderEvent:
    status: JobStatus
    prompt_id: str | None = None
    video_bytes: bytes | None = None
    output_metadata: dict[str, Any] | None = None
    error_detail: str | None = None
