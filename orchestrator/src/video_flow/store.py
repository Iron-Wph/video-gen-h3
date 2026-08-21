from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import JobStatus, VideoScript

_ALLOWED_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.PREPARED: frozenset({JobStatus.QUEUED, JobStatus.FAILED}),
    JobStatus.QUEUED: frozenset({JobStatus.RUNNING, JobStatus.FAILED, JobStatus.TIMED_OUT}),
    JobStatus.RUNNING: frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.TIMED_OUT}),
    JobStatus.SUCCEEDED: frozenset(),
    JobStatus.FAILED: frozenset(),
    JobStatus.TIMED_OUT: frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED}),
}

_STATUS_EVENTS = {
    JobStatus.PREPARED: "EVT:script_validated",
    JobStatus.SUCCEEDED: "EVT:render_succeeded",
    JobStatus.FAILED: "EVT:render_failed",
    JobStatus.TIMED_OUT: "EVT:render_failed",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _script_hash(script: VideoScript) -> str:
    payload = {
        "schema_version": script.schema_version,
        "project_id": script.project_id,
        "title": script.title,
        "source_idea": script.source_idea,
        "prompt": script.prompt,
        **script.public_spec(),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


class RunStore:
    def __init__(
        self,
        repo_root: Path,
        script: VideoScript,
        run_id: str | None = None,
        *,
        shot_id: str | None = None,
    ):
        self.run_id = run_id or str(uuid.uuid4())
        self.run_dir = repo_root / "projects" / script.project_id / "runs" / self.run_id
        self.record_path = self.run_dir / "run.json"
        self.run_dir.mkdir(parents=True, exist_ok=False)
        now = _utc_now()
        self._record: dict[str, Any] = {
            "schema_version": 1,
            "run_id": self.run_id,
            "project_id": script.project_id,
            "shot_id": shot_id,
            "script_sha256": _script_hash(script),
            "spec": script.public_spec(),
            "status": JobStatus.PREPARED,
            "prompt_id": None,
            "error": None,
            "artifact": None,
            "events": [
                {
                    "status": JobStatus.PREPARED,
                    "event": _STATUS_EVENTS[JobStatus.PREPARED],
                    "project_id": script.project_id,
                    "schema_version": script.schema_version,
                    "at": now,
                }
            ],
            "created_at": now,
            "updated_at": now,
        }
        self._write()

    @classmethod
    def open(cls, record_path: Path) -> RunStore:
        source = record_path.resolve()
        record = json.loads(source.read_text(encoding="utf-8"))
        store = cls.__new__(cls)
        store.run_id = str(record["run_id"])
        store.run_dir = source.parent
        store.record_path = source
        store._record = record
        return store

    @property
    def status(self) -> JobStatus:
        return JobStatus(self._record["status"])

    def transition(
        self,
        target: JobStatus,
        *,
        prompt_id: str | None = None,
        error: dict[str, Any] | None = None,
        artifact: dict[str, Any] | None = None,
    ) -> None:
        current = self.status
        if target not in _ALLOWED_TRANSITIONS[current]:
            raise ValueError(f"Illegal render transition: {current} -> {target}")
        now = _utc_now()
        self._record["status"] = target
        self._record["updated_at"] = now
        if prompt_id:
            self._record["prompt_id"] = prompt_id
        if error:
            self._record["error"] = error
        if artifact:
            self._record["artifact"] = artifact
        event = {"status": target, "at": now}
        if target in _STATUS_EVENTS:
            event["event"] = _STATUS_EVENTS[target]
        if target is JobStatus.SUCCEEDED:
            created = datetime.fromisoformat(str(self._record["created_at"]))
            event.update(
                {
                    "run_id": self.run_id,
                    "duration_seconds": self._record["spec"]["duration_seconds"],
                    "resolution": self._record["spec"]["resolution"],
                    "elapsed_seconds": max(
                        0.0,
                        (datetime.fromisoformat(now) - created).total_seconds(),
                    ),
                }
            )
        elif target in {JobStatus.FAILED, JobStatus.TIMED_OUT}:
            event.update(
                {
                    "run_id": self.run_id,
                    "stable_error_type": (error or {}).get("type", "/errors/render-failed"),
                }
            )
        self._record["events"].append(event)
        self._write()

    def record_event(self, event_name: str, **metadata: object) -> None:
        now = _utc_now()
        self._record["events"].append(
            {"event": event_name, "run_id": self.run_id, "at": now, **metadata}
        )
        self._record["updated_at"] = now
        self._write()

    def write_video(self, filename: str, video_bytes: bytes) -> dict[str, Any]:
        destination = self.run_dir / filename
        partial = destination.with_suffix(destination.suffix + ".part")
        partial.write_bytes(video_bytes)
        os.replace(partial, destination)
        return {
            "local_path": str(destination),
            "size_bytes": destination.stat().st_size,
            "sha256": hashlib.sha256(video_bytes).hexdigest(),
        }

    def as_dict(self) -> dict[str, Any]:
        return dict(self._record)

    def _write(self) -> None:
        temporary = self.record_path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(self._record, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.record_path)


def load_run_record(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
