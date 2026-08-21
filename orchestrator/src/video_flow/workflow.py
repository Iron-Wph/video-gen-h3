"""Build ComfyUI API-format graphs for one validated video run."""

from __future__ import annotations

from typing import Any

from .models import GenerationMode, VideoScript


def required_nodes(script: VideoScript) -> frozenset[str]:
    generation_node = {
        GenerationMode.TEXT_TO_VIDEO: "MiniMaxH3TextToVideoNode",
        GenerationMode.FIRST_LAST_FRAME: "MiniMaxH3FirstLastFrameNode",
        GenerationMode.REFERENCE_TO_VIDEO: "MiniMaxH3ReferenceToVideoNode",
    }[script.generation_mode]
    nodes = {"MiniMaxH3KeyNode", generation_node, "SaveVideo"}
    if script.image_assets():
        nodes.add("LoadImage")
    return frozenset(nodes)


def build_workflow(
    script: VideoScript,
    run_id: str,
    uploaded_images: dict[str, str] | None = None,
) -> dict[str, Any]:
    uploaded_images = uploaded_images or {}
    filename_prefix = f"video_flow/{script.project_id}/{run_id}/{script.output_name[:-4]}"
    workflow: dict[str, Any] = {
        "1": {
            "class_type": "MiniMaxH3KeyNode",
            "inputs": {"base_url": "", "token": ""},
        }
    }
    if script.generation_mode is GenerationMode.TEXT_TO_VIDEO:
        generation_id = "2"
        workflow[generation_id] = {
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
        }
    elif script.generation_mode is GenerationMode.FIRST_LAST_FRAME:
        first = script.inputs.first_frame
        if first is None:
            raise ValueError("first_last_frame mode requires first_frame.")
        workflow["2"] = _load_image(uploaded_images[first.path])
        inputs: dict[str, Any] = {
            "key": ["1", 0],
            "prompt": script.prompt,
            "first_frame": ["2", 0],
            "resolution": script.resolution,
            "duration": script.duration_seconds,
            "seed": 42,
            "watermark": script.watermark,
        }
        generation_id = "3"
        if script.inputs.last_frame is not None:
            workflow["3"] = _load_image(uploaded_images[script.inputs.last_frame.path])
            inputs["last_frame"] = ["3", 0]
            generation_id = "4"
        workflow[generation_id] = {
            "class_type": "MiniMaxH3FirstLastFrameNode",
            "inputs": inputs,
        }
    else:
        for index, asset in enumerate(script.inputs.reference_images, start=2):
            workflow[str(index)] = _load_image(uploaded_images[asset.path])
        generation_id = str(2 + len(script.inputs.reference_images))
        generation_inputs: dict[str, Any] = {
            "key": ["1", 0],
            "prompt": script.prompt,
            "resolution": script.resolution,
            "ratio": script.ratio,
            "duration": script.duration_seconds,
            "seed": 42,
            "watermark": script.watermark,
        }
        for index, _asset in enumerate(script.inputs.reference_images):
            generation_inputs[f"reference_images.image_{index}"] = [str(index + 2), 0]
        workflow[generation_id] = {
            "class_type": "MiniMaxH3ReferenceToVideoNode",
            "inputs": generation_inputs,
        }

    save_id = str(int(generation_id) + 1)
    workflow[save_id] = {
        "class_type": "SaveVideo",
        "inputs": {
            "video": [generation_id, 0],
            "filename_prefix": filename_prefix,
            "format": "auto",
            "codec": "auto",
        },
    }
    return workflow


def build_t2v_workflow(script: VideoScript, run_id: str) -> dict[str, Any]:
    """Compatibility wrapper retained for schema v1 callers."""
    return build_workflow(script, run_id)


def _load_image(comfy_input_name: str) -> dict[str, Any]:
    return {"class_type": "LoadImage", "inputs": {"image": comfy_input_name}}
