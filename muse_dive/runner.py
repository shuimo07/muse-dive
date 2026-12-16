"""The run loop: capture -> plan -> validate -> risk gate -> execute -> audit.

Stop conditions: planner returns ``done``, planner returns no actions,
``max_steps`` is reached, or a risky action is blocked by the gate.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .actions import Action
from .audit import AuditLog
from .capture import Frame
from .executor import Executor
from .planner import Planner
from .task import TaskSpec

ConfirmFn = Callable[[Action], bool]


@dataclass
class RunResult:
    status: str  # done | empty_plan | max_steps | blocked_risky
    steps: int = 0
    actions: list[dict] = field(default_factory=list)


def run_task(task: TaskSpec, planner: Planner, executor: Executor,
             frame: Frame | None = None, audit: AuditLog | None = None,
             execute: bool = False,
             confirm: ConfirmFn | None = None) -> RunResult:
    audit = audit or AuditLog(None)
    history: list[dict] = []
    result = RunResult(status="max_steps")
    audit.log("run_start", goal=task.goal, max_steps=task.max_steps,
              execute=execute, executor=executor.name)
    for step in range(1, task.max_steps + 1):
        actions = planner.plan(task.goal, frame, history)
        audit.log("plan", step=step, actions=[a.to_dict() for a in actions])
        if not actions:
            result.status = "empty_plan"
            break
        result.steps = step
        stop = False
        for action in actions:
            if action.type == "done":
                result.status = "done"
                stop = True
                break
            if execute and action.risky:
                allowed = bool(task.confirm_risky) or bool(confirm and confirm(action))
                audit.log("risk_gate", step=step, action=action.to_dict(),
                          allowed=allowed)
                if not allowed:
                    result.status = "blocked_risky"
                    stop = True
                    break
            outcome = executor.execute(action)
            record = {**action.to_dict(), "outcome": outcome, "step": step}
            history.append(record)
            result.actions.append(record)
            audit.log("action", **record)
        if stop:
            break
    audit.log("run_end", status=result.status, steps=result.steps,
              actions=len(result.actions))
    return result
