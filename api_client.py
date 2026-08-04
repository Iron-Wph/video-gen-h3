import asyncio
import json
import logging
import time
from io import BytesIO

import aiohttp

from comfy.model_management import processing_interrupted
from comfy_api_nodes.util import download_url_to_video_output
from comfy_api.latest import IO

logger = logging.getLogger(__name__)

# Endpoint paths, relative to the base_url configured on the Key node.
# Standard MiniMax H3 API: file upload is v1, generation is v2.
PATH_UPLOAD = "/v1/files/upload"
PATH_CREATE = "/v2/video_generation"
PATH_QUERY = "/v2/query/video_generation"  # appended with /{task_id}

MODEL_ID = "MiniMax-H3"
POLL_INTERVAL = 10.0
POLL_TIMEOUT = 1800.0  # 30 min hard cap
SUCCESS_STATUSES = {"success", "succeeded", "completed", "done"}
FAILED_STATUSES = {"failed", "fail", "cancelled", "canceled", "expired", "error"}


class MinimaxH3Key:
    """Credential bundle produced by the MiniMaxH3KeyNode and consumed by the
    generation nodes. Carries the base_url of the H3 service and the bearer token."""

    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip("/")
        self.token = token


def _auth_headers(key: MinimaxH3Key) -> dict[str, str]:
    if not key or not key.token:
        raise ValueError("MiniMax H3 token is missing. Connect a MiniMax H3 API Key node.")
    return {"Authorization": f"Bearer {key.token}"}


async def _post_json(key: MinimaxH3Key, path: str, payload: dict) -> dict:
    url = key.base_url + path
    headers = _auth_headers(key)
    headers["Content-Type"] = "application/json"
    timeout = aiohttp.ClientTimeout(total=600)
    async with aiohttp.ClientSession(timeout=timeout) as sess:
        async with sess.post(url, headers=headers, data=json.dumps(payload)) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(f"MiniMax H3 POST {path} failed (HTTP {resp.status}): {text}")
            return json.loads(text)


async def _get_json(key: MinimaxH3Key, path: str) -> dict:
    url = key.base_url + path
    headers = _auth_headers(key)
    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout) as sess:
        async with sess.get(url, headers=headers) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(f"MiniMax H3 GET {path} failed (HTTP {resp.status}): {text}")
            return json.loads(text)


async def upload_file(key: MinimaxH3Key, data: BytesIO, filename: str, purpose: str = "video_generation_input") -> str:
    """Upload a single file (image/video/audio) and return a URL usable in the
    v2 content array. Prefers mm_file://{file_id} (documented by the v2 API),
    falling back to the download_url."""
    data.seek(0)
    form = aiohttp.FormData()
    form.add_field("purpose", purpose)
    form.add_field("file", data, filename=filename, content_type="application/octet-stream")
    url = key.base_url + PATH_UPLOAD
    headers = _auth_headers(key)
    timeout = aiohttp.ClientTimeout(total=600)
    async with aiohttp.ClientSession(timeout=timeout) as sess:
        async with sess.post(url, headers=headers, data=form) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(f"MiniMax H3 file upload failed (HTTP {resp.status}): {text}")
            result = json.loads(text)
    base_resp = result.get("base_resp") or {}
    if base_resp.get("status_code", 0) != 0:
        raise RuntimeError(f"MiniMax H3 file upload rejected: {base_resp.get('status_msg', base_resp)}")
    file_info = result.get("file") or {}
    file_id = file_info.get("file_id")
    if file_id is not None:
        return f"mm_file://{file_id}"
    download_url = file_info.get("download_url")
    if download_url:
        return download_url
    raise RuntimeError(f"MiniMax H3 file upload returned no file_id or download_url: {result}")


async def create_task(
    key: MinimaxH3Key,
    content: list,
    resolution: str,
    duration: int,
    ratio: str | None,
    seed: int,
    watermark: bool,
) -> str:
    # Build payload with only the fields documented by the v2 H3 API.
    # seed is accepted by the node but not sent (the v2 API has no seed field).
    content_items = [json.loads(c.model_dump_json(exclude_none=True)) for c in content]
    payload = {
        "model": MODEL_ID,
        "content": content_items,
        "resolution": resolution,
        "duration": duration,
    }
    if ratio is not None:
        payload["ratio"] = ratio
    if watermark:
        payload["aigc_watermark"] = True
    result = await _post_json(key, PATH_CREATE, payload)
    task_id = result.get("task_id")
    if not task_id:
        raise RuntimeError(f"MiniMax H3 create task returned no task_id: {result}")
    logger.info("MiniMax H3 task created: %s", task_id)
    return task_id


async def poll_task(key: MinimaxH3Key, task_id: str) -> str:
    deadline = time.monotonic() + POLL_TIMEOUT
    while time.monotonic() < deadline:
        if processing_interrupted():
            raise RuntimeError("MiniMax H3 generation interrupted by user.")
        result = await _get_json(key, f"{PATH_QUERY}/{task_id}")
        task = result.get("task") or {}
        status = str(task.get("status", "")).lower()
        content = task.get("content") or {}
        video_url = content.get("url")
        if video_url:
            return video_url
        if status in FAILED_STATUSES:
            err = task.get("error") or {}
            raise RuntimeError(f"MiniMax H3 task {task_id} failed: {err.get('message', status)}")
        if status in SUCCESS_STATUSES:
            raise RuntimeError(f"MiniMax H3 task {task_id} succeeded but no video url: {result}")
        logger.info("MiniMax H3 task %s status: %s", task_id, status or "queued")
        await asyncio.sleep(POLL_INTERVAL)
    raise RuntimeError(f"MiniMax H3 task {task_id} timed out after {POLL_TIMEOUT:.0f}s.")


async def run_task(
    key: MinimaxH3Key,
    content: list,
    resolution: str,
    duration: int,
    ratio: str | None,
    seed: int,
    watermark: bool,
) -> IO.NodeOutput:
    task_id = await create_task(key, content, resolution, duration, ratio, seed, watermark)
    video_url = await poll_task(key, task_id)
    return IO.NodeOutput(await download_url_to_video_output(video_url))
