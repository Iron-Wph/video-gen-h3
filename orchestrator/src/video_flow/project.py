from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from .errors import (
    VideoFlowError,
    keyframe_approval_required,
    project_invalid,
    shot_not_ready,
    template_unsafe,
)
from .schema import default_schema_path, load_script

_TEMPLATE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm"})
_AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a"})
_SECRET_NAMES = frozenset({"token", "api_key", "apikey", "authorization", "secret"})


def default_project_schema_path() -> Path:
    return default_schema_path().with_name("video-project.schema.json")


def load_project(path: Path, *, schema_path: Path | None = None) -> dict[str, Any]:
    source = path.resolve()
    try:
        raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise project_invalid(f"Project file does not exist: {source}") from exc
    except (OSError, yaml.YAMLError) as exc:
        raise project_invalid(f"Cannot read project YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise project_invalid("The project YAML document must be an object.")
    contract = schema_path or default_project_schema_path()
    try:
        schema = json.loads(contract.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        errors = sorted(
            Draft202012Validator(schema).iter_errors(raw),
            key=lambda item: list(item.absolute_path),
        )
    except (OSError, json.JSONDecodeError, SchemaError) as exc:
        raise project_invalid(f"Cannot load project contract: {exc}") from exc
    if errors:
        first = errors[0]
        field_path = "$" + "".join(f"[{part!r}]" for part in first.absolute_path)
        raise project_invalid(first.message, error_path=field_path)
    _validate_project_semantics(source, raw)
    return raw


def project_summary(project: dict[str, Any]) -> dict[str, Any]:
    shots = project["shots"]
    return {
        "project_id": project["project_id"],
        "title": project["title"],
        "target_duration_seconds": project["target_duration_seconds"],
        "planned_duration_seconds": round(
            sum(float(shot["cut_duration_seconds"]) for shot in shots), 3
        ),
        "shot_count": len(shots),
        "shots": [
            {
                "shot_id": shot["shot_id"],
                "beat": shot["beat"],
                "pivot": shot["pivot"],
                "story_function": shot["story_function"],
                "cut_duration_seconds": shot["cut_duration_seconds"],
                "generation_duration_seconds": shot["generation_duration_seconds"],
                "shot_size": shot["shot_size"],
                "camera_behavior": shot["camera_behavior"],
                "primary_action": shot["primary_action"],
            }
            for shot in shots
        ],
    }


def project_status(project_path: Path, *, repo_root: Path) -> dict[str, Any]:
    project = load_project(project_path)
    records = _project_run_records(repo_root, project)
    assembly = _latest_successful_assembly(repo_root, project["project_id"])
    shots = [
        _shot_status(
            project_path,
            shot,
            records.get(shot["shot_id"], []),
            resolution=project["resolution"],
        )
        for shot in project["shots"]
    ]
    if all(shot["status"] == "succeeded" for shot in shots) and assembly:
        status = "succeeded"
    elif all(shot["status"] == "succeeded" for shot in shots):
        status = "ready_to_assemble"
    elif any(shot["status"] in {"queued", "running", "timed_out"} for shot in shots):
        status = "in_progress"
    elif any(shot["status"] == "succeeded" for shot in shots):
        status = "awaiting_approval"
    elif all(shot["status"] == "draft" for shot in shots):
        status = "draft"
    else:
        status = "awaiting_approval"
    return {
        "project_id": project["project_id"],
        "status": status,
        "succeeded_shots": sum(shot["status"] == "succeeded" for shot in shots),
        "shot_count": len(shots),
        "shots": shots,
        "assembly": assembly,
    }


def next_shot(project_path: Path, *, repo_root: Path) -> dict[str, Any]:
    status = project_status(project_path, repo_root=repo_root)
    candidate = next(
        (shot for shot in status["shots"] if shot["status"] != "succeeded"),
        None,
    )
    return {
        "project_id": status["project_id"],
        "project_status": status["status"],
        "candidate": candidate,
        "submits_workflow": False,
    }


def require_shot_render_ready(
    project_path: Path,
    shot_id: str,
    *,
    repo_root: Path,
) -> dict[str, Any]:
    project = load_project(project_path)
    shot = _find_shot(project, shot_id)
    state = project_status(project_path, repo_root=repo_root)
    by_id = {item["shot_id"]: item for item in state["shots"]}
    current = by_id[shot_id]
    if current["status"] == "succeeded":
        raise shot_not_ready(f"Shot {shot_id} already has a successful render.")
    active = next(
        (item for item in state["shots"] if item["status"] in {"queued", "running", "timed_out"}),
        None,
    )
    if active:
        raise shot_not_ready(
            f"Shot {active['shot_id']} is {active['status']}; recover or resolve it before "
            "another paid submission."
        )
    current_index = next(
        index for index, item in enumerate(project["shots"]) if item["shot_id"] == shot_id
    )
    incomplete_prior = next(
        (
            item["shot_id"]
            for item in project["shots"][:current_index]
            if by_id[item["shot_id"]]["status"] != "succeeded"
        ),
        None,
    )
    if incomplete_prior:
        raise shot_not_ready(f"Shot {incomplete_prior} must succeed before rendering {shot_id}.")
    require_shot_keyframe_approval(project_path, shot)
    return shot


def materialize_shot(project_path: Path, shot_id: str) -> Path:
    project = load_project(project_path)
    shot = _find_shot(project, shot_id)
    project_dir = project_path.resolve().parent
    destination = (project_dir / shot["script_path"]).resolve()
    if not destination.is_relative_to(project_dir):
        raise project_invalid("Shot script path escapes the project directory.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    assets = {item["asset_id"]: item for item in project["assets"]}
    render = shot["render"]
    referenced_ids = _render_asset_ids(render)
    copied: dict[str, dict[str, Any]] = {}
    for asset_id in referenced_ids:
        asset = assets[asset_id]
        source = _resolve_project_asset(project_path, asset)
        target = destination.parent / "assets" / f"{asset_id}{source.suffix.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        _copy_if_identical(source, target, asset["sha256"])
        copied[asset_id] = {**asset, "path": f"assets/{target.name}"}

    script = _shot_script_mapping(project, shot, copied)
    serialized = yaml.safe_dump(script, allow_unicode=True, sort_keys=False)
    if destination.exists():
        if destination.read_text(encoding="utf-8") != serialized:
            raise project_invalid(
                f"Refusing to overwrite a modified shot script: {shot['script_path']}"
            )
    else:
        _atomic_write_text(destination, serialized)
    load_script(destination)
    return destination


def approve_asset(project_path: Path, asset_id: str, *, reviewer: str = "Wph") -> dict[str, Any]:
    project = load_project(project_path)
    assets = {item["asset_id"]: item for item in project["assets"]}
    if asset_id not in assets:
        raise project_invalid(f"Unknown asset_id: {asset_id}")
    asset = assets[asset_id]
    _resolve_project_asset(project_path, asset)
    approvals_path = project_path.resolve().parent / "approvals.jsonl"
    for existing in _read_approvals(approvals_path):
        if (
            existing.get("asset_id") == asset_id
            and existing.get("sha256") == asset["sha256"]
            and existing.get("event") == "EVT:asset_approved"
        ):
            return existing
    event = {
        "event": "EVT:asset_approved",
        "project_id": project["project_id"],
        "asset_id": asset_id,
        "path": asset["path"],
        "sha256": asset["sha256"],
        "reviewer": reviewer,
        "approved_at": datetime.now(UTC).isoformat(),
    }
    approvals_path.parent.mkdir(parents=True, exist_ok=True)
    with approvals_path.open("a", encoding="utf-8") as output:
        output.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    return event


def require_shot_keyframe_approval(project_path: Path, shot: dict[str, Any]) -> None:
    project = load_project(project_path)
    assets = {item["asset_id"]: item for item in project["assets"]}
    required = [
        assets[asset_id]
        for asset_id in _render_asset_ids(shot["render"])
        if assets[asset_id]["kind"] == "image"
    ]
    if not required:
        return
    approvals = _read_approvals(project_path.resolve().parent / "approvals.jsonl")
    for asset in required:
        if not any(
            item.get("event") == "EVT:asset_approved"
            and item.get("asset_id") == asset["asset_id"]
            and item.get("sha256") == asset["sha256"]
            for item in approvals
        ):
            raise keyframe_approval_required(
                f"Shot {shot['shot_id']} requires approval for referenced image "
                f"{asset['asset_id']} at SHA-256 {asset['sha256'][:12]}."
            )


def save_template(project_path: Path, template_id: str, *, repo_root: Path) -> Path:
    if not _TEMPLATE_ID.fullmatch(template_id):
        raise template_unsafe("Template id must be a safe lowercase slug.")
    project = load_project(project_path)
    if _find_secret_path(project):
        raise template_unsafe("Project definition contains a credential field.")
    destination = repo_root.resolve() / "templates" / template_id
    if destination.exists():
        raise template_unsafe(f"Template already exists: {template_id}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{template_id}.", dir=destination.parent))
    try:
        (temporary / "project.yaml").write_text(
            yaml.safe_dump(project, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        for asset in project["assets"]:
            source = _resolve_project_asset(project_path, asset)
            target = temporary / asset["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        temporary.replace(destination)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    return destination


def instantiate_template(
    template_id: str,
    destination: Path,
    *,
    repo_root: Path,
    project_id: str,
    title: str,
    source_idea: str,
) -> Path:
    if not _TEMPLATE_ID.fullmatch(template_id):
        raise template_unsafe("Template id must be a safe lowercase slug.")
    template_root = repo_root.resolve() / "templates" / template_id
    template_project = template_root / "project.yaml"
    if destination.exists():
        raise template_unsafe(f"Project destination already exists: {destination}")
    project = load_project(template_project)
    project.update({"project_id": project_id, "title": title, "source_idea": source_idea})
    if _find_secret_path(project):
        raise template_unsafe("Template contains a credential field.")
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent))
    try:
        for asset in project["assets"]:
            source = _resolve_project_asset(template_project, asset)
            target = temporary / asset["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        (temporary / "project.yaml").write_text(
            yaml.safe_dump(project, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        load_project(temporary / "project.yaml")
        temporary.replace(destination)
    except Exception:
        if temporary.exists():
            shutil.rmtree(temporary)
        raise
    return destination / "project.yaml"


def _validate_project_semantics(project_path: Path, project: dict[str, Any]) -> None:
    assets = project["assets"]
    asset_ids = [item["asset_id"] for item in assets]
    if len(asset_ids) != len(set(asset_ids)):
        raise project_invalid("Project asset_id values must be unique.", error_path="$.assets")
    shot_ids = [item["shot_id"] for item in project["shots"]]
    if len(shot_ids) != len(set(shot_ids)):
        raise project_invalid("Project shot_id values must be unique.", error_path="$.shots")
    total = sum(float(shot["cut_duration_seconds"]) for shot in project["shots"])
    if abs(total - float(project["target_duration_seconds"])) > 1.0:
        raise project_invalid(
            "Shot cut durations must total target_duration_seconds within 1 second.",
            error_path="$.target_duration_seconds",
        )
    by_id = {item["asset_id"]: item for item in assets}
    for asset in assets:
        _resolve_project_asset(project_path, asset)
    for index, shot in enumerate(project["shots"]):
        generation = float(shot["generation_duration_seconds"])
        if float(shot["trim_in_seconds"]) + float(shot["cut_duration_seconds"]) > generation:
            raise project_invalid(
                "trim_in_seconds + cut_duration_seconds exceeds generated duration.",
                error_path=f"$.shots[{index}]",
            )
        render = shot["render"]
        referenced = _render_asset_ids(render)
        missing = [asset_id for asset_id in referenced if asset_id not in by_id]
        if missing:
            raise project_invalid(
                f"Shot references unknown assets: {', '.join(missing)}",
                error_path=f"$.shots[{index}].render",
            )
        _validate_render_roles(shot, render, by_id, index)
        keyframe = shot.get("keyframe_asset_id")
        if keyframe and keyframe not in referenced:
            raise project_invalid(
                "keyframe_asset_id must be bound to the shot render inputs.",
                error_path=f"$.shots[{index}].keyframe_asset_id",
            )
    if project["shots"][-1]["transition_to_next"] != "end":
        raise project_invalid(
            "The final shot transition_to_next must be end.", error_path="$.shots"
        )


def _validate_render_roles(
    shot: dict[str, Any], render: dict[str, Any], assets: dict[str, dict[str, Any]], index: int
) -> None:
    mode = render["generation_mode"]
    if mode == "text_to_video":
        if shot["has_legible_face"] or _render_asset_ids(render):
            raise project_invalid(
                "Text-to-video shots must have no legible face and no reference assets.",
                error_path=f"$.shots[{index}].render",
            )
        return
    if mode == "first_last_frame":
        first = render.get("first_frame_asset_id")
        allowed = {first, render.get("last_frame_asset_id")} - {None}
        if not first or any(assets[item]["kind"] != "image" for item in allowed):
            raise project_invalid(
                "first_last_frame requires an image first_frame_asset_id "
                "and an optional image last frame.",
                error_path=f"$.shots[{index}].render",
            )
        if shot["has_legible_face"] and shot.get("keyframe_asset_id") != first:
            raise project_invalid(
                "A face-visible first_last_frame shot must approve its first frame "
                "as the keyframe.",
                error_path=f"$.shots[{index}].keyframe_asset_id",
            )
    else:
        images = render.get("reference_image_asset_ids", [])
        videos = render.get("reference_video_asset_ids", [])
        audios = render.get("reference_audio_asset_ids", [])
        if not images and not videos:
            raise project_invalid(
                "reference_to_video requires at least one image or video.",
                error_path=f"$.shots[{index}].render",
            )
        expected = ((images, "image"), (videos, "video"), (audios, "audio"))
        if any(assets[item]["kind"] != kind for values, kind in expected for item in values):
            raise project_invalid(
                "A referenced asset kind does not match its render slot.",
                error_path=f"$.shots[{index}].render",
            )
    keyframe = shot.get("keyframe_asset_id")
    if keyframe and (keyframe not in assets or assets[keyframe]["kind"] != "image"):
        raise project_invalid(
            "keyframe_asset_id must reference an image asset.",
            error_path=f"$.shots[{index}].keyframe_asset_id",
        )


def _shot_script_mapping(
    project: dict[str, Any], shot: dict[str, Any], assets: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    render = shot["render"]
    mode = render["generation_mode"]
    script: dict[str, Any] = {
        "schema_version": 3
        if any(item["kind"] in {"video", "audio"} for item in assets.values())
        else 2,
        "project_id": project["project_id"],
        "project_shot_id": shot["shot_id"],
        "title": f"{project['title']} — {shot['shot_id']}"[:120],
        "source_idea": project["source_idea"],
        "prompt": render["prompt"],
        "duration_seconds": shot["generation_duration_seconds"],
        "ratio": project["ratio"],
        "resolution": project["resolution"],
        "watermark": project["watermark"],
        "output_name": f"{shot['shot_id'].lower()}.mp4",
        "generation_mode": mode,
    }
    inputs: dict[str, Any] = {}
    if mode == "first_last_frame":
        inputs["first_frame"] = _image_script_asset(assets[render["first_frame_asset_id"]])
        if render.get("last_frame_asset_id"):
            inputs["last_frame"] = _image_script_asset(assets[render["last_frame_asset_id"]])
    elif mode == "reference_to_video":
        image_ids = render.get("reference_image_asset_ids", [])
        video_ids = render.get("reference_video_asset_ids", [])
        audio_ids = render.get("reference_audio_asset_ids", [])
        if image_ids:
            inputs["reference_images"] = [_image_script_asset(assets[item]) for item in image_ids]
        if video_ids:
            inputs["reference_videos"] = [_media_script_asset(assets[item]) for item in video_ids]
        if audio_ids:
            inputs["reference_audios"] = [_media_script_asset(assets[item]) for item in audio_ids]
    if inputs:
        script["inputs"] = inputs
    return script


def _image_script_asset(asset: dict[str, Any]) -> dict[str, Any]:
    return {key: asset[key] for key in ("path", "sha256", "purpose")}


def _media_script_asset(asset: dict[str, Any]) -> dict[str, Any]:
    return {key: asset[key] for key in ("kind", "path", "sha256", "purpose")}


def _render_asset_ids(render: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for key in ("first_frame_asset_id", "last_frame_asset_id"):
        if render.get(key):
            values.append(render[key])
    for key in (
        "reference_image_asset_ids",
        "reference_video_asset_ids",
        "reference_audio_asset_ids",
    ):
        values.extend(render.get(key, []))
    return list(dict.fromkeys(values))


def _find_shot(project: dict[str, Any], shot_id: str) -> dict[str, Any]:
    try:
        return next(item for item in project["shots"] if item["shot_id"] == shot_id)
    except StopIteration as exc:
        raise project_invalid(f"Unknown shot_id: {shot_id}") from exc


def _project_run_records(
    repo_root: Path,
    project: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    records: dict[str, list[dict[str, Any]]] = {}
    run_root = repo_root.resolve() / "projects" / project["project_id"] / "runs"
    shot_ids = {shot["shot_id"] for shot in project["shots"]}
    if not run_root.exists():
        return records
    for record_path in sorted(run_root.glob("*/run.json")):
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise project_invalid(f"Cannot read run record: {record_path}") from exc
        if not isinstance(record, dict):
            raise project_invalid(f"Run record is not an object: {record_path}")
        shot_id = record.get("shot_id")
        if shot_id not in shot_ids:
            continue
        records.setdefault(shot_id, []).append({**record, "record": str(record_path)})
    return records


def _latest_successful_assembly(repo_root: Path, project_id: str) -> dict[str, Any] | None:
    assembly_root = repo_root.resolve() / "projects" / project_id / "assemblies"
    successful: list[dict[str, Any]] = []
    for record_path in assembly_root.glob("*/assembly.json") if assembly_root.exists() else ():
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise project_invalid(f"Cannot read assembly record: {record_path}") from exc
        if isinstance(record, dict) and record.get("status") == "succeeded":
            successful.append({**record, "record": str(record_path)})
    if not successful:
        return None
    selected = max(successful, key=lambda item: str(item.get("updated_at", "")))
    return {
        "assembly_id": selected.get("assembly_id"),
        "status": selected.get("status"),
        "record": selected.get("record"),
        "artifact": selected.get("artifact"),
        "manifest_path": selected.get("manifest_path"),
    }


def _shot_status(
    project_path: Path,
    shot: dict[str, Any],
    records: list[dict[str, Any]],
    *,
    resolution: str,
) -> dict[str, Any]:
    ordered = sorted(records, key=lambda item: str(item.get("updated_at", "")), reverse=True)
    successful = next((item for item in ordered if item.get("status") == "succeeded"), None)
    latest = ordered[0] if ordered else None
    if successful:
        status = "succeeded"
        selected = successful
    elif latest and latest.get("status") in {
        "queued",
        "running",
        "timed_out",
        "failed",
    }:
        status = str(latest["status"])
        selected = latest
    elif latest and latest.get("status") == "prepared":
        status = "awaiting_approval"
        selected = latest
    else:
        selected = None
        try:
            require_shot_keyframe_approval(project_path, shot)
        except VideoFlowError as exc:
            if exc.error_type != "/errors/keyframe-approval-required":
                raise
            status = "needs_keyframe_approval"
        else:
            status = "awaiting_approval"
    return {
        "shot_id": shot["shot_id"],
        "status": status,
        "beat": shot["beat"],
        "pivot": shot["pivot"],
        "story_function": shot["story_function"],
        "prompt": shot["render"]["prompt"],
        "generation_mode": shot["render"]["generation_mode"],
        "duration_seconds": shot["generation_duration_seconds"],
        "resolution": resolution,
        "run_id": selected.get("run_id") if selected else None,
        "record": selected.get("record") if selected else None,
        "requires_cost_confirmation": status in {"awaiting_approval", "failed"},
    }


def _resolve_project_asset(project_path: Path, asset: dict[str, Any]) -> Path:
    relative = Path(asset["path"])
    project_dir = project_path.resolve().parent
    if relative.is_absolute() or ".." in relative.parts or "\\" in asset["path"]:
        raise project_invalid(f"Asset path must stay inside the project: {asset['path']}")
    raw = project_dir / relative
    if raw.is_symlink():
        raise project_invalid(f"Project assets must not be symbolic links: {asset['path']}")
    try:
        candidate = raw.resolve(strict=True)
    except OSError as exc:
        raise project_invalid(f"Project asset does not exist: {asset['path']}") from exc
    allowed = {
        "image": _IMAGE_EXTENSIONS,
        "video": _VIDEO_EXTENSIONS,
        "audio": _AUDIO_EXTENSIONS,
    }[asset["kind"]]
    if not candidate.is_relative_to(project_dir) or not candidate.is_file():
        raise project_invalid(f"Project asset path is unsafe: {asset['path']}")
    if candidate.suffix.lower() not in allowed:
        raise project_invalid(f"Project asset extension does not match kind: {asset['path']}")
    if _sha256(candidate) != asset["sha256"]:
        raise project_invalid(f"Project asset SHA-256 does not match: {asset['path']}")
    return candidate


def _copy_if_identical(source: Path, target: Path, digest: str) -> None:
    if target.exists():
        if _sha256(target) != digest:
            raise project_invalid(f"Refusing to overwrite changed materialized asset: {target}")
        return
    temporary = target.with_name(f".{target.name}.part")
    shutil.copy2(source, temporary)
    if _sha256(temporary) != digest:
        temporary.unlink(missing_ok=True)
        raise project_invalid(f"Materialized asset SHA-256 mismatch: {source.name}")
    temporary.replace(target)


def _atomic_write_text(path: Path, value: str) -> None:
    temporary = path.with_name(f".{path.name}.part")
    temporary.write_text(value, encoding="utf-8")
    temporary.replace(path)


def _read_approvals(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    approvals: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise project_invalid("approvals.jsonl contains invalid JSON.") from exc
        if isinstance(value, dict):
            approvals.append(value)
    return approvals


def _find_secret_path(value: object, prefix: str = "$") -> str | None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).lower().replace("-", "_")
            path = f"{prefix}.{key}"
            if normalized in _SECRET_NAMES and item is not None and item != "":
                return path
            found = _find_secret_path(item, path)
            if found:
                return found
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found = _find_secret_path(item, f"{prefix}[{index}]")
            if found:
                return found
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
