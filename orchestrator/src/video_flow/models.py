from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any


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

    @classmethod
    def from_mapping(cls, value: dict[str, Any]) -> VideoScript:
        return cls(**value)

    def public_spec(self) -> dict[str, Any]:
        return {
            "duration_seconds": self.duration_seconds,
            "ratio": self.ratio,
            "resolution": self.resolution,
            "watermark": self.watermark,
            "output_name": self.output_name,
        }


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
