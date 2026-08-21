from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Any, Protocol

from .models import JobStatus, ProbeResult, RenderEvent

REQUIRED_NODES = frozenset({"MiniMaxH3KeyNode", "MiniMaxH3TextToVideoNode", "SaveVideo"})


class ComfyAdapter(Protocol):
    async def probe(self) -> ProbeResult: ...

    def render(self, workflow: dict[str, Any], run_id: str) -> AsyncIterator[RenderEvent]: ...


class FakeComfyAdapter:
    """No-network adapter used by tests and the explicit --fake CLI path."""

    def __init__(self) -> None:
        self.submission_count = 0

    async def probe(self) -> ProbeResult:
        return ProbeResult(
            configured=True,
            base_url_origin="https://metaso.cn",
            available_nodes=REQUIRED_NODES,
        )

    async def render(self, workflow: dict[str, Any], run_id: str) -> AsyncIterator[RenderEvent]:
        del workflow
        self.submission_count += 1
        prompt_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"fake:{run_id}"))
        yield RenderEvent(JobStatus.QUEUED, prompt_id=prompt_id)
        yield RenderEvent(JobStatus.RUNNING, prompt_id=prompt_id)
        fake_mp4 = b"\x00\x00\x00\x18ftypmp42video-flow-fake-mp4"
        yield RenderEvent(
            JobStatus.SUCCEEDED,
            prompt_id=prompt_id,
            video_bytes=fake_mp4,
            output_metadata={"source": "fake", "network_requests": 0},
        )
