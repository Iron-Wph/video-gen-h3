from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from .errors import script_invalid
from .models import VideoScript


def discover_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def default_schema_path() -> Path:
    return discover_repo_root() / "contracts" / "video-script.schema.json"


def load_script(path: Path, *, schema_path: Path | None = None) -> VideoScript:
    source = path.resolve()
    try:
        raw: Any = yaml.safe_load(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise script_invalid(f"Script file does not exist: {source}") from exc
    except (OSError, yaml.YAMLError) as exc:
        raise script_invalid(f"Cannot read YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise script_invalid("The YAML document must be an object.")

    project_id = raw.get("project_id")
    event_project_id = project_id if isinstance(project_id, str) and project_id else "unknown"

    contract = schema_path or default_schema_path()
    try:
        schema: Any = yaml.safe_load(contract.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
    except (OSError, yaml.YAMLError, SchemaError) as exc:
        raise script_invalid(f"Cannot load script contract: {exc}") from exc

    errors = sorted(validator.iter_errors(raw), key=lambda item: list(item.absolute_path))
    if errors:
        first = errors[0]
        field_path = "$" + "".join(f"[{part!r}]" for part in first.absolute_path)
        raise script_invalid(
            first.message,
            project_id=event_project_id,
            error_path=field_path,
        )

    return VideoScript.from_mapping(raw)
