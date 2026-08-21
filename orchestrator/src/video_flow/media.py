from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path

import av

from .errors import VideoFlowError, media_invalid, media_stage_failed
from .models import MediaAsset, VideoScript

VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm"})
AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a"})


@dataclass(frozen=True, slots=True)
class MediaMetadata:
    kind: str
    duration_seconds: float
    fps: float | None = None


def resolve_media_asset(script_path: Path, asset: MediaAsset) -> Path:
    relative = Path(asset.path)
    allowed = VIDEO_EXTENSIONS if asset.kind == "video" else AUDIO_EXTENSIONS
    if relative.is_absolute() or ".." in relative.parts or "\\" in asset.path:
        raise media_invalid(f"Reference media path must stay inside the project: {asset.path}")
    if relative.suffix.lower() not in allowed:
        raise media_invalid(
            f"Unsupported reference {asset.kind} type: {relative.suffix or '(none)'}"
        )
    project_dir = script_path.resolve().parent
    raw_candidate = project_dir / relative
    if raw_candidate.is_symlink():
        raise media_invalid(f"Reference media must not be a symbolic link: {asset.path}")
    try:
        candidate = raw_candidate.resolve(strict=True)
    except OSError as exc:
        raise media_invalid(f"Reference media does not exist: {asset.path}") from exc
    if not candidate.is_relative_to(project_dir) or not candidate.is_file():
        raise media_invalid(f"Reference media path must resolve to a project file: {asset.path}")
    digest = _sha256(candidate)
    if digest != asset.sha256:
        raise media_invalid(f"Reference media SHA-256 does not match: {asset.path}")
    return candidate


def probe_media(path: Path, *, kind: str) -> MediaMetadata:
    try:
        with av.open(str(path)) as container:
            if kind == "video":
                if not container.streams.video:
                    raise media_invalid(f"Reference video has no video stream: {path.name}")
                stream = container.streams.video[0]
                fps = float(stream.average_rate) if stream.average_rate else 0.0
                duration = _duration_seconds(container, stream)
                return MediaMetadata(kind=kind, duration_seconds=duration, fps=fps)
            if not container.streams.audio:
                raise media_invalid(f"Reference audio has no audio stream: {path.name}")
            stream = container.streams.audio[0]
            return MediaMetadata(
                kind=kind,
                duration_seconds=_duration_seconds(container, stream),
            )
    except av.error.FFmpegError as exc:
        raise media_invalid(f"Cannot decode reference {kind}: {path.name}") from exc


def validate_script_media(script_path: Path, script: VideoScript) -> dict[str, MediaMetadata]:
    metadata: dict[str, MediaMetadata] = {}
    totals = {"video": 0.0, "audio": 0.0}
    groups = (
        ("video", script.inputs.reference_videos),
        ("audio", script.inputs.reference_audios),
    )
    for kind, assets in groups:
        for index, asset in enumerate(assets):
            path = resolve_media_asset(script_path, asset)
            info = probe_media(path, kind=kind)
            if not 2.0 <= info.duration_seconds <= 15.0:
                raise media_invalid(
                    f"Reference {kind} {index + 1} duration must be 2-15 seconds; "
                    f"got {info.duration_seconds:.3f}s.",
                    error_path=f"$.inputs.reference_{kind}s[{index}].path",
                )
            if kind == "video" and (info.fps is None or not 23.976 <= info.fps <= 60.0):
                raise media_invalid(
                    f"Reference video {index + 1} FPS must be 23.976-60; got {info.fps or 0:.3f}.",
                    error_path=f"$.inputs.reference_videos[{index}].path",
                )
            totals[kind] += info.duration_seconds
            metadata[asset.path] = info
    for kind, total in totals.items():
        if total > 15.0:
            raise media_invalid(
                f"Total reference {kind} duration must not exceed 15 seconds; got {total:.3f}s."
            )
    return metadata


def stage_script_media(
    repo_root: Path,
    script_path: Path,
    script: VideoScript,
    run_id: str,
) -> tuple[dict[str, str], Path | None]:
    if not script.media_assets():
        return {}, None
    target_dir = staged_media_directory(repo_root, script.project_id, run_id)
    try:
        target_dir.mkdir(parents=True, exist_ok=False)
        staged: dict[str, str] = {}
        for index, asset in enumerate(script.media_assets(), start=1):
            source = resolve_media_asset(script_path, asset)
            name = f"{index:02d}-{asset.sha256[:12]}{source.suffix.lower()}"
            temporary = target_dir / f".{name}.part"
            destination = target_dir / name
            with source.open("rb") as source_file, temporary.open("xb") as target_file:
                shutil.copyfileobj(source_file, target_file)
            if _sha256(temporary) != asset.sha256:
                raise media_stage_failed(f"Staged media hash mismatch: {asset.path}")
            temporary.replace(destination)
            staged[asset.path] = f"video_flow/{script.project_id}/{run_id}/{name}"
        return staged, target_dir
    except VideoFlowError:
        if target_dir.exists():
            shutil.rmtree(target_dir)
        raise
    except Exception as exc:
        if target_dir.exists():
            shutil.rmtree(target_dir)
        raise media_stage_failed("Reference media could not be staged for ComfyUI.") from exc


def cleanup_staged_media(path: Path | None) -> None:
    if path is not None and path.exists():
        shutil.rmtree(path)


def staged_media_directory(repo_root: Path, project_id: str, run_id: str) -> Path:
    return (
        repo_root.resolve() / ".runtime" / "ComfyUI" / "input" / "video_flow" / project_id / run_id
    )


def _duration_seconds(container: av.container.InputContainer, stream: av.stream.Stream) -> float:
    if stream.duration is not None and stream.time_base is not None:
        duration = float(stream.duration * stream.time_base)
    elif container.duration is not None:
        duration = float(container.duration / av.time_base)
    else:
        raise media_invalid("Reference media has no readable duration metadata.")
    if duration <= 0:
        raise media_invalid("Reference media duration must be positive.")
    return duration


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
