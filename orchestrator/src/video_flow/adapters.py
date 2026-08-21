from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any, Protocol
from urllib.parse import urlencode, urlsplit, urlunsplit

import aiohttp

from .models import JobStatus, ProbeResult, RenderEvent

REQUIRED_NODES = frozenset({"MiniMaxH3KeyNode", "MiniMaxH3TextToVideoNode", "SaveVideo"})


class ComfyAdapter(Protocol):
    async def probe(self) -> ProbeResult: ...

    def render(self, workflow: dict[str, Any], run_id: str) -> AsyncIterator[RenderEvent]: ...


class AiohttpComfyAdapter:
    """Loopback-only adapter for ComfyUI's HTTP and WebSocket APIs."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        *,
        render_timeout: float = 1800,
        poll_interval: float = 1,
    ) -> None:
        parsed = urlsplit(base_url.rstrip("/"))
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("ComfyUI URL must be a plain loopback HTTP origin.")
        if render_timeout <= 0 or poll_interval <= 0:
            raise ValueError("ComfyUI timeouts must be positive.")
        self.base_url = urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))
        self.ws_url = urlunsplit(("ws", parsed.netloc, "/ws", "", ""))
        self.render_timeout = render_timeout
        self.poll_interval = poll_interval

    async def probe(self) -> ProbeResult:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            object_info = await self._get_json(session, "/object_info")
            health = await self._get_json(session, "/minimax_h3/health")
        if not isinstance(object_info, dict) or not isinstance(health, dict):
            raise RuntimeError("ComfyUI probe returned an invalid payload.")
        compatible_nodes = self._compatible_nodes(object_info)
        return ProbeResult(
            configured=health.get("configured") is True,
            base_url_origin=str(health.get("base_url_origin") or ""),
            available_nodes=compatible_nodes,
        )

    async def render(self, workflow: dict[str, Any], run_id: str) -> AsyncIterator[RenderEvent]:
        deadline = time.monotonic() + self.render_timeout
        timeout = aiohttp.ClientTimeout(total=None, connect=5, sock_connect=5)
        client_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"video-flow:{run_id}"))
        prompt_id: str | None = None
        running_emitted = False

        async with aiohttp.ClientSession(timeout=timeout) as session:
            ws_query = urlencode({"clientId": client_id})
            async with session.ws_connect(f"{self.ws_url}?{ws_query}") as websocket:
                prompt_id = await self._queue_prompt(session, workflow, client_id)
                yield RenderEvent(JobStatus.QUEUED, prompt_id=prompt_id)

                while time.monotonic() < deadline and not websocket.closed:
                    remaining = deadline - time.monotonic()
                    try:
                        message = await websocket.receive(timeout=min(1.0, remaining))
                    except TimeoutError:
                        break
                    if message.type is not aiohttp.WSMsgType.TEXT:
                        if message.type in {
                            aiohttp.WSMsgType.CLOSE,
                            aiohttp.WSMsgType.CLOSED,
                            aiohttp.WSMsgType.ERROR,
                        }:
                            break
                        continue
                    event_type, data = self._parse_ws_message(message.data)
                    if data.get("prompt_id") != prompt_id:
                        continue
                    if event_type == "execution_start" and not running_emitted:
                        running_emitted = True
                        yield RenderEvent(JobStatus.RUNNING, prompt_id=prompt_id)
                    elif event_type == "execution_error":
                        yield RenderEvent(
                            JobStatus.FAILED,
                            prompt_id=prompt_id,
                            error_detail=str(
                                data.get("exception_message") or "ComfyUI execution failed."
                            ),
                        )
                        return
                    elif event_type == "executing" and data.get("node") is None:
                        break

            while time.monotonic() < deadline:
                recovered = await self._recover_from_history(session, prompt_id)
                if recovered is not None:
                    if recovered.status is JobStatus.SUCCEEDED and not running_emitted:
                        running_emitted = True
                        yield RenderEvent(JobStatus.RUNNING, prompt_id=prompt_id)
                    yield recovered
                    return
                await asyncio.sleep(min(self.poll_interval, max(0, deadline - time.monotonic())))

        yield RenderEvent(
            JobStatus.TIMED_OUT,
            prompt_id=prompt_id,
            error_detail="Timed out while waiting for ComfyUI history.",
        )

    async def _queue_prompt(
        self,
        session: aiohttp.ClientSession,
        workflow: dict[str, Any],
        client_id: str,
    ) -> str:
        async with session.post(
            f"{self.base_url}/prompt",
            json={"prompt": workflow, "client_id": client_id},
        ) as response:
            self._raise_for_status(response, "queue prompt")
            payload = await response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("ComfyUI queue response is invalid.")
        if payload.get("node_errors"):
            raise RuntimeError("ComfyUI rejected the workflow node contract.")
        prompt_id = payload.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id:
            raise RuntimeError("ComfyUI queue response has no prompt_id.")
        return prompt_id

    async def _recover_from_history(
        self, session: aiohttp.ClientSession, prompt_id: str
    ) -> RenderEvent | None:
        payload = await self._get_json(session, f"/history/{prompt_id}")
        if not isinstance(payload, dict):
            raise RuntimeError("ComfyUI history response is invalid.")
        entry = payload.get(prompt_id)
        if not isinstance(entry, dict):
            return None
        status = entry.get("status")
        if isinstance(status, dict) and status.get("status_str") in {"error", "failed"}:
            return RenderEvent(
                JobStatus.FAILED,
                prompt_id=prompt_id,
                error_detail="ComfyUI history reports execution failure.",
            )
        output_ref = self._find_video_output(entry.get("outputs"))
        if output_ref is not None:
            video_bytes = await self._download_output(session, output_ref)
            return RenderEvent(
                JobStatus.SUCCEEDED,
                prompt_id=prompt_id,
                video_bytes=video_bytes,
                output_metadata={"source": "comfyui", **output_ref},
            )
        if isinstance(status, dict) and status.get("completed") is True:
            return RenderEvent(
                JobStatus.FAILED,
                prompt_id=prompt_id,
                error_detail="ComfyUI completed without a video output.",
            )
        return None

    async def _download_output(
        self, session: aiohttp.ClientSession, output_ref: dict[str, str]
    ) -> bytes:
        async with session.get(f"{self.base_url}/view", params=output_ref) as response:
            self._raise_for_status(response, "download output")
            value = await response.read()
        if not value:
            raise RuntimeError("ComfyUI returned an empty video output.")
        return value

    async def _get_json(self, session: aiohttp.ClientSession, path: str) -> dict[str, Any]:
        async with session.get(f"{self.base_url}{path}") as response:
            self._raise_for_status(response, f"GET {path}")
            return await response.json()

    @staticmethod
    def _raise_for_status(response: aiohttp.ClientResponse, operation: str) -> None:
        if response.status < 200 or response.status >= 300:
            raise RuntimeError(f"ComfyUI {operation} failed with HTTP {response.status}.")

    @staticmethod
    def _parse_ws_message(raw: str) -> tuple[str, dict[str, Any]]:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return "", {}
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
            return "", {}
        return str(payload.get("type") or ""), payload["data"]

    @staticmethod
    def _find_video_output(outputs: Any) -> dict[str, str] | None:
        if not isinstance(outputs, dict):
            return None
        for node_output in outputs.values():
            if not isinstance(node_output, dict):
                continue
            videos = node_output.get("videos")
            if not isinstance(videos, list):
                continue
            for value in videos:
                if not isinstance(value, dict) or not value.get("filename"):
                    continue
                return {
                    "filename": str(value["filename"]),
                    "subfolder": str(value.get("subfolder") or ""),
                    "type": str(value.get("type") or "output"),
                }
        return None

    @staticmethod
    def _compatible_nodes(object_info: dict[str, Any]) -> frozenset[str]:
        available = {str(name) for name in object_info if name not in REQUIRED_NODES}
        expected_inputs = {
            "MiniMaxH3KeyNode": {"base_url", "token"},
            "MiniMaxH3TextToVideoNode": {
                "key",
                "prompt",
                "resolution",
                "ratio",
                "duration",
                "seed",
                "watermark",
            },
            "SaveVideo": {"video", "filename_prefix", "format", "codec"},
        }
        for name, expected in expected_inputs.items():
            node = object_info.get(name)
            if not isinstance(node, dict):
                continue
            inputs = node.get("input")
            required = inputs.get("required") if isinstance(inputs, dict) else None
            if isinstance(required, dict) and expected <= required.keys():
                available.add(name)
        return frozenset(available)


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
