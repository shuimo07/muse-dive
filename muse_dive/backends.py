"""Input backends + capture privacy masking.

Architecture note (2026-12-21): inspired by Skypro
(github.com/tu95/Skypro, MIT), which separates *where input comes from*
(kernel virtual HID on macOS) from *what the agent plans*, and mirrors
windows so screenshots can exclude sensitive regions.

MuseDive absorbs the separation, not detection evasion: backends are
explicit, auditable, and chosen by the operator. A HID backend makes
input behave like a real keyboard/mouse for apps that ignore synthetic
events (games, some Electron apps) — it is not used to hide automation
from services that prohibit it. Respect each app's terms.
"""
from dataclasses import dataclass, field


@dataclass
class PrivacyMask:
    """Rectangles (x, y, w, h) blanked out before a screenshot reaches a model."""
    rects: list = field(default_factory=list)

    def add(self, x, y, w, h):
        if w <= 0 or h <= 0:
            raise ValueError("mask rect must have positive size")
        self.rects.append((int(x), int(y), int(w), int(h)))
        return self

    def covers(self, x, y):
        return any(rx <= x < rx + rw and ry <= y < ry + rh
                   for rx, ry, rw, rh in self.rects)


class InputBackend:
    name = "abstract"

    def click(self, x, y, button="left"):
        raise NotImplementedError

    def type_text(self, text):
        raise NotImplementedError

    def key(self, key):
        raise NotImplementedError


class DryRunBackend(InputBackend):
    """Records actions, touches nothing. The default everywhere."""
    name = "dry-run"

    def __init__(self):
        self.actions = []

    def click(self, x, y, button="left"):
        self.actions.append(("click", x, y, button))

    def type_text(self, text):
        self.actions.append(("type", text))

    def key(self, key):
        self.actions.append(("key", key))


class HidBackend(InputBackend):
    """Operator-configured HID device (e.g. USB gadget / virtual HID).

    Deliberately unimplemented without an explicit device path: MuseDive
    never silently escalates from synthetic input to HID input.
    """
    name = "hid"

    def __init__(self, device=None):
        if not device:
            raise ValueError(
                "HID backend requires an explicit device; "
                "refusing to guess or auto-escalate")
        self.device = device

    def click(self, x, y, button="left"):
        raise NotImplementedError(
            f"HID click via {self.device} not wired in this build")

    def type_text(self, text):
        raise NotImplementedError(
            f"HID type via {self.device} not wired in this build")

    def key(self, key):
        raise NotImplementedError(
            f"HID key via {self.device} not wired in this build")


def make_backend(name="dry-run", **kw):
    if name == "dry-run":
        return DryRunBackend()
    if name == "hid":
        return HidBackend(**kw)
    raise ValueError(f"unknown backend: {name}")
