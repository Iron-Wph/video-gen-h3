"""Command-line entrypoint for the local video workflow."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from .adapters import (
    ALL_SUPPORTED_NODES,
    REQUIRED_NODES,
    AiohttpComfyAdapter,
    FakeComfyAdapter,
)
from .errors import VideoFlowError
from .runtime import setup_runtime, start_runtime, stop_runtime
from .schema import discover_repo_root, load_script
from .service import recover_run, render_script, script_summary
from .store import load_run_record

RUN_WARNING_LIMIT = 100
BYTE_WARNING_LIMIT = 10 * 1024**3


def _storage_warning(
    repo_root: Path,
    *,
    run_limit: int = RUN_WARNING_LIMIT,
    byte_limit: int = BYTE_WARNING_LIMIT,
) -> str | None:
    projects = repo_root / "projects"
    if not projects.exists():
        return None
    run_records = list(projects.glob("*/runs/*/run.json"))
    total_bytes = sum(path.stat().st_size for path in projects.rglob("*") if path.is_file())
    if len(run_records) > run_limit or total_bytes > byte_limit:
        return (
            "Local video data is above the maintenance threshold: "
            f"runs={len(run_records)}, bytes={total_bytes}. Archive old runs before continuing."
        )
    return None


def _real_adapter(base_url: str) -> AiohttpComfyAdapter:
    try:
        return AiohttpComfyAdapter(base_url)
    except ValueError as exc:
        raise VideoFlowError(
            "/errors/endpoint-not-approved",
            "ComfyUI endpoint is not approved",
            str(exc),
            10,
        ) from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="video-flow")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    subcommands = parser.add_subparsers(dest="command", required=True)

    validate = subcommands.add_parser("validate", help="Validate a Codex-generated script")
    validate.add_argument("script", type=Path)

    render = subcommands.add_parser("render", help="Render one validated single-shot script")
    render.add_argument("script", type=Path)
    render.add_argument("--fake", action="store_true", help="Use the no-network fake adapter")
    render.add_argument(
        "--confirm-cost",
        action="store_true",
        help="Confirm exactly one render submission after reviewing the printed prompt",
    )
    render.add_argument("--repo-root", type=Path, default=discover_repo_root())
    render.add_argument(
        "--comfy-url",
        default="http://127.0.0.1:8188",
        help="Loopback ComfyUI origin",
    )

    probe = subcommands.add_parser("probe", help="Probe local ComfyUI without rendering")
    probe.add_argument("--comfy-url", default="http://127.0.0.1:8188")

    comfy = subcommands.add_parser("comfy", help="Manage the pinned local ComfyUI runtime")
    comfy_actions = comfy.add_subparsers(dest="comfy_action", required=True)
    for action in ("setup", "start", "stop"):
        command = comfy_actions.add_parser(action)
        command.add_argument("--repo-root", type=Path, default=discover_repo_root())

    status = subcommands.add_parser("status", help="Read a local run record")
    status.add_argument("record", type=Path)
    status.add_argument(
        "--recover",
        action="store_true",
        help="Query ComfyUI history for a timed-out run without resubmitting",
    )
    status.add_argument("--comfy-url", default="http://127.0.0.1:8188")
    return parser


def _emit(value: object, *, as_json: bool, stream: TextIO | None = None) -> None:
    output = stream or sys.stdout
    if as_json:
        print(json.dumps(value, ensure_ascii=False, indent=2, default=str), file=output)
    else:
        if isinstance(value, dict):
            for key, item in value.items():
                print(f"{key}: {item}", file=output)
        else:
            print(value, file=output)


def run(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    review: dict[str, object] | None = None
    try:
        if args.command == "validate":
            script = load_script(args.script)
            _emit({"valid": True, **script_summary(script)}, as_json=args.json)
            return 0
        if args.command == "status":
            if args.recover:
                store = asyncio.run(recover_run(args.record, adapter=_real_adapter(args.comfy_url)))
                _emit(store.as_dict(), as_json=True)
            else:
                _emit(load_run_record(args.record), as_json=True)
            return 0
        if args.command == "comfy":
            actions = {
                "setup": setup_runtime,
                "start": start_runtime,
                "stop": stop_runtime,
            }
            try:
                result = actions[args.comfy_action](args.repo_root.resolve())
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                raise VideoFlowError(
                    "/errors/comfy-runtime",
                    "Local ComfyUI runtime operation failed",
                    str(exc),
                    12,
                ) from exc
            _emit(result, as_json=True)
            return 0
        if args.command == "probe":
            adapter = _real_adapter(args.comfy_url)
            try:
                result = asyncio.run(adapter.probe())
            except Exception as exc:
                raise VideoFlowError(
                    "/errors/comfy-unreachable",
                    "Local ComfyUI is unreachable",
                    "The loopback ComfyUI probe failed; no workflow was submitted.",
                    10,
                ) from exc
            _emit(
                {
                    "configured": result.configured,
                    "base_url_origin": result.base_url_origin,
                    "required_nodes": {
                        name: name in result.available_nodes for name in sorted(REQUIRED_NODES)
                    },
                    "missing_nodes": sorted(REQUIRED_NODES - result.available_nodes),
                    "supported_nodes": {
                        name: name in result.available_nodes for name in sorted(ALL_SUPPORTED_NODES)
                    },
                    "missing_supported_nodes": sorted(ALL_SUPPORTED_NODES - result.available_nodes),
                    "available_node_count": len(result.available_nodes),
                },
                as_json=True,
            )
            return 0
        if args.command == "render":
            script = load_script(args.script)
            review = script_summary(script)
            warning = _storage_warning(args.repo_root.resolve())
            if warning:
                print(f"warning: {warning}", file=sys.stderr)
            if not args.json:
                _emit(review, as_json=False)
            store = asyncio.run(
                render_script(
                    args.script,
                    adapter=(FakeComfyAdapter() if args.fake else _real_adapter(args.comfy_url)),
                    repo_root=args.repo_root.resolve(),
                    confirm_cost=args.confirm_cost,
                    enforce_paid_lock=not args.fake,
                )
            )
            _emit(
                {
                    "review": review,
                    "run_id": store.run_id,
                    "status": store.status,
                    "record": str(store.record_path),
                    "artifact": store.as_dict()["artifact"],
                },
                as_json=args.json,
            )
            return 0
    except VideoFlowError as exc:
        problem = exc.as_problem()
        if review is not None:
            problem["review"] = review
        _emit(problem, as_json=True, stream=sys.stderr)
        return exc.exit_code
    except (OSError, json.JSONDecodeError) as exc:
        _emit(
            {
                "type": "/errors/script-invalid",
                "title": "Cannot read local file",
                "detail": str(exc),
            },
            as_json=True,
            stream=sys.stderr,
        )
        return 2
    return 1


def main() -> None:
    raise SystemExit(run())
