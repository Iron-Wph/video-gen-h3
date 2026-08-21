"""Build the minimal ComfyUI API-format graph for one text-to-video run."""

from __future__ import annotations

from typing import Any

from .models import VideoScript


def build_t2v_workflow(script: VideoScript, run_id: str) -> dict[str, Any]:
    filename_prefix = f"video_flow/{script.project_id}/{run_id}/{script.output_name[:-4]}"
    return {
        "1": {
            "class_type": "MiniMaxH3KeyNode",
            "inputs": {
                "base_url": "",
                "token": "",
            },
        },
        "2": {
            "class_type": "MiniMaxH3TextToVideoNode",
            "inputs": {
                "key": ["1", 0],
                "prompt": script.prompt,
                "resolution": script.resolution,
                "ratio": script.ratio,
                "duration": script.duration_seconds,
                "seed": 42,
                "watermark": script.watermark,
            },
        },
        "3": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["2", 0],
                "filename_prefix": filename_prefix,
                "format": "auto",
                "codec": "auto",
            },
        },
    }
