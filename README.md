# MuseDive

**A loop-native computer-use agent. Task files in, audit log out, dry-run by default.**

MuseDive lets an AI model look at a screenshot and plan mouse/keyboard
actions — but it is built for *unattended loops* (cron jobs, agent pipelines),
not for talking to your computer. Every run is a task file with a step cap,
every action is validated and written to a JSONL audit log, and nothing
touches your real mouse or keyboard unless you explicitly pass `--execute`.

> Inspired by OpenAI's Skydive and the open-source
> [Freefall](https://github.com/walidboulanouar/freefall) (MIT) by
> Walid Boulanouar. MuseDive is an original, clean-room implementation;
> no Freefall or Skydive code is included. See "How it differs" below.

## 中文简介

MuseDive 是一个为「循环自动化」而生的 computer-use agent：用任务文件
（JSON/YAML）描述目标，模型看截图规划点击/输入/滚动/拖拽，默认
dry-run 只打印不真执行，显式 `--execute` 才动真鼠标键盘，且删除/支付/
发送/密码类危险动作会被风险门拦截确认。每一步都写 JSONL 审计日志，
API key 只走环境变量。灵感来自 OpenAI Skydive 与开源 Freefall（MIT），
本项目为原创 clean-room 实现，不含其代码。

## Quick start

No dependencies — Python 3.10+ standard library only.

```bash
# Offline demo (no key, no network, no real input):
python3 -m muse_dive run examples/task.json --dry-run \
    --fake-plan examples/fake-plan.json

# Real planner, any OpenAI-compatible endpoint:
export MUSE_DIVE_API_KEY=...        # key lives only in the environment
export MUSE_DIVE_MODEL=your-model
export MUSE_DIVE_BASE_URL=https://api.openai.com/v1   # or any compatible gateway / local server
python3 -m muse_dive run examples/task.json --dry-run --screenshot shot.png

# Really execute (Linux/X11, needs xdotool; risk gate still applies):
python3 -m muse_dive run examples/task.json --execute
```

Install as a command: `pip install .` then `muse-dive run task.json --dry-run`.
On a clean Ubuntu image pip/venv may be missing first:
`sudo apt install python3-pip python3-venv xdotool`
(xdotool is only needed for `--execute`; `--dry-run` needs nothing).

## Task files (the loop-native part)

```json
{"goal": "Open the search box, type 'muse dive', stop before submitting",
 "max_steps": 5,
 "screen": {"width": 1920, "height": 1080},
 "planner": {"model": "your-model-name"},
 "confirm_risky": false}
```

A flat YAML subset is also accepted (`examples/task.yaml`). Task files must
never contain secrets — the loader rejects `api_key`/`password`/`token`
fields. Queue task files from cron, replay them, diff their audit logs.

## How it works

```
capture (file or screen) -> planner (any model) -> validate actions
    -> risk gate -> executor (dry-run | xdotool) -> JSONL audit log
```

- **Actions**: `click`, `type`, `scroll`, `key`, `drag`, `wait`, `done`,
  coordinates normalized to a 0..1000 grid, bounds-checked.
- **Planner**: OpenAI-compatible `/chat/completions` over stdlib HTTP;
  screenshot sent as a data URI. Swap models/gateways via env vars.
- **Stop conditions**: `done`, empty plan, `max_steps`, or a blocked risky
  action.
- **Audit**: append-only JSONL (`muse-dive-audit.jsonl` by default) with
  secret redaction; keys are never logged.

## Safety model

- **Dry-run by default.** Real input requires `--execute`.
- **Risk gate.** Actions whose text/reason mention delete / pay / purchase /
  send / submit / password / transfer (incl. Chinese keywords) or dangerous
  key combos are blocked in execute mode unless a human confirms at the
  prompt (or the task explicitly sets `confirm_risky`).
- **Keys from environment only**, never from task files, never logged.
- **Honest MVP scope**: no voice input, no real-time streaming, no
  accessibility-tree reading, no macOS/Windows executor yet (Linux/X11 via
  xdotool; screenshot via scrot/gnome-screenshot/import/screencapture or a
  file). A screen-watching agent can see whatever is on screen — do not run
  it over password or payment pages.

## How it differs

| | Skydive (OpenAI) | Freefall | MuseDive |
|---|---|---|---|
| Input | Voice + screen, real time | Voice + screen, streaming | Task file + screenshot |
| Built for | Interactive desktop use | Interactive desktop use | Unattended loops / cron |
| Models | OpenAI only | Any model | Any OpenAI-compatible endpoint |
| Default mode | Acts | Dry-run | Dry-run |
| Audit | — | Local timing logs | JSONL audit per action, secret-redacted |
| Platform | macOS | macOS first | Linux first, stdlib only |
| License | Proprietary | MIT | MIT |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Tests use a fake planner/executor only: no mouse, no network, no key.
They cover coordinate bounds, empty/garbage plans, risky-action blocking,
audit-log secret redaction, and the CLI dry-run path.

## Roadmap

- [ ] macOS/Windows executors behind the same interface
- [ ] Accessibility-tree / DOM grounding to cut screenshot tokens
- [ ] Per-app allowlist and private (single-window) capture
- [ ] Voice input as an optional front-end that writes task files
- [ ] Benchmark harness: same tasks, different models, success + cost

## License

MIT © 2026 shuimo07. Concept inspired by Skydive and
[Freefall](https://github.com/walidboulanouar/freefall) (MIT, Walid
Boulanouar); this codebase is an original implementation.

## Input backends & capture privacy (2026-12-21)

Inspired by [Skypro](https://github.com/tu95/Skypro) (MIT, macOS kernel
virtual HID + window mirroring), MuseDive now separates *planning* from
*input source* (`muse_dive/backends.py`):

- `DryRunBackend` — records actions, touches nothing (default).
- `HidBackend` — operator-configured HID device for apps that ignore
  synthetic events; refuses to start without an explicit device, never
  auto-escalates. Use it to make input *work*, not to hide automation
  from services that prohibit it.
- `PrivacyMask` — rectangles blanked out before a screenshot reaches a
  model, so passwords/private windows never leave the machine.
