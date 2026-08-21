from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from aiohttp import web

from video_flow.adapters import (
    REQUIRED_NODES,
    AiohttpComfyAdapter,
    HistoryUnavailable,
    OutputDownloadFailed,
)
from video_flow.errors import VideoFlowError
from video_flow.models import JobStatus, RenderEvent
from video_flow.service import render_script

pytestmark = pytest.mark.integration


async def _serve(app: web.Application) -> AsyncIterator[str]:
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    sockets = site._server.sockets  # noqa: SLF001
    port = sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        await runner.cleanup()


@pytest.fixture
async def fake_comfy() -> AsyncIterator[tuple[str, dict[str, int]]]:
    counters = {"prompt": 0, "history": 0, "view": 0, "upload": 0}
    prompt_id = "local-prompt-1"
    never_completes = False
    transient_history = False
    download_fails = False

    async def object_info(_request: web.Request) -> web.Response:
        required_inputs = {
            "MiniMaxH3KeyNode": {"base_url": [], "token": []},
            "MiniMaxH3TextToVideoNode": {
                name: []
                for name in (
                    "key",
                    "prompt",
                    "resolution",
                    "ratio",
                    "duration",
                    "seed",
                    "watermark",
                )
            },
            "SaveVideo": {
                "video": [],
                "filename_prefix": [],
                "format": [],
                "codec": [],
            },
        }
        return web.json_response(
            {name: {"input": {"required": inputs}} for name, inputs in required_inputs.items()}
        )

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"configured": True, "base_url_origin": "https://metaso.cn"})

    async def websocket(request: web.Request) -> web.WebSocketResponse:
        assert request.query["clientId"]
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.close()
        return ws

    async def prompt(request: web.Request) -> web.Response:
        nonlocal download_fails, never_completes, transient_history
        counters["prompt"] += 1
        payload = await request.json()
        assert payload["client_id"]
        assert payload["prompt"]
        never_completes = any(
            node.get("class_type") == "NeverCompletes" for node in payload["prompt"].values()
        )
        transient_history = any(
            node.get("class_type") == "TransientHistory" for node in payload["prompt"].values()
        )
        download_fails = any(
            node.get("class_type") == "DownloadFails" for node in payload["prompt"].values()
        )
        return web.json_response({"prompt_id": prompt_id, "number": 1, "node_errors": {}})

    async def history(request: web.Request) -> web.Response:
        counters["history"] += 1
        assert request.match_info["prompt_id"] == prompt_id
        if never_completes:
            return web.json_response({})
        if transient_history and counters["history"] == 1:
            return web.json_response({"error": "temporary"}, status=503)
        return web.json_response(
            {
                prompt_id: {
                    "status": {"completed": True, "status_str": "success"},
                    "outputs": {
                        "save": {
                            # ComfyUI v0.30 SaveVideo uses PreviewVideo, whose
                            # history key is named "images" even for MP4 files.
                            "images": [
                                {
                                    "filename": "result.mp4",
                                    "subfolder": "",
                                    "type": "output",
                                }
                            ]
                        }
                    },
                }
            }
        )

    async def view(request: web.Request) -> web.Response:
        counters["view"] += 1
        assert request.query["filename"] == "result.mp4"
        if download_fails:
            return web.json_response({"error": "temporary"}, status=503)
        return web.Response(body=b"\x00\x00\x00\x18ftypmp42integration-video")

    async def upload_image(request: web.Request) -> web.Response:
        counters["upload"] += 1
        reader = await request.multipart()
        received: dict[str, str | bytes] = {}
        while part := await reader.next():
            if part.name == "image":
                received["filename"] = part.filename or ""
                received["image"] = await part.read()
            else:
                received[part.name or ""] = await part.text()
        assert received["image"] == b"reference-image-bytes"
        assert received["type"] == "input"
        assert received["overwrite"] == "false"
        assert received["subfolder"] == "video_flow/test-project/run-upload"
        return web.json_response(
            {
                "name": received["filename"],
                "subfolder": received["subfolder"],
                "type": "input",
            }
        )

    app = web.Application()
    app.router.add_get("/object_info", object_info)
    app.router.add_get("/minimax_h3/health", health)
    app.router.add_get("/ws", websocket)
    app.router.add_post("/prompt", prompt)
    app.router.add_get("/history/{prompt_id}", history)
    app.router.add_get("/view", view)
    app.router.add_post("/upload/image", upload_image)

    async for base_url in _serve(app):
        yield base_url, counters


async def test_probe_reads_nodes_and_redacted_credential_health(fake_comfy):
    base_url, _counters = fake_comfy

    result = await AiohttpComfyAdapter(base_url).probe()

    assert result.available_nodes == REQUIRED_NODES
    assert result.configured is True
    assert result.base_url_origin == "https://metaso.cn"


async def test_websocket_disconnect_recovers_from_history_without_resubmit(fake_comfy):
    base_url, counters = fake_comfy
    adapter = AiohttpComfyAdapter(base_url, render_timeout=1, poll_interval=0.01)

    events = [
        event
        async for event in adapter.render(
            {"1": {"class_type": "SyntheticNode", "inputs": {}}},
            "local-run-1",
        )
    ]

    assert [event.status for event in events] == [
        JobStatus.QUEUED,
        JobStatus.RUNNING,
        JobStatus.SUCCEEDED,
    ]
    assert events[-1].prompt_id == "local-prompt-1"
    assert events[-1].video_bytes
    assert counters == {"prompt": 1, "history": 1, "view": 1, "upload": 0}


async def test_real_adapter_path_writes_one_atomic_artifact(
    fake_comfy, tmp_path, valid_script_data, write_script
):
    base_url, counters = fake_comfy

    store = await render_script(
        write_script(valid_script_data),
        adapter=AiohttpComfyAdapter(base_url, render_timeout=1, poll_interval=0.01),
        repo_root=tmp_path,
        confirm_cost=True,
    )

    record = store.as_dict()
    artifact = store.run_dir / valid_script_data["output_name"]
    assert record["status"] == "succeeded"
    assert [event["status"] for event in record["events"] if "status" in event] == [
        "prepared",
        "queued",
        "running",
        "succeeded",
    ]
    assert artifact.read_bytes().startswith(b"\x00\x00\x00\x18ftyp")
    assert not artifact.with_suffix(".mp4.part").exists()
    assert counters == {"prompt": 1, "history": 1, "view": 1, "upload": 0}


async def test_timeout_keeps_prompt_id_and_does_not_resubmit(fake_comfy):
    base_url, counters = fake_comfy
    adapter = AiohttpComfyAdapter(base_url, render_timeout=0.03, poll_interval=0.01)

    events = [
        event
        async for event in adapter.render(
            {"1": {"class_type": "NeverCompletes", "inputs": {}}},
            "local-timeout-run",
        )
    ]

    assert [event.status for event in events] == [
        JobStatus.QUEUED,
        JobStatus.TIMED_OUT,
    ]
    assert events[-1].prompt_id == "local-prompt-1"
    assert counters["prompt"] == 1
    assert counters["history"] >= 1
    assert counters["view"] == 0


async def test_transient_history_failure_retries_get_without_resubmit(fake_comfy):
    base_url, counters = fake_comfy
    adapter = AiohttpComfyAdapter(base_url, render_timeout=1, poll_interval=0.01)

    events = [
        event
        async for event in adapter.render(
            {"1": {"class_type": "TransientHistory", "inputs": {}}},
            "local-history-retry",
        )
    ]

    assert events[-1].status is JobStatus.SUCCEEDED
    assert counters == {"prompt": 1, "history": 2, "view": 1, "upload": 0}


async def test_download_failure_stops_after_two_retries(fake_comfy):
    base_url, counters = fake_comfy
    adapter = AiohttpComfyAdapter(base_url, render_timeout=1, poll_interval=0.01)

    with pytest.raises(OutputDownloadFailed):
        async for _event in adapter.render(
            {"1": {"class_type": "DownloadFails", "inputs": {}}},
            "local-download-failure",
        ):
            pass

    assert counters == {"prompt": 1, "history": 1, "view": 3, "upload": 0}


async def test_upload_image_sends_exact_bytes_and_returns_safe_load_name(fake_comfy, tmp_path):
    base_url, counters = fake_comfy
    image_path = tmp_path / "reference.png"
    image_path.write_bytes(b"reference-image-bytes")

    uploaded_name = await AiohttpComfyAdapter(base_url).upload_image(
        image_path,
        project_id="test-project",
        run_id="run-upload",
    )

    assert uploaded_name == "video_flow/test-project/run-upload/reference.png"
    assert counters == {"prompt": 0, "history": 0, "view": 0, "upload": 1}


async def test_status_recovery_retries_transient_history(monkeypatch):
    adapter = AiohttpComfyAdapter("http://127.0.0.1:8188")
    calls = 0

    async def recover_once(_session, prompt_id, *, deadline):
        nonlocal calls
        del deadline
        calls += 1
        if calls < 3:
            raise HistoryUnavailable("temporary")
        return RenderEvent(JobStatus.SUCCEEDED, prompt_id=prompt_id, video_bytes=b"video")

    async def no_sleep(_delay):
        return None

    monkeypatch.setattr(adapter, "_recover_from_history", recover_once)
    monkeypatch.setattr(asyncio, "sleep", no_sleep)

    event = await adapter.recover("recover-prompt")

    assert event is not None
    assert event.status is JobStatus.SUCCEEDED
    assert calls == 3


@pytest.mark.parametrize(
    "base_url",
    [
        "https://127.0.0.1:8188",
        "http://example.com:8188",
        "http://127.0.0.1:8188/path",
        "http://user:pass@127.0.0.1:8188",
    ],
)
def test_adapter_rejects_non_plain_loopback_origins(base_url):
    with pytest.raises(ValueError, match="loopback"):
        AiohttpComfyAdapter(base_url)


def test_contract_probe_treats_missing_required_input_as_incompatible():
    object_info = {
        "MiniMaxH3KeyNode": {
            "input": {"required": {"base_url": []}},
        }
    }

    available = AiohttpComfyAdapter._compatible_nodes(object_info)

    assert "MiniMaxH3KeyNode" not in available


async def test_probe_connection_failure_uses_comfy_unreachable_problem():
    with pytest.raises(VideoFlowError) as raised:
        await AiohttpComfyAdapter("http://127.0.0.1:1").probe()

    assert raised.value.error_type == "/errors/comfy-unreachable"
    assert raised.value.exit_code == 10
