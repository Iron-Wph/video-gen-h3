from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

import av

from .errors import VideoFlowError, assembly_failed, assembly_source_invalid
from .project import load_project

OUTPUT_FPS = 24
OUTPUT_AUDIO_RATE = 48_000


class _SourceInvalid(RuntimeError):
    pass


class _SourceChanged(_SourceInvalid):
    pass


def assemble_project(project_path: Path, *, repo_root: Path) -> dict[str, Any]:
    project = load_project(project_path)
    store = _AssemblyStore(repo_root, project)
    partial = store.output_path.with_suffix(".mp4.part")
    manifest_partial = store.manifest_path.with_suffix(".json.part")
    try:
        sources = _resolve_sources(project, repo_root)
        width, height = _output_dimensions(project, sources)
        store.transition("running", sources=_public_sources(sources))
    except (OSError, av.error.FFmpegError, _SourceInvalid) as exc:
        store.fail("/errors/assembly-source-invalid", "preflight")
        raise assembly_source_invalid(str(exc), assembly_id=store.assembly_id) from exc
    except Exception as exc:
        store.fail("/errors/assembly-failed", "preflight")
        raise assembly_failed(
            "The local assembly preflight could not be completed.",
            assembly_id=store.assembly_id,
        ) from exc

    try:
        frame_count, audio_samples = _encode_sources(
            sources,
            partial,
            width=width,
            height=height,
        )
        for source in sources:
            if _sha256(source["source_path"]) != source["source_sha256"]:
                raise _SourceChanged(
                    f"Source changed during assembly for shot {source['shot_id']}."
                )
        if not partial.is_file() or partial.stat().st_size == 0:
            raise RuntimeError("PyAV produced an empty MP4.")
        output_sha256 = _sha256(partial)
        duration_seconds = frame_count / OUTPUT_FPS
        manifest = {
            "schema_version": 1,
            "assembly_id": store.assembly_id,
            "project_id": project["project_id"],
            "created_at": _utc_now(),
            "ratio": project["ratio"],
            "resolution": project["resolution"],
            "fps": OUTPUT_FPS,
            "audio_sample_rate": OUTPUT_AUDIO_RATE,
            "duration_seconds": duration_seconds,
            "sources": _public_sources(sources),
            "output": {
                "path": str(store.output_path),
                "sha256": output_sha256,
                "size_bytes": partial.stat().st_size,
                "video_codec": "h264",
                "audio_codec": "aac",
                "width": width,
                "height": height,
                "frame_count": frame_count,
                "audio_samples": audio_samples,
            },
        }
        _atomic_json(manifest_partial, manifest)
        os.replace(partial, store.output_path)
        os.replace(manifest_partial, store.manifest_path)
        store.succeed(
            output_sha256=output_sha256,
            duration_seconds=duration_seconds,
            source_count=len(sources),
        )
        return store.as_dict()
    except _SourceChanged as exc:
        _remove_outputs(partial, manifest_partial, store.output_path, store.manifest_path)
        store.fail("/errors/assembly-source-invalid", "final_hash_check")
        raise assembly_source_invalid(str(exc), assembly_id=store.assembly_id) from exc
    except _SourceInvalid as exc:
        _remove_outputs(partial, manifest_partial, store.output_path, store.manifest_path)
        store.fail("/errors/assembly-source-invalid", "source_encode")
        raise assembly_source_invalid(str(exc), assembly_id=store.assembly_id) from exc
    except VideoFlowError:
        raise
    except Exception as exc:
        _remove_outputs(partial, manifest_partial, store.output_path, store.manifest_path)
        store.fail("/errors/assembly-failed", "encode")
        raise assembly_failed(
            "PyAV could not decode, resample, or encode the selected shots.",
            assembly_id=store.assembly_id,
        ) from exc


def _resolve_sources(project: dict[str, Any], repo_root: Path) -> list[dict[str, Any]]:
    run_root = repo_root.resolve() / "projects" / project["project_id"] / "runs"
    records: dict[str, list[tuple[Path, dict[str, Any]]]] = {}
    for record_path in run_root.glob("*/run.json") if run_root.exists() else ():
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise _SourceInvalid(f"Cannot read run record: {record_path}") from exc
        shot_id = record.get("shot_id") if isinstance(record, dict) else None
        if shot_id and record.get("status") == "succeeded":
            records.setdefault(str(shot_id), []).append((record_path, record))

    sources: list[dict[str, Any]] = []
    for order, shot in enumerate(project["shots"]):
        candidates = sorted(
            records.get(shot["shot_id"], []),
            key=lambda item: str(item[1].get("updated_at", "")),
            reverse=True,
        )
        if not candidates:
            raise _SourceInvalid(f"Shot {shot['shot_id']} has no successful run.")
        record_path, record = candidates[0]
        if (
            not isinstance(record.get("run_id"), str)
            or record.get("project_id") != project["project_id"]
        ):
            raise _SourceInvalid(f"Shot {shot['shot_id']} run identity is invalid.")
        artifact = record.get("artifact")
        if not isinstance(artifact, dict):
            raise _SourceInvalid(f"Shot {shot['shot_id']} has no artifact metadata.")
        digest = artifact.get("sha256")
        raw_path = artifact.get("local_path")
        if not isinstance(digest, str) or len(digest) != 64 or not isinstance(raw_path, str):
            raise _SourceInvalid(f"Shot {shot['shot_id']} has incomplete artifact metadata.")
        source_path = Path(raw_path)
        if source_path.is_symlink():
            raise _SourceInvalid(f"Shot {shot['shot_id']} artifact must not be a symlink.")
        try:
            source_path = source_path.resolve(strict=True)
            record_dir = record_path.resolve().parent
        except OSError as exc:
            raise _SourceInvalid(f"Shot {shot['shot_id']} artifact is missing.") from exc
        if source_path.parent != record_dir or not source_path.is_file():
            raise _SourceInvalid(f"Shot {shot['shot_id']} artifact path is outside its run.")
        if _sha256(source_path) != digest:
            raise _SourceInvalid(f"Shot {shot['shot_id']} artifact SHA-256 does not match.")
        metadata = _video_metadata(source_path)
        trim_in = float(shot["trim_in_seconds"])
        cut_duration = float(shot["cut_duration_seconds"])
        trim_out = trim_in + cut_duration
        tolerance = 1 / max(float(metadata["fps"]), OUTPUT_FPS)
        if trim_in < 0 or trim_out <= trim_in or trim_out > metadata["duration"] + tolerance:
            raise _SourceInvalid(f"Shot {shot['shot_id']} trim range exceeds its source video.")
        sources.append(
            {
                "order": order,
                "shot_id": shot["shot_id"],
                "run_id": record["run_id"],
                "record_path": record_path.resolve(),
                "source_path": source_path,
                "source_sha256": digest,
                "source_duration_seconds": metadata["duration"],
                "source_width": metadata["width"],
                "source_height": metadata["height"],
                "source_has_audio": metadata["has_audio"],
                "trim_in_seconds": trim_in,
                "trim_out_seconds": trim_out,
                "cut_duration_seconds": cut_duration,
            }
        )
    return sources


def _video_metadata(path: Path) -> dict[str, Any]:
    with av.open(str(path), mode="r") as container:
        if not container.streams.video:
            raise _SourceInvalid(f"Source has no video stream: {path.name}")
        stream = container.streams.video[0]
        duration = _stream_duration_seconds(stream, container)
        fps = float(stream.average_rate or stream.base_rate or OUTPUT_FPS)
        if duration <= 0 or fps <= 0 or stream.width <= 0 or stream.height <= 0:
            raise _SourceInvalid(f"Source video metadata is invalid: {path.name}")
        return {
            "duration": duration,
            "fps": fps,
            "width": stream.width,
            "height": stream.height,
            "has_audio": bool(container.streams.audio),
        }


def _stream_duration_seconds(stream: Any, container: av.container.InputContainer) -> float:
    if stream.duration is not None and stream.time_base is not None:
        return float(stream.duration * stream.time_base)
    if container.duration is not None:
        return float(container.duration / av.time_base)
    return 0.0


def _output_dimensions(
    project: dict[str, Any],
    sources: list[dict[str, Any]],
) -> tuple[int, int]:
    expected_ratio = {
        "16:9": 16 / 9,
        "4:3": 4 / 3,
        "1:1": 1.0,
        "3:4": 3 / 4,
        "9:16": 9 / 16,
        "21:9": 21 / 9,
    }[project["ratio"]]
    for source in sources:
        actual = source["source_width"] / source["source_height"]
        if abs(actual - expected_ratio) / expected_ratio > 0.03:
            raise _SourceInvalid(
                f"Shot {source['shot_id']} aspect ratio does not match project {project['ratio']}."
            )
    width = int(sources[0]["source_width"])
    height = int(sources[0]["source_height"])
    if width % 2 or height % 2:
        raise _SourceInvalid("Assembly dimensions must be even for H.264 yuv420p output.")
    return width, height


def _encode_sources(
    sources: list[dict[str, Any]],
    partial: Path,
    *,
    width: int,
    height: int,
) -> tuple[int, int]:
    total_frames = 0
    total_audio_samples = 0
    with av.open(str(partial), mode="w", format="mp4") as output:
        video_stream = output.add_stream("libx264", rate=OUTPUT_FPS)
        video_stream.width = width
        video_stream.height = height
        video_stream.pix_fmt = "yuv420p"
        audio_stream = output.add_stream("aac", rate=OUTPUT_AUDIO_RATE)
        audio_stream.layout = "stereo"
        audio_stream.bit_rate = 128_000
        for source in sources:
            frame_count = round(source["cut_duration_seconds"] * OUTPUT_FPS)
            if frame_count <= 0:
                raise _SourceInvalid(
                    f"Shot {source['shot_id']} cut duration is shorter than one output frame."
                )
            written = _encode_video_segment(
                output,
                video_stream,
                source,
                first_pts=total_frames,
                frame_count=frame_count,
                width=width,
                height=height,
            )
            total_frames += written
            sample_count = round(source["cut_duration_seconds"] * OUTPUT_AUDIO_RATE)
            written_samples = _encode_audio_segment(
                output,
                audio_stream,
                source,
                first_pts=total_audio_samples,
                sample_count=sample_count,
            )
            total_audio_samples += written_samples
        for packet in video_stream.encode():
            output.mux(packet)
        for packet in audio_stream.encode():
            output.mux(packet)
    return total_frames, total_audio_samples


def _encode_video_segment(
    output: av.container.OutputContainer,
    output_stream: Any,
    source: dict[str, Any],
    *,
    first_pts: int,
    frame_count: int,
    width: int,
    height: int,
) -> int:
    emitted = 0
    next_time = source["trim_in_seconds"]
    with av.open(str(source["source_path"]), mode="r") as container:
        stream = container.streams.video[0]
        source_rate = float(stream.average_rate or stream.base_rate or OUTPUT_FPS)
        half_source_frame = 0.5 / source_rate
        for frame_index, frame in enumerate(container.decode(stream)):
            frame_time = _video_frame_time(frame, frame_index, source_rate)
            while (
                emitted < frame_count
                and frame_time + half_source_frame >= next_time
                and frame_time <= source["trim_out_seconds"] + half_source_frame
            ):
                converted = frame.reformat(width=width, height=height, format="yuv420p")
                converted.pts = first_pts + emitted
                converted.time_base = Fraction(1, OUTPUT_FPS)
                for packet in output_stream.encode(converted):
                    output.mux(packet)
                emitted += 1
                next_time = source["trim_in_seconds"] + emitted / OUTPUT_FPS
            if emitted >= frame_count:
                break
    if emitted != frame_count:
        raise _SourceInvalid(
            f"Shot {source['shot_id']} does not contain enough frames for its cut duration."
        )
    return emitted


def _video_frame_time(frame: av.VideoFrame, frame_index: int, source_rate: float) -> float:
    if frame.time is not None:
        return float(frame.time)
    if frame.pts is not None and frame.time_base is not None:
        return float(frame.pts * frame.time_base)
    return frame_index / source_rate


def _encode_audio_segment(
    output: av.container.OutputContainer,
    output_stream: Any,
    source: dict[str, Any],
    *,
    first_pts: int,
    sample_count: int,
) -> int:
    fifo = av.AudioFifo()
    with av.open(str(source["source_path"]), mode="r") as container:
        if container.streams.audio:
            input_stream = container.streams.audio[0]
            resampler = av.AudioResampler(
                format="fltp",
                layout="stereo",
                rate=OUTPUT_AUDIO_RATE,
            )
            for frame in container.decode(input_stream):
                for resampled in resampler.resample(frame):
                    resampled.pts = None
                    fifo.write(resampled)
            for resampled in resampler.resample(None):
                resampled.pts = None
                fifo.write(resampled)

    skip = round(source["trim_in_seconds"] * OUTPUT_AUDIO_RATE)
    if skip and fifo.samples:
        fifo.read(min(skip, fifo.samples))
    written = 0
    while written < sample_count:
        wanted = min(1024, sample_count - written)
        frame = fifo.read(min(wanted, fifo.samples)) if fifo.samples else None
        if frame is None:
            frame = _silence_frame(wanted)
        frame.pts = first_pts + written
        frame.time_base = Fraction(1, OUTPUT_AUDIO_RATE)
        frame.sample_rate = OUTPUT_AUDIO_RATE
        for packet in output_stream.encode(frame):
            output.mux(packet)
        written += frame.samples
    return written


def _silence_frame(samples: int) -> av.AudioFrame:
    frame = av.AudioFrame(format="fltp", layout="stereo", samples=samples)
    frame.sample_rate = OUTPUT_AUDIO_RATE
    for plane in frame.planes:
        plane.update(bytes(plane.buffer_size))
    return frame


def _public_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {key: str(value) if isinstance(value, Path) else value for key, value in source.items()}
        for source in sources
    ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _remove_outputs(*paths: Path) -> None:
    for path in paths:
        path.unlink(missing_ok=True)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


class _AssemblyStore:
    def __init__(self, repo_root: Path, project: dict[str, Any]) -> None:
        self.assembly_id = str(uuid.uuid4())
        self.directory = (
            repo_root.resolve()
            / "projects"
            / project["project_id"]
            / "assemblies"
            / self.assembly_id
        )
        self.directory.mkdir(parents=True, exist_ok=False)
        self.record_path = self.directory / "assembly.json"
        self.output_path = self.directory / project["assembly"]["output_name"]
        self.manifest_path = self.directory / "manifest.json"
        now = _utc_now()
        self._record: dict[str, Any] = {
            "schema_version": 1,
            "assembly_id": self.assembly_id,
            "project_id": project["project_id"],
            "status": "pending",
            "output_name": project["assembly"]["output_name"],
            "sources": [],
            "artifact": None,
            "manifest_path": None,
            "error": None,
            "events": [{"event": "assembly.prepare", "status": "pending", "at": now}],
            "created_at": now,
            "updated_at": now,
        }
        self._write()

    def transition(self, status: str, **metadata: object) -> None:
        now = _utc_now()
        self._record.update({"status": status, "updated_at": now, **metadata})
        self._record["events"].append({"event": f"assembly.{status}", "status": status, "at": now})
        self._write()

    def fail(self, error_type: str, stage: str) -> None:
        self._record["error"] = {"type": error_type, "stage": stage}
        self.transition("failed")

    def succeed(
        self,
        *,
        output_sha256: str,
        duration_seconds: float,
        source_count: int,
    ) -> None:
        now = _utc_now()
        self._record["status"] = "succeeded"
        self._record["artifact"] = {
            "local_path": str(self.output_path),
            "size_bytes": self.output_path.stat().st_size,
            "sha256": output_sha256,
        }
        self._record["manifest_path"] = str(self.manifest_path)
        self._record["events"].extend(
            [
                {"event": "assembly.succeeded", "status": "succeeded", "at": now},
                {
                    "event": "EVT:assembly_succeeded",
                    "assembly_id": self.assembly_id,
                    "project_id": self._record["project_id"],
                    "source_count": source_count,
                    "duration_seconds": duration_seconds,
                    "output_sha256": output_sha256,
                    "at": now,
                },
            ]
        )
        self._record["updated_at"] = now
        self._write()

    def as_dict(self) -> dict[str, Any]:
        return dict(self._record)

    def _write(self) -> None:
        temporary = self.record_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(self._record, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.record_path)
