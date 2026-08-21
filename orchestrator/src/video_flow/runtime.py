from __future__ import annotations

import json
import os
import shutil
import signal
import stat
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

RUNTIME_DIR = ".runtime"
COMFY_DIR = "ComfyUI"
CUSTOM_NODE_NAME = "ComfyUI-MiniMaxH3-API"
PID_NAME = "comfyui.pid"
LOG_NAME = "comfyui.log"
COMFY_URL = "http://127.0.0.1:8188"


def _run(command: list[str], *, cwd: Path | None = None) -> str:
    completed = subprocess.run(
        command,
        cwd=cwd,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return completed.stdout.strip()


def _runtime_contract(repo_root: Path) -> dict[str, Any]:
    value = json.loads((repo_root / "runtime" / "comfyui.json").read_text(encoding="utf-8"))
    required = {"repository", "tag", "commit", "python", "requirements_lock"}
    if not required <= value.keys():
        raise RuntimeError("ComfyUI runtime contract is incomplete.")
    return value


def setup_runtime(repo_root: Path) -> dict[str, object]:
    repo_root = repo_root.resolve()
    contract = _runtime_contract(repo_root)
    runtime_dir = repo_root / RUNTIME_DIR
    comfy_dir = runtime_dir / COMFY_DIR
    python = comfy_dir / ".venv" / "bin" / "python"
    lock_path = repo_root / str(contract["requirements_lock"])
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv is required to build the local ComfyUI runtime.")

    runtime_dir.mkdir(parents=True, exist_ok=True)
    if not comfy_dir.exists():
        _run(
            [
                "git",
                "clone",
                "--filter=blob:none",
                "--branch",
                str(contract["tag"]),
                "--depth",
                "1",
                str(contract["repository"]),
                str(comfy_dir),
            ]
        )
    actual_commit = _run(["git", "rev-parse", "HEAD"], cwd=comfy_dir)
    if actual_commit != contract["commit"]:
        raise RuntimeError(
            "ComfyUI checkout does not match the pinned commit; refusing to mutate it."
        )
    if not python.exists():
        _run([uv, "venv", "--python", str(contract["python"]), str(comfy_dir / ".venv")])
    _run([uv, "pip", "install", "--python", str(python), "-r", str(lock_path)])

    custom_nodes = comfy_dir / "custom_nodes"
    custom_nodes.mkdir(exist_ok=True)
    link = custom_nodes / CUSTOM_NODE_NAME
    if os.path.lexists(link):
        if not link.is_symlink() or link.resolve() != repo_root:
            raise RuntimeError("The ComfyUI custom-node destination is already occupied.")
    else:
        link.symlink_to(repo_root, target_is_directory=True)

    return {
        "tag": contract["tag"],
        "commit": actual_commit,
        "python": _run([str(python), "--version"]),
        "custom_node": str(link),
    }


def _dotenv(repo_root: Path) -> dict[str, str]:
    path = repo_root / ".env"
    if not path.exists():
        return {}
    if stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise RuntimeError(".env must have file mode 0600 before credentials are loaded.")
    allowed = {"MINIMAX_H3_TOKEN", "MINIMAX_H3_BASE_URL"}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            raise RuntimeError("Invalid .env line; expected KEY=VALUE.")
        key, value = line.split("=", 1)
        key = key.strip()
        if key not in allowed:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def _pid_path(repo_root: Path) -> Path:
    return repo_root / RUNTIME_DIR / PID_NAME


def _process_command(pid: int) -> str:
    completed = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    return completed.stdout.strip()


def _verified_pid(repo_root: Path) -> int | None:
    pid_path = _pid_path(repo_root)
    if not pid_path.exists():
        return None
    try:
        pid = int(pid_path.read_text(encoding="utf-8").strip())
    except ValueError:
        return None
    expected_main = str((repo_root / RUNTIME_DIR / COMFY_DIR / "main.py").resolve())
    return pid if expected_main in _process_command(pid) else None


def _wait_ready(process: subprocess.Popen[bytes], *, timeout: float = 90) -> None:
    deadline = time.monotonic() + timeout
    endpoint = f"{COMFY_URL}/object_info"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                "ComfyUI exited before becoming ready; inspect .runtime/comfyui.log."
            )
        try:
            with urllib.request.urlopen(endpoint, timeout=1) as response:  # noqa: S310
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(0.25)
    raise RuntimeError("Timed out waiting for local ComfyUI readiness.")


def start_runtime(repo_root: Path) -> dict[str, object]:
    repo_root = repo_root.resolve()
    setup_runtime(repo_root)
    current_pid = _verified_pid(repo_root)
    if current_pid is not None:
        return {"pid": current_pid, "url": COMFY_URL, "already_running": True}

    runtime_dir = repo_root / RUNTIME_DIR
    comfy_dir = runtime_dir / COMFY_DIR
    python = comfy_dir / ".venv" / "bin" / "python"
    main = comfy_dir / "main.py"
    log_path = runtime_dir / LOG_NAME
    environment = os.environ.copy()
    for key, value in _dotenv(repo_root).items():
        environment.setdefault(key, value)
    command = [
        str(python),
        str(main),
        "--listen",
        "127.0.0.1",
        "--port",
        "8188",
        "--disable-auto-launch",
        "--cpu",
    ]
    with log_path.open("ab") as log:
        process = subprocess.Popen(
            command,
            cwd=comfy_dir,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    pid_path = _pid_path(repo_root)
    pid_path.write_text(f"{process.pid}\n", encoding="utf-8")
    try:
        _wait_ready(process)
    except Exception:
        process.terminate()
        process.wait(timeout=10)
        pid_path.unlink(missing_ok=True)
        raise
    return {
        "pid": process.pid,
        "url": COMFY_URL,
        "log": str(log_path),
        "already_running": False,
    }


def stop_runtime(repo_root: Path) -> dict[str, object]:
    repo_root = repo_root.resolve()
    pid_path = _pid_path(repo_root)
    pid = _verified_pid(repo_root)
    if pid is None:
        pid_path.unlink(missing_ok=True)
        return {"stopped": False, "detail": "ComfyUI is not running."}
    os.kill(pid, signal.SIGTERM)
    for _ in range(40):
        if not _process_command(pid):
            pid_path.unlink(missing_ok=True)
            return {"stopped": True, "pid": pid}
        time.sleep(0.25)
    raise RuntimeError("ComfyUI did not stop after SIGTERM; no force kill was attempted.")
