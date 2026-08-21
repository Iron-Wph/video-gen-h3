from __future__ import annotations

import fcntl
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from .errors import VideoFlowError


@contextmanager
def paid_render_lock(repo_root: Path, run_id: str) -> Iterator[None]:
    lock_path = repo_root / ".runtime" / "render.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle: BinaryIO = lock_path.open("a+b")
    locked = False
    try:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except BlockingIOError as exc:
            raise VideoFlowError(
                "/errors/render-busy",
                "Another paid render is already active",
                "No workflow was submitted. Wait for the active local render to finish.",
                13,
            ) from exc
        metadata = {
            "pid": os.getpid(),
            "run_id": run_id,
            "started_at": datetime.now(UTC).isoformat(),
        }
        handle.seek(0)
        handle.truncate()
        handle.write((json.dumps(metadata) + "\n").encode())
        handle.flush()
        os.fsync(handle.fileno())
        yield
    finally:
        try:
            if locked:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()
