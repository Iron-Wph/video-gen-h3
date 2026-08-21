from __future__ import annotations

import hashlib
import json
import struct
from array import array
from fractions import Fraction
from pathlib import Path

import av
import pytest
import yaml

import video_flow.assembly as assembly_module
from video_flow.assembly import OUTPUT_AUDIO_RATE, OUTPUT_FPS, assemble_project
from video_flow.cli import run
from video_flow.errors import VideoFlowError
from video_flow.project import project_status


def _write_project(root: Path) -> Path:
    root.mkdir(parents=True)
    project = {
        "project_schema_version": 1,
        "project_id": "assembly-project",
        "title": "Local assembly test",
        "source_idea": "Two locally generated color cards form one cut.",
        "target_duration_seconds": 2,
        "ratio": "1:1",
        "resolution": "768P",
        "watermark": False,
        "continuity": {"identity_locks": [], "rules": [], "state_ledger": []},
        "assets": [],
        "shots": [
            _shot("SC01_SH01", 0.25, "hard_cut"),
            _shot("SC01_SH02", 0.5, "end"),
        ],
        "assembly": {"output_name": "local-cut.mp4", "fps": 24, "transition": "hard_cut"},
    }
    path = root / "project.yaml"
    path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")
    return path


def _shot(shot_id: str, trim_in: float, transition: str) -> dict[str, object]:
    return {
        "shot_id": shot_id,
        "beat": f"Beat for {shot_id}.",
        "pivot": f"The visible state for {shot_id} reaches its cut point.",
        "story_function": f"Show the visual state for {shot_id}.",
        "cut_duration_seconds": 1,
        "generation_duration_seconds": 5,
        "trim_in_seconds": trim_in,
        "shot_size": "WS",
        "camera_angle": "eye level",
        "camera_behavior": "locked camera",
        "primary_action": "A color card holds steady.",
        "start_state": "Color card fills frame.",
        "end_state": "Color card fills frame.",
        "transition_to_next": transition,
        "has_legible_face": False,
        "script_path": f"shots/{shot_id}/script.yaml",
        "render": {
            "generation_mode": "text_to_video",
            "prompt": f"Locked square shot for {shot_id}.",
        },
    }


def _make_source(path: Path, *, with_audio: bool, level: float = 0.2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(path), mode="w") as container:
        video = container.add_stream("libx264", rate=OUTPUT_FPS)
        video.width = 32
        video.height = 32
        video.pix_fmt = "yuv420p"
        audio = None
        if with_audio:
            audio = container.add_stream("aac", rate=OUTPUT_AUDIO_RATE)
            audio.layout = "stereo"
        for frame_index in range(48):
            frame = av.VideoFrame(32, 32, "yuv420p")
            for plane in frame.planes:
                plane.update(bytes([frame_index % 255]) * plane.buffer_size)
            frame.pts = frame_index
            frame.time_base = Fraction(1, OUTPUT_FPS)
            for packet in video.encode(frame):
                container.mux(packet)
        for packet in video.encode():
            container.mux(packet)

        if audio is not None:
            written = 0
            while written < OUTPUT_AUDIO_RATE * 2:
                samples = min(1024, OUTPUT_AUDIO_RATE * 2 - written)
                frame = av.AudioFrame(format="fltp", layout="stereo", samples=samples)
                frame.sample_rate = OUTPUT_AUDIO_RATE
                frame.pts = written
                frame.time_base = Fraction(1, OUTPUT_AUDIO_RATE)
                values = array("f", [level]) * samples
                for plane in frame.planes:
                    plane.update(values.tobytes())
                for packet in audio.encode(frame):
                    container.mux(packet)
                written += samples
            for packet in audio.encode():
                container.mux(packet)
    return path


def _write_successful_run(
    repo_root: Path,
    *,
    shot_id: str,
    run_id: str,
    source: Path,
) -> Path:
    run_dir = repo_root / "projects" / "assembly-project" / "runs" / run_id
    run_dir.mkdir(parents=True)
    target = run_dir / f"{shot_id.lower()}.mp4"
    target.write_bytes(source.read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    record = {
        "schema_version": 1,
        "run_id": run_id,
        "project_id": "assembly-project",
        "shot_id": shot_id,
        "status": "succeeded",
        "spec": {"output_name": target.name},
        "artifact": {
            "local_path": str(target),
            "size_bytes": target.stat().st_size,
            "sha256": digest,
        },
        "updated_at": f"2026-08-21T00:00:0{1 if shot_id.endswith('01') else 2}+00:00",
    }
    record_path = run_dir / "run.json"
    record_path.write_text(json.dumps(record), encoding="utf-8")
    return record_path


def test_assembly_hard_cuts_sources_and_writes_rebuild_manifest(tmp_path):
    project_path = _write_project(tmp_path / "creative")
    repo_root = tmp_path / "repo"
    first = _make_source(tmp_path / "first.mp4", with_audio=True)
    second = _make_source(tmp_path / "second.mp4", with_audio=False)
    _write_successful_run(
        repo_root,
        shot_id="SC01_SH01",
        run_id="run-first",
        source=first,
    )
    _write_successful_run(
        repo_root,
        shot_id="SC01_SH02",
        run_id="run-second",
        source=second,
    )

    record = assemble_project(project_path, repo_root=repo_root)

    assert record["status"] == "succeeded"
    output_path = Path(record["artifact"]["local_path"])
    manifest = json.loads(Path(record["manifest_path"]).read_text(encoding="utf-8"))
    assert output_path.is_file()
    assert hashlib.sha256(output_path.read_bytes()).hexdigest() == record["artifact"]["sha256"]
    assert [item["shot_id"] for item in manifest["sources"]] == [
        "SC01_SH01",
        "SC01_SH02",
    ]
    assert [item["run_id"] for item in manifest["sources"]] == ["run-first", "run-second"]
    assert [item["trim_in_seconds"] for item in manifest["sources"]] == [0.25, 0.5]
    assert manifest["output"]["frame_count"] == 48
    assert manifest["output"]["audio_samples"] == OUTPUT_AUDIO_RATE * 2
    assert manifest["output"]["video_codec"] == "h264"
    assert manifest["output"]["audio_codec"] == "aac"
    assert manifest["duration_seconds"] == 2
    assert manifest["sources"][0]["source_has_audio"] is True
    assert manifest["sources"][1]["source_has_audio"] is False
    for source in manifest["sources"]:
        assert (
            hashlib.sha256(Path(source["source_path"]).read_bytes()).hexdigest()
            == source["source_sha256"]
        )

    with av.open(str(output_path)) as container:
        assert container.streams.video[0].codec_context.name == "h264"
        assert container.streams.audio[0].codec_context.name == "aac"
        assert container.streams.video[0].average_rate == OUTPUT_FPS
        assert abs(container.duration / av.time_base - 2) <= 1 / OUTPUT_FPS
        peak = 0.0
        for frame in container.decode(container.streams.audio[0]):
            if frame.format.name == "fltp":
                values = struct.iter_unpack("f", bytes(frame.planes[0]))
                peak = max(peak, *(abs(value[0]) for value in values))
            if peak > 0.01:
                break
        assert peak > 0.01

    status = project_status(project_path, repo_root=repo_root)
    assert status["status"] == "succeeded"
    assert status["assembly"]["assembly_id"] == record["assembly_id"]


def test_assembly_rejects_tampered_source_without_publishing_output(tmp_path):
    project_path = _write_project(tmp_path / "creative")
    repo_root = tmp_path / "repo"
    source = _make_source(tmp_path / "source.mp4", with_audio=False)
    first_record = _write_successful_run(
        repo_root,
        shot_id="SC01_SH01",
        run_id="run-first",
        source=source,
    )
    _write_successful_run(
        repo_root,
        shot_id="SC01_SH02",
        run_id="run-second",
        source=source,
    )
    artifact = Path(json.loads(first_record.read_text(encoding="utf-8"))["artifact"]["local_path"])
    artifact.write_bytes(artifact.read_bytes() + b"tampered")

    with pytest.raises(VideoFlowError) as raised:
        assemble_project(project_path, repo_root=repo_root)

    assert raised.value.error_type == "/errors/assembly-source-invalid"
    assembly_root = repo_root / "projects" / "assembly-project" / "assemblies"
    records = list(assembly_root.glob("*/assembly.json"))
    assert len(records) == 1
    failed = json.loads(records[0].read_text(encoding="utf-8"))
    assert failed["status"] == "failed"
    assert failed["error"] == {
        "type": "/errors/assembly-source-invalid",
        "stage": "preflight",
    }
    assert not list(assembly_root.glob("*/*.mp4"))
    assert not list(assembly_root.glob("*/*.part"))


def test_assembly_rechecks_source_hash_before_final_publish(tmp_path, monkeypatch):
    project_path = _write_project(tmp_path / "creative")
    repo_root = tmp_path / "repo"
    source = _make_source(tmp_path / "source.mp4", with_audio=False)
    first_record = _write_successful_run(
        repo_root,
        shot_id="SC01_SH01",
        run_id="run-first",
        source=source,
    )
    _write_successful_run(
        repo_root,
        shot_id="SC01_SH02",
        run_id="run-second",
        source=source,
    )
    original_encode = assembly_module._encode_sources

    def encode_then_tamper(*args, **kwargs):
        result = original_encode(*args, **kwargs)
        record = json.loads(first_record.read_text(encoding="utf-8"))
        source_path = Path(record["artifact"]["local_path"])
        source_path.write_bytes(source_path.read_bytes() + b"changed-during-assembly")
        return result

    monkeypatch.setattr(assembly_module, "_encode_sources", encode_then_tamper)

    with pytest.raises(VideoFlowError) as raised:
        assemble_project(project_path, repo_root=repo_root)

    assert raised.value.error_type == "/errors/assembly-source-invalid"
    assembly_root = repo_root / "projects" / "assembly-project" / "assemblies"
    record_path = next(assembly_root.glob("*/assembly.json"))
    failed = json.loads(record_path.read_text(encoding="utf-8"))
    assert failed["error"]["stage"] == "final_hash_check"
    assert not list(assembly_root.glob("*/*.mp4"))
    assert not list(assembly_root.glob("*/*.part"))


def test_assemble_cli_emits_success_record(tmp_path, capsys):
    project_path = _write_project(tmp_path / "creative")
    repo_root = tmp_path / "repo"
    source = _make_source(tmp_path / "source.mp4", with_audio=False)
    _write_successful_run(
        repo_root,
        shot_id="SC01_SH01",
        run_id="run-first",
        source=source,
    )
    _write_successful_run(
        repo_root,
        shot_id="SC01_SH02",
        run_id="run-second",
        source=source,
    )

    exit_code = run(
        [
            "--json",
            "assemble",
            str(project_path),
            "--repo-root",
            str(repo_root),
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["status"] == "succeeded"
    assert Path(payload["artifact"]["local_path"]).is_file()
