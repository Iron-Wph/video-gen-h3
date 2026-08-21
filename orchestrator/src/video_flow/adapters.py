from __future__ import annotations

import asyncio
import json
import mimetypes
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlencode, urlsplit, urlunsplit

import aiohttp

from .errors import VideoFlowError, comfy_unreachable, queue_rejected, reference_upload_failed
from .models import JobStatus, ProbeResult, RenderEvent

REQUIRED_NODES = frozenset({"MiniMaxH3KeyNode", "MiniMaxH3TextToVideoNode", "SaveVideo"})
ALL_SUPPORTED_NODES = frozenset(
    {
        *REQUIRED_NODES,
        "LoadImage",
        "LoadVideo",
        "LoadAudio",
        "MiniMaxH3FirstLastFrameNode",
        "MiniMaxH3ReferenceToVideoNode",
    }
)


class HistoryUnavailable(RuntimeError):
    pass


class OutputDownloadFailed(RuntimeError):
    pass


class ComfyAdapter(Protocol):
    async def probe(self) -> ProbeResult: ...

    def render(self, workflow: dict[str, Any], run_id: str) -> AsyncIterator[RenderEvent]: ...

    async def recover(self, prompt_id: str) -> RenderEvent | None: ...

    async def upload_image(self, path: Path, *, project_id: str, run_id: str) -> str: ...


class AiohttpComfyAdapter:
    """Loopback-only adapter for ComfyUI's HTTP and WebSocket APIs."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        *,
        render_timeout: float = 1800,
        poll_interval: float = 2,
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
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                object_info = await self._get_json(session, "/object_info")
                health = await self._get_json(session, "/minimax_h3/health")
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise comfy_unreachable() from exc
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
        timeout = aiohttp.ClientTimeout(total=None, connect=5, sock_connect=5, sock_read=5)
        client_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"video-flow:{run_id}"))
        prompt_id: str | None = None
        running_emitted = False

        async with aiohttp.ClientSession(timeout=timeout) as session:
            ws_query = urlencode({"clientId": client_id})
            try:
                websocket = await session.ws_connect(f"{self.ws_url}?{ws_query}")
            except (aiohttp.ClientError, TimeoutError) as exc:
                raise comfy_unreachable() from exc
            async with websocket:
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

            poll_delay = self.poll_interval
            while time.monotonic() < deadline:
                try:
                    recovered = await self._recover_from_history(
                        session, prompt_id, deadline=deadline
                    )
                except HistoryUnavailable:
                    recovered = None
                if recovered is not None:
                    if recovered.status is JobStatus.SUCCEEDED and not running_emitted:
                        running_emitted = True
                        yield RenderEvent(JobStatus.RUNNING, prompt_id=prompt_id)
                    yield recovered
                    return
                await asyncio.sleep(min(poll_delay, max(0, deadline - time.monotonic())))
                poll_delay = min(10, poll_delay * 2.5)

        yield RenderEvent(
            JobStatus.TIMED_OUT,
            prompt_id=prompt_id,
            error_detail="Timed out while waiting for ComfyUI history.",
        )

    async def upload_image(self, path: Path, *, project_id: str, run_id: str) -> str:
        subfolder = f"video_flow/{project_id}/{run_id}"
        form = aiohttp.FormData()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        try:
            with path.open("rb") as image_file:
                form.add_field(
                    "image",
                    image_file,
                    filename=path.name,
                    content_type=content_type,
                )
                form.add_field("type", "input")
                form.add_field("subfolder", subfolder)
                form.add_field("overwrite", "false")
                async with aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(total=120)
                ) as session:
                    async with session.post(f"{self.base_url}/upload/image", data=form) as response:
                        if response.status < 200 or response.status >= 300:
                            raise reference_upload_failed(
                                f"ComfyUI image upload failed with HTTP {response.status}."
                            )
                        payload = await response.json()
        except VideoFlowError:
            raise
        except (OSError, aiohttp.ClientError, TimeoutError) as exc:
            raise reference_upload_failed("ComfyUI image upload failed.") from exc
        if not isinstance(payload, dict):
            raise reference_upload_failed("ComfyUI image upload response is invalid.")
        name = payload.get("name")
        returned_subfolder = payload.get("subfolder")
        upload_type = payload.get("type")
        if (
            not isinstance(name, str)
            or not name
            or Path(name).name != name
            or returned_subfolder != subfolder
            or upload_type != "input"
        ):
            raise reference_upload_failed(
                "ComfyUI image upload returned an unsafe input reference."
            )
        return f"{subfolder}/{name}"

    async def recover(self, prompt_id: str) -> RenderEvent | None:
        timeout = aiohttp.ClientTimeout(total=None, connect=5, sock_connect=5, sock_read=120)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            deadline = time.monotonic() + self.render_timeout
            delay = 2.0
            for attempt in range(3):
                try:
                    return await self._recover_from_history(
                        session,
                        prompt_id,
                        deadline=deadline,
                    )
                except HistoryUnavailable:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(min(delay, self._remaining(deadline)))
                    delay = min(10, delay * 2.5)
        return None

    async def _queue_prompt(
        self,
        session: aiohttp.ClientSession,
        workflow: dict[str, Any],
        client_id: str,
    ) -> str:
        try:
            async with session.post(
                f"{self.base_url}/prompt",
                json={"prompt": workflow, "client_id": client_id},
                timeout=aiohttp.ClientTimeout(total=10),
            ) as response:
                if response.status < 200 or response.status >= 300:
                    raise queue_rejected(
                        f"ComfyUI queue request failed with HTTP {response.status}."
                    )
                payload = await response.json()
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise queue_rejected("ComfyUI queue failed before acknowledgement.") from exc
        if not isinstance(payload, dict):
            raise queue_rejected("ComfyUI queue response is invalid.")
        if payload.get("node_errors"):
            raise queue_rejected("ComfyUI rejected the workflow node contract.")
        prompt_id = payload.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id:
            raise queue_rejected("ComfyUI queue response has no prompt_id.")
        return prompt_id

    async def _recover_from_history(
        self,
        session: aiohttp.ClientSession,
        prompt_id: str,
        *,
        deadline: float,
    ) -> RenderEvent | None:
        try:
            payload = await self._get_json(
                session,
                f"/history/{prompt_id}",
                timeout_seconds=min(5, self._remaining(deadline)),
            )
        except (aiohttp.ClientError, TimeoutError, RuntimeError) as exc:
            raise HistoryUnavailable("ComfyUI history is temporarily unavailable.") from exc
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
            video_bytes = await self._download_output(
                session,
                output_ref,
                deadline=deadline,
            )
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
        self,
        session: aiohttp.ClientSession,
        output_ref: dict[str, str],
        *,
        deadline: float,
    ) -> bytes:
        last_error: Exception | None = None
        for _attempt in range(3):
            try:
                async with session.get(
                    f"{self.base_url}/view",
                    params=output_ref,
                    timeout=aiohttp.ClientTimeout(total=min(120, self._remaining(deadline))),
                ) as response:
                    self._raise_for_status(response, "download output")
                    value = await response.read()
                if not value:
                    raise RuntimeError("ComfyUI returned an empty video output.")
                return value
            except (aiohttp.ClientError, TimeoutError, RuntimeError) as exc:
                last_error = exc
        raise OutputDownloadFailed(
            "ComfyUI output download failed after 3 attempts."
        ) from last_error

    async def _get_json(
        self,
        session: aiohttp.ClientSession,
        path: str,
        *,
        timeout_seconds: float = 5,
    ) -> dict[str, Any]:
        async with session.get(
            f"{self.base_url}{path}",
            timeout=aiohttp.ClientTimeout(total=timeout_seconds),
        ) as response:
            self._raise_for_status(response, f"GET {path}")
            return await response.json()

    @staticmethod
    def _remaining(deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("ComfyUI render deadline was reached.")
        return remaining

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
            for output_key in ("videos", "images"):
                values = node_output.get(output_key)
                if not isinstance(values, list):
                    continue
                for value in values:
                    if not isinstance(value, dict) or not value.get("filename"):
                        continue
                    filename = str(value["filename"])
                    if output_key == "images" and Path(filename).suffix.lower() not in {
                        ".mp4",
                        ".mov",
                        ".mkv",
                        ".webm",
                    }:
                        continue
                    return {
                        "filename": filename,
                        "subfolder": str(value.get("subfolder") or ""),
                        "type": str(value.get("type") or "output"),
                    }
        return None

    @staticmethod
    def _compatible_nodes(object_info: dict[str, Any]) -> frozenset[str]:
        available = {str(name) for name in object_info if name not in ALL_SUPPORTED_NODES}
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
            "LoadImage": {"image"},
            "LoadVideo": {"file"},
            "LoadAudio": {"audio"},
            "MiniMaxH3FirstLastFrameNode": {
                "key",
                "prompt",
                "first_frame",
                "resolution",
                "duration",
                "seed",
                "watermark",
            },
            "MiniMaxH3ReferenceToVideoNode": {
                "key",
                "prompt",
                "resolution",
                "ratio",
                "duration",
                "seed",
                "watermark",
            },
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

    def __init__(self, *, video_bytes: bytes | None = None) -> None:
        self.submission_count = 0
        self.upload_count = 0
        self.uploaded_images: list[bytes] = []
        self.last_workflow: dict[str, Any] | None = None
        self.video_bytes = video_bytes or b"\x00\x00\x00\x18ftypmp42video-flow-fake-mp4"

    async def probe(self) -> ProbeResult:
        return ProbeResult(
            configured=True,
            base_url_origin="https://metaso.cn",
            available_nodes=ALL_SUPPORTED_NODES,
        )

    async def render(self, workflow: dict[str, Any], run_id: str) -> AsyncIterator[RenderEvent]:
        self.last_workflow = workflow
        self.submission_count += 1
        prompt_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"fake:{run_id}"))
        yield RenderEvent(JobStatus.QUEUED, prompt_id=prompt_id)
        yield RenderEvent(JobStatus.RUNNING, prompt_id=prompt_id)
        yield RenderEvent(
            JobStatus.SUCCEEDED,
            prompt_id=prompt_id,
            video_bytes=self.video_bytes,
            output_metadata={"source": "fake", "network_requests": 0},
        )

    async def recover(self, prompt_id: str) -> RenderEvent | None:
        return RenderEvent(
            JobStatus.SUCCEEDED,
            prompt_id=prompt_id,
            video_bytes=b"\x00\x00\x00\x18ftypmp42video-flow-fake-recovery",
            output_metadata={"source": "fake", "network_requests": 0},
        )

    async def upload_image(self, path: Path, *, project_id: str, run_id: str) -> str:
        self.upload_count += 1
        self.uploaded_images.append(path.read_bytes())
        return f"video_flow/{project_id}/{run_id}/{path.name}"
