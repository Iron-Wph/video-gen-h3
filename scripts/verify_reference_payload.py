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
    upload_index = 0

    async def fake_upload_image(_key: object, _image: object) -> str:
        nonlocal upload_index
        upload_index += 1
        return f"mm_file://verified-image-{upload_index}"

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

    nodes._upload_image = fake_upload_image
    nodes.run_task = capture_run_task
    api_client._post_json = fake_post_json

    key = api_client.MinimaxH3Key("https://metaso.cn/api/minimax", "synthetic-not-sent")
    image = torch.zeros((1, 720, 1280, 3), dtype=torch.float32)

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

    if len(payloads) != 2:
        raise AssertionError(f"Expected two captured payloads, got {len(payloads)}")
    first_content = payloads[0]["payload"]["content"]
    reference_content = payloads[1]["payload"]["content"]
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

    return {
        "network_requests": 0,
        "create_path": expected_path,
        "first_frame": first_content[1],
        "reference_images": reference_items,
    }


def main() -> None:
    args = parse_args()
    print(json.dumps(asyncio.run(verify(args.repo_root, args.comfy_root)), indent=2))


if __name__ == "__main__":
    main()
