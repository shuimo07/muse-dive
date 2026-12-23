"""CLI: muse-dive run task.json --dry-run | --execute ; muse-dive validate."""
from __future__ import annotations

import argparse
import json
import os
import sys

from .audit import AuditLog
from .capture import capture_screen, frame_from_file
from .executor import DryRunExecutor, XdotoolExecutor
from .planner import FakePlanner, OpenAICompatiblePlanner
from .runner import run_task
from .task import load_task


def _confirm_prompt(action) -> bool:
    if not sys.stdin.isatty():
        return False
    answer = input(f"Risky action {action.to_dict()} — execute? [y/N] ")
    return answer.strip().lower() in ("y", "yes")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="muse-dive",
                                     description="Loop-native computer-use agent (dry-run by default)")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run a task spec file")
    run_p.add_argument("task")
    mode = run_p.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="plan and print only (default)")
    mode.add_argument("--execute", action="store_true",
                      help="really inject mouse/keyboard input (risk gate still applies)")
    run_p.add_argument("--screenshot", help="image file to plan against instead of live capture")
    run_p.add_argument("--fake-plan", help="JSON file of canned planner steps (offline demo)")
    run_p.add_argument("--log", default="muse-dive-audit.jsonl", help="audit JSONL path")
    run_p.add_argument("--confirm-risky", action="store_true",
                       help="pre-confirm risky actions in execute mode (use with care)")

    val_p = sub.add_parser("validate", help="check a task spec file")
    val_p.add_argument("task")

    args = parser.parse_args(argv)
    task = load_task(args.task)

    if args.command == "validate":
        print(json.dumps({"goal": task.goal, "max_steps": task.max_steps,
                          "confirm_risky": task.confirm_risky}, ensure_ascii=False))
        return 0

    if args.confirm_risky:
        task.confirm_risky = True

    shot = args.screenshot or task.screenshot_path
    frame = frame_from_file(shot) if shot else (
        None if args.fake_plan else capture_screen())

    planner = (FakePlanner.from_file(args.fake_plan) if args.fake_plan
               else OpenAICompatiblePlanner(model=task.model, base_url=task.base_url))
    try:
        executor = (XdotoolExecutor(task.screen_width, task.screen_height)
                    if args.execute else DryRunExecutor())
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    secrets = tuple(v for v in (os.environ.get("MUSE_DIVE_API_KEY"),
                                os.environ.get("OPENAI_API_KEY")) if v)
    audit = AuditLog(args.log, secrets=secrets)

    result = run_task(task, planner, executor, frame=frame, audit=audit,
                      execute=args.execute, confirm=_confirm_prompt)
    for record in result.actions:
        print(f"step {record['step']}: {record['outcome']} {record}")
    print(json.dumps({"status": result.status, "steps": result.steps,
                      "actions": len(result.actions), "audit_log": args.log}))
    return 0 if result.status in ("done", "empty_plan") else 2


if __name__ == "__main__":
    raise SystemExit(main())
