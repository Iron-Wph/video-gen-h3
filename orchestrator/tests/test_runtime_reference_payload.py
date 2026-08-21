from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def test_installed_h3_nodes_emit_reference_roles_without_network():
    repo_root = Path(__file__).resolve().parents[2]
    comfy_root = repo_root / ".runtime" / "ComfyUI"
    runtime_python = comfy_root / ".venv" / "bin" / "python"
    if not runtime_python.is_file():
        pytest.skip("Pinned local ComfyUI Python runtime is not installed.")

    completed = subprocess.run(
        [
            str(runtime_python),
            str(repo_root / "scripts" / "verify_reference_payload.py"),
            "--repo-root",
            str(repo_root),
            "--comfy-root",
            str(comfy_root),
        ],
        cwd=comfy_root,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    evidence = json.loads(completed.stdout)

    assert evidence["network_requests"] == 0
    assert evidence["create_path"] == "/v2/video_generation"
    assert evidence["first_frame"]["role"] == "first_frame"
    assert [item["role"] for item in evidence["reference_images"]] == [
        "reference_image",
        "reference_image",
    ]
    assert evidence["reference_video"]["video_url"]["url"].startswith("mm_file://")
    assert evidence["reference_video"]["role"] == "reference_video"
    assert evidence["reference_audio"]["audio_url"]["url"].startswith("mm_file://")
    assert evidence["reference_audio"]["role"] == "reference_audio"
    assert [item["kind"] for item in evidence["uploads"]] == [
        "image",
        "image",
        "image",
        "video",
        "audio",
    ]
    assert all(item["size_bytes"] > 0 for item in evidence["uploads"])
    assert len(evidence["video_save_calls"]) == 1
