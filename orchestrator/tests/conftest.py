from __future__ import annotations

import wave
from pathlib import Path

import av
import pytest
import yaml


@pytest.fixture
def valid_script_data() -> dict[str, object]:
    return {
        "schema_version": 1,
        "project_id": "test-project",
        "title": "Test clip",
        "source_idea": "A small paper boat crosses a puddle.",
        "prompt": "One continuous cinematic shot of a paper boat crossing a rain puddle.",
        "duration_seconds": 5,
        "ratio": "16:9",
        "resolution": "768P",
        "watermark": False,
        "output_name": "paper-boat.mp4",
    }


@pytest.fixture
def write_script(tmp_path: Path):
    def _write(data: dict[str, object]) -> Path:
        path = tmp_path / "script.yaml"
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def make_video():
    def _make(path: Path, *, duration: float = 2.0, fps: int = 24) -> Path:
        frame_count = round(duration * fps)
        with av.open(str(path), mode="w") as container:
            stream = container.add_stream("libx264", rate=fps)
            stream.width = 32
            stream.height = 32
            stream.pix_fmt = "yuv420p"
            for _ in range(frame_count):
                frame = av.VideoFrame(32, 32, "yuv420p")
                for plane in frame.planes:
                    plane.update(bytes(plane.buffer_size))
                for packet in stream.encode(frame):
                    container.mux(packet)
            for packet in stream.encode():
                container.mux(packet)
        return path

    return _make


@pytest.fixture
def make_audio():
    def _make(path: Path, *, duration: float = 2.0, sample_rate: int = 16_000) -> Path:
        with wave.open(str(path), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(sample_rate)
            output.writeframes(bytes(round(duration * sample_rate) * 2))
        return path

    return _make
