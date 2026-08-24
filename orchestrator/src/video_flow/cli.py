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
from .assembly import assemble_project
from .errors import VideoFlowError, keyframe_approval_required
from .project import (
    approve_asset,
    instantiate_template,
    load_project,
    materialize_shot,
    next_shot,
    project_status,
    project_summary,
    require_shot_render_ready,
    save_template,
)
from .runtime import setup_runtime, start_runtime, stop_runtime
from .schema import discover_repo_root, load_script
from .service import recover_run, render_project_shot, render_script, script_summary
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

    assemble = subcommands.add_parser("assemble", help="Assemble successful shots locally")
    assemble.add_argument("project", type=Path)
    assemble.add_argument("--repo-root", type=Path, default=discover_repo_root())

    project = subcommands.add_parser("project", help="Validate and materialize multi-shot projects")
    project_actions = project.add_subparsers(dest="project_action", required=True)
    project_validate = project_actions.add_parser("validate")
    project_validate.add_argument("project", type=Path)
    project_materialize = project_actions.add_parser("materialize")
    project_materialize.add_argument("project", type=Path)
    project_materialize.add_argument("shot_id")
    project_next = project_actions.add_parser("next")
    project_next.add_argument("project", type=Path)
    project_next.add_argument("--repo-root", type=Path, default=discover_repo_root())
    project_status_parser = project_actions.add_parser("status")
    project_status_parser.add_argument("project", type=Path)
    project_status_parser.add_argument("--repo-root", type=Path, default=discover_repo_root())
    project_render = project_actions.add_parser("render-shot")
    project_render.add_argument("project", type=Path)
    project_render.add_argument("shot_id")
    project_render.add_argument("--fake", action="store_true")
    project_render.add_argument("--confirm-cost", action="store_true")
    project_render.add_argument("--repo-root", type=Path, default=discover_repo_root())
    project_render.add_argument("--comfy-url", default="http://127.0.0.1:8188")

    asset = subcommands.add_parser("asset", help="Record local asset approvals")
    asset_actions = asset.add_subparsers(dest="asset_action", required=True)
    asset_approve = asset_actions.add_parser("approve")
    asset_approve.add_argument("project", type=Path)
    asset_approve.add_argument("asset_id")
    asset_approve.add_argument("--confirm", action="store_true")

    template = subcommands.add_parser(
        "template", help="Save and instantiate safe project templates"
    )
    template_actions = template.add_subparsers(dest="template_action", required=True)
    template_save = template_actions.add_parser("save")
    template_save.add_argument("project", type=Path)
    template_save.add_argument("template_id")
    template_save.add_argument("--repo-root", type=Path, default=discover_repo_root())
    template_instantiate = template_actions.add_parser("instantiate")
    template_instantiate.add_argument("template_id")
    template_instantiate.add_argument("destination", type=Path)
    template_instantiate.add_argument("--project-id", required=True)
    template_instantiate.add_argument("--title", required=True)
    template_instantiate.add_argument("--source-idea", required=True)
    template_instantiate.add_argument("--repo-root", type=Path, default=discover_repo_root())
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
        if args.command == "project":
            if args.project_action == "validate":
                project = load_project(args.project)
                _emit({"valid": True, **project_summary(project)}, as_json=args.json)
                return 0
            if args.project_action == "materialize":
                script_path = materialize_shot(args.project, args.shot_id)
                script = load_script(script_path)
                _emit(
                    {
                        "materialized": str(script_path),
                        "shot_id": args.shot_id,
                        **script_summary(script),
                    },
                    as_json=args.json,
                )
                return 0
            if args.project_action == "next":
                _emit(
                    next_shot(args.project, repo_root=args.repo_root.resolve()),
                    as_json=True,
                )
                return 0
            if args.project_action == "status":
                _emit(
                    project_status(args.project, repo_root=args.repo_root.resolve()),
                    as_json=True,
                )
                return 0
            if args.project_action == "render-shot":
                require_shot_render_ready(
                    args.project,
                    args.shot_id,
                    repo_root=args.repo_root.resolve(),
                )
                script_path = materialize_shot(args.project, args.shot_id)
                review = {"shot_id": args.shot_id, **script_summary(load_script(script_path))}
                warning = _storage_warning(args.repo_root.resolve())
                if warning:
                    print(f"warning: {warning}", file=sys.stderr)
                if not args.json:
                    _emit(review, as_json=False)
                store = asyncio.run(
                    render_project_shot(
                        args.project,
                        args.shot_id,
                        adapter=(
                            FakeComfyAdapter() if args.fake else _real_adapter(args.comfy_url)
                        ),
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
        if args.command == "asset":
            if not args.confirm:
                raise keyframe_approval_required(
                    "No approval was recorded. Re-run with --confirm after reviewing the asset."
                )
            event = approve_asset(args.project, args.asset_id)
            _emit(event, as_json=True)
            return 0
        if args.command == "template":
            if args.template_action == "save":
                destination = save_template(
                    args.project,
                    args.template_id,
                    repo_root=args.repo_root,
                )
                _emit({"template": args.template_id, "path": str(destination)}, as_json=True)
                return 0
            project_path = instantiate_template(
                args.template_id,
                args.destination,
                repo_root=args.repo_root,
                project_id=args.project_id,
                title=args.title,
                source_idea=args.source_idea,
            )
            _emit({"project": str(project_path), "project_id": args.project_id}, as_json=True)
            return 0
        if args.command == "validate":
            script = load_script(args.script)
            _emit({"valid": True, **script_summary(script)}, as_json=args.json)
            return 0
        if args.command == "assemble":
            record = assemble_project(args.project, repo_root=args.repo_root.resolve())
            _emit(record, as_json=True)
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
