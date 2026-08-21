"""Capture MiniMax H3 reference payloads without network or paid submission."""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import sys
import types
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--comfy-root", type=Path, required=True)
    return parser.parse_args()


async def verify(repo_root: Path, comfy_root: Path) -> dict[str, Any]:
    sys.path.insert(0, str(comfy_root.resolve()))
    package = types.ModuleType("minimax_h3_payload_verify")
    package.__path__ = [str(repo_root.resolve())]
    sys.modules[package.__name__] = package

    nodes = importlib.import_module(f"{package.__name__}.nodes")
    api_client = importlib.import_module(f"{package.__name__}.api_client")
    torch = importlib.import_module("torch")

    payloads: list[dict[str, Any]] = []
    uploads: list[dict[str, Any]] = []
    upload_counts = {"image": 0, "video": 0, "audio": 0}

    async def capture_upload(
        _key: object,
        data: object,
        filename: str,
        purpose: str = "video_generation_input",
    ) -> str:
        data.seek(0)
        body = data.read()
        suffix = Path(filename).suffix.lower()
        if suffix == ".mp4":
            kind = "video"
        elif suffix == ".mp3":
            kind = "audio"
        else:
            kind = "image"
        upload_counts[kind] += 1
        uploads.append(
            {
                "kind": kind,
                "filename": filename,
                "purpose": purpose,
                "size_bytes": len(body),
                "header_hex": body[:12].hex(),
            }
        )
        if not body:
            raise AssertionError(
                f"The real {kind} conversion produced no upload bytes."
            )
        return f"mm_file://verified-{kind}-{upload_counts[kind]}"

    async def fake_post_json(_key: object, path: str, payload: dict[str, Any]) -> dict:
        payloads.append({"path": path, "payload": payload})
        return {"task_id": f"verified-task-{len(payloads)}"}

    async def capture_run_task(
        key: object,
        content: list[object],
        resolution: str,
        duration: int,
        ratio: str | None,
        seed: int,
        watermark: bool,
    ) -> str:
        return await api_client.create_task(
            key,
            content,
            resolution,
            duration,
            ratio,
            seed,
            watermark,
        )

    nodes.upload_file = capture_upload
    nodes.run_task = capture_run_task
    api_client._post_json = fake_post_json

    key = api_client.MinimaxH3Key("https://metaso.cn/api/minimax", "synthetic-not-sent")
    image = torch.zeros((1, 720, 1280, 3), dtype=torch.float32)

    class FakeVideo:
        def __init__(self) -> None:
            self.save_calls: list[dict[str, str]] = []

        @staticmethod
        def get_frame_rate() -> float:
            return 24.0

        @staticmethod
        def get_duration() -> float:
            return 3.0

        def save_to(self, output: object, *, format: object, codec: object) -> None:
            self.save_calls.append({"format": str(format), "codec": str(codec)})
            output.write(b"\x00\x00\x00\x18ftypmp42verified-video-upload")

    audio = {"waveform": torch.zeros((1, 1, 48_000)), "sample_rate": 16_000}
    video = FakeVideo()

    await nodes.MiniMaxH3FirstLastFrameNode.execute(
        key,
        "A locked opening frame animates into a dance.",
        image,
        "768P",
        5,
        42,
        False,
    )
    await nodes.MiniMaxH3ReferenceToVideoNode.execute(
        key,
        "Image 1 locks identity. Image 2 locks composition.",
        "768P",
        "16:9",
        5,
        42,
        False,
        reference_images={"image_0": image, "image_1": image},
    )
    await nodes.MiniMaxH3ReferenceToVideoNode.execute(
        key,
        "Video 1 controls movement. Audio 1 controls timing.",
        "768P",
        "16:9",
        5,
        42,
        False,
        reference_videos={"video_0": video},
        reference_audios={"audio_0": audio},
    )

    if len(payloads) != 3:
        raise AssertionError(f"Expected three captured payloads, got {len(payloads)}")
    first_content = payloads[0]["payload"]["content"]
    reference_content = payloads[1]["payload"]["content"]
    media_content = payloads[2]["payload"]["content"]
    expected_path = api_client.PATH_CREATE
    if any(item["path"] != expected_path for item in payloads):
        raise AssertionError("A captured task used an unexpected API path.")
    if first_content[1] != {
        "type": "image_url",
        "image_url": {"url": "mm_file://verified-image-1"},
        "role": "first_frame",
    }:
        raise AssertionError(f"First-frame payload mismatch: {first_content[1]}")
    reference_items = reference_content[1:]
    if [item.get("role") for item in reference_items] != [
        "reference_image",
        "reference_image",
    ]:
        raise AssertionError(f"Reference roles mismatch: {reference_items}")
    if [item["image_url"]["url"] for item in reference_items] != [
        "mm_file://verified-image-2",
        "mm_file://verified-image-3",
    ]:
        raise AssertionError(f"Reference order mismatch: {reference_items}")
    if media_content[1] != {
        "type": "video_url",
        "video_url": {"url": "mm_file://verified-video-1"},
        "role": "reference_video",
    }:
        raise AssertionError(f"Reference video payload mismatch: {media_content[1]}")
    if media_content[2] != {
        "type": "audio_url",
        "audio_url": {"url": "mm_file://verified-audio-1"},
        "role": "reference_audio",
    }:
        raise AssertionError(f"Reference audio payload mismatch: {media_content[2]}")
    if len(video.save_calls) != 1:
        raise AssertionError(
            f"Expected the real video upload path to call save_to once: {video.save_calls}"
        )
    uploaded_kinds = [item["kind"] for item in uploads]
    if uploaded_kinds != ["image", "image", "image", "video", "audio"]:
        raise AssertionError(
            f"Unexpected real conversion/upload order: {uploaded_kinds}"
        )

    return {
        "network_requests": 0,
        "create_path": expected_path,
        "first_frame": first_content[1],
        "reference_images": reference_items,
        "reference_video": media_content[1],
        "reference_audio": media_content[2],
        "uploads": uploads,
        "video_save_calls": video.save_calls,
    }


def main() -> None:
    args = parse_args()
    print(json.dumps(asyncio.run(verify(args.repo_root, args.comfy_root)), indent=2))


if __name__ == "__main__":
    main()
