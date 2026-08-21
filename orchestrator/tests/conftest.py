from __future__ import annotations

from pathlib import Path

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
