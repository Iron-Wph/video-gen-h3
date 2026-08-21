"""Command-line entrypoint for the local video workflow."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from .adapters import FakeComfyAdapter
from .errors import VideoFlowError
from .schema import discover_repo_root, load_script
from .service import render_script, script_summary
from .store import load_run_record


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

    status = subcommands.add_parser("status", help="Read a local run record")
    status.add_argument("record", type=Path)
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
            _emit(load_run_record(args.record), as_json=True)
            return 0
        if args.command == "render":
            script = load_script(args.script)
            review = script_summary(script)
            if not args.json:
                _emit(review, as_json=False)
            if not args.fake:
                raise VideoFlowError(
                    "/errors/comfy-unreachable",
                    "Real ComfyUI adapter is not available yet",
                    "WI-001 only supports --fake; no workflow was submitted.",
                    10,
                )
            store = asyncio.run(
                render_script(
                    args.script,
                    adapter=FakeComfyAdapter(),
                    repo_root=args.repo_root.resolve(),
                    confirm_cost=args.confirm_cost,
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
