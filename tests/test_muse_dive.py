"""MuseDive tests: fake planner/executor only. No mouse, no network, no key."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from muse_dive.actions import Action, ActionError
from muse_dive.audit import AuditLog
from muse_dive.cli import main
from muse_dive.executor import DryRunExecutor, RecordingExecutor
from muse_dive.planner import FakePlanner, OpenAICompatiblePlanner, parse_actions
from muse_dive.runner import run_task
from muse_dive.task import TaskSpec, load_task

ROOT = Path(__file__).resolve().parents[1]


def task(**kw):
    return TaskSpec.from_dict({"goal": "test goal", **kw})


class TestActions(unittest.TestCase):
    def test_out_of_bounds_rejected(self):
        for raw in ({"type": "click", "x": 1001, "y": 0},
                    {"type": "click", "x": -1, "y": 0},
                    {"type": "drag", "x": 0, "y": 0, "x2": 0, "y2": 5000}):
            with self.assertRaises(ActionError):
                Action.from_dict(raw)

    def test_empty_and_unknown_rejected(self):
        for raw in ({}, None, "click", {"type": "explode"},
                    {"type": "type", "text": ""}, {"type": "key", "key": ""}):
            with self.assertRaises(ActionError):
                Action.from_dict(raw)

    def test_risky_keywords_and_keys(self):
        self.assertTrue(Action.from_dict(
            {"type": "click", "x": 1, "y": 1, "reason": "click Delete"}).risky)
        self.assertTrue(Action.from_dict(
            {"type": "type", "text": "x", "reason": "输入密码"}).risky)
        self.assertTrue(Action.from_dict(
            {"type": "key", "key": "alt+f4"}).risky)
        self.assertFalse(Action.from_dict(
            {"type": "click", "x": 1, "y": 1, "reason": "open menu"}).risky)


class TestPlannerParsing(unittest.TestCase):
    def test_fenced_json(self):
        actions = parse_actions('```json\n[{"type":"done"}]\n```')
        self.assertEqual([a.type for a in actions], ["done"])

    def test_empty_reply_is_empty_plan(self):
        self.assertEqual(parse_actions(""), [])

    def test_garbage_rejected(self):
        with self.assertRaises(ActionError):
            parse_actions("no json here")

    def test_missing_key_fails_closed(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("MUSE_DIVE_API_KEY", "OPENAI_API_KEY")}
        old = dict(os.environ)
        os.environ.clear(); os.environ.update(env)
        try:
            with self.assertRaises(RuntimeError):
                OpenAICompatiblePlanner(model="m").plan("g", None, [])
        finally:
            os.environ.clear(); os.environ.update(old)


class TestRunner(unittest.TestCase):
    def test_dry_run_loop_until_done(self):
        planner = FakePlanner([
            [{"type": "click", "x": 10, "y": 10}],
            [{"type": "done"}],
        ])
        executor = DryRunExecutor()
        result = run_task(task(), planner, executor)
        self.assertEqual(result.status, "done")
        self.assertEqual(len(executor.performed), 1)

    def test_empty_plan_stops(self):
        result = run_task(task(), FakePlanner([]), DryRunExecutor())
        self.assertEqual(result.status, "empty_plan")

    def test_max_steps_caps_loop(self):
        planner = FakePlanner([[{"type": "wait", "seconds": 0}]] * 50)
        result = run_task(task(max_steps=3), planner, DryRunExecutor())
        self.assertEqual(result.status, "max_steps")
        self.assertEqual(result.steps, 3)

    def test_risky_blocked_in_execute_without_confirm(self):
        planner = FakePlanner([[{"type": "click", "x": 1, "y": 1,
                                  "reason": "confirm payment"}]])
        executor = RecordingExecutor()
        result = run_task(task(), planner, executor, execute=True,
                          confirm=lambda a: False)
        self.assertEqual(result.status, "blocked_risky")
        self.assertEqual(executor.performed, [])

    def test_risky_allowed_with_confirm(self):
        planner = FakePlanner([
            [{"type": "click", "x": 1, "y": 1, "reason": "send message"}],
            [{"type": "done"}],
        ])
        executor = RecordingExecutor()
        result = run_task(task(), planner, executor, execute=True,
                          confirm=lambda a: True)
        self.assertEqual(result.status, "done")
        self.assertEqual(len(executor.performed), 1)

    def test_risky_in_dry_run_never_executes(self):
        planner = FakePlanner([
            [{"type": "click", "x": 1, "y": 1, "reason": "delete file"}],
            [{"type": "done"}],
        ])
        executor = DryRunExecutor()
        result = run_task(task(), planner, executor, execute=False)
        self.assertEqual(result.status, "done")
        self.assertTrue(result.actions[0]["risky"])


class TestAuditAndTask(unittest.TestCase):
    def test_audit_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "audit.jsonl"
            audit = AuditLog(log, secrets=("sk-secretvalue",))
            audit.log("x", api_key="sk-secretvalue", note="key is sk-secretvalue ok")
            text = log.read_text()
            self.assertNotIn("sk-secretvalue", text)
            self.assertIn("[redacted]", text)

    def test_task_rejects_secrets_and_bad_steps(self):
        with self.assertRaises(ValueError):
            TaskSpec.from_dict({"goal": "g", "api_key": "sk-x"})
        with self.assertRaises(ValueError):
            TaskSpec.from_dict({"goal": "g", "max_steps": 0})
        with self.assertRaises(ValueError):
            TaskSpec.from_dict({"goal": "  "})

    def test_example_task_files_load(self):
        for name in ("task.json", "task.yaml"):
            spec = load_task(ROOT / "examples" / name)
            self.assertTrue(spec.goal)
            self.assertEqual(spec.max_steps, 5)


class TestCli(unittest.TestCase):
    def test_cli_dry_run_with_fake_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = str(Path(tmp) / "audit.jsonl")
            code = main(["run", str(ROOT / "examples" / "task.json"),
                         "--dry-run",
                         "--fake-plan", str(ROOT / "examples" / "fake-plan.json"),
                         "--log", log])
            self.assertEqual(code, 0)
            events = [json.loads(line) for line in Path(log).read_text().splitlines()]
            self.assertEqual(events[0]["event"], "run_start")
            self.assertEqual(events[-1]["status"], "done")

    def test_cli_validate(self):
        self.assertEqual(main(["validate", str(ROOT / "examples" / "task.json")]), 0)

    def test_cli_execute_without_xdotool_fails_cleanly(self):
        # Clean-desktop regression (Simular Box, 2026-12-17): missing
        # xdotool must be a clean error + exit 2, not a traceback.
        from unittest import mock
        with mock.patch("muse_dive.cli.XdotoolExecutor",
                        side_effect=RuntimeError("xdotool not found")):
            code = main(["run", str(ROOT / "examples" / "task.json"),
                         "--execute",
                         "--fake-plan", str(ROOT / "examples" / "fake-plan.json")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()


def test_backends_and_privacy_mask():
    from muse_dive.backends import PrivacyMask, make_backend
    b = make_backend("dry-run")
    b.click(10, 20); b.type_text("hi"); b.key("Return")
    assert b.actions == [("click", 10, 20, "left"), ("type", "hi"), ("key", "Return")]
    m = PrivacyMask().add(0, 0, 100, 50)
    assert m.covers(10, 10) and not m.covers(200, 10)
    try:
        make_backend("hid")
        assert False, "HID without device must refuse"
    except ValueError:
        pass
