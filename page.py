"""The viewer page: layout, keymap and the play loop (as in FlyIn).

Layout::

    ◆ Codexion · 5 coders · edf · ...                 t = 1234 / 6021 ms
    ╭ Hub ──────────────────────────────╮╭ Progress ──────────╮
    │ coders around the table, dongles  ││ gauges, result     │
    ╰───────────────────────────────────╯╰────────────────────╯
    ╭ Log ──────────────────────────────╮╭ Coders ───────────╮
    │ codexion's output up to now       ││ one row per coder  │
    ╰───────────────────────────────────╯╰────────────────────╯
    Space Play · ← → Event · Tab Focus · ...

``Viewer`` holds the state and has no terminal access, so it can be
tested; ``run_viewer`` connects it to the terminal.
"""

from __future__ import annotations

import sys
import time as clock
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import keymap as k
import molecules
import overlays
import panels
import theme
from canvas import Canvas, Rect
from heap import Lab
from heap_view import draw_heaps, lab_overlay
from hub_view import draw_hub
from keymap import Binding, Keymap
from timeline import Event, Params, Timeline

FRAME_SECONDS = 0.05                 # one redraw tick while playing
SPEEDS = (0.1, 0.25, 0.5, 1.0, 2.0, 4.0)  # simulated ms per real ms
SPEED_START = 3                      # x1: real time
SIDE_MIN, SIDE_MAX, SIDE_SHARE = 34, 52, 0.32
LOG_MIN, LOG_MAX = 5, 12
PROGRESS_HEIGHT = 22

KEYMAP = Keymap([
    Binding((k.SPACE,), "play", "Play", "Play or pause the run"),
    Binding((k.LEFT, k.RIGHT), "step", "Event", "Previous / next instant"),
    Binding((k.TAB,), "focus", "Focus",
            "Move focus: hub (or heaps) / log / coders"),
    Binding((k.UP, k.DOWN), "scroll", "Select",
            "Select a coder (hub, coders), a dongle (heaps) / scroll "
            "the log"),
    Binding(("-", "+"), "speed", "Speed", "Slower / faster playback"),
    Binding((k.HOME, k.END), "jump", "Ends", "Start / end of the run",
            hint=False),
    Binding(("b",), "burnout", "Burnout", "Jump to the burnout",
            hint=False),
    Binding(("h",), "heaps", "Heaps",
            "Switch the hub and the dongles' heaps (waiting queues)"),
    Binding(("L",), "lab", "Heap lab",
            "Open the heap lab: push and pop step by step"),
    Binding(("i",), "issues", "Checks", "List what the log gets wrong"),
    Binding(("?",), "help", "Help", "Show every key"),
    Binding((k.CTRL_K,), "palette", "Commands", "Open the command palette"),
    Binding(("q", k.ESC), "quit", "Quit", "Close what is open, then quit"),
])

# Palette entries run a fixed direction for two-way actions.
_PALETTE_KEYS = {"step": k.RIGHT, "scroll": k.DOWN, "jump": k.END,
                 "speed": "+"}
_FOCUS = ("hub", "log", "coders")
_OVERLAYS = ("help", "palette", "issues", "lab")


@dataclass(frozen=True)
class Layout:
    header: Rect
    hub: Rect
    log: Rect
    progress: Rect
    coders: Rect
    hints: Rect

    @classmethod
    def compute(cls, width: int, height: int) -> Layout:
        body = Rect(0, 1, width, height - 2)
        side_w = max(SIDE_MIN, min(SIDE_MAX, int(body.w * SIDE_SHARE),
                                   body.w // 2))
        main_w = body.w - side_w
        log_h = max(LOG_MIN, min(LOG_MAX, body.h // 3))
        progress_h = min(PROGRESS_HEIGHT, body.h * 2 // 3)
        return cls(
            header=Rect(0, 0, width, 1),
            hub=Rect(0, body.y, main_w, body.h - log_h),
            log=Rect(0, body.y + body.h - log_h, main_w, log_h),
            progress=Rect(main_w, body.y, side_w, progress_h),
            coders=Rect(main_w, body.y + progress_h, side_w,
                        body.h - progress_h),
            hints=Rect(0, height - 1, width, 1),
        )


class Viewer:
    """Page state, key handling and drawing (no terminal access)."""

    def __init__(self, params: Params, events: List[Event]) -> None:
        self.line = Timeline(params, events)
        self.time = 0.0
        self.playing = False
        self.speed = SPEED_START
        self.focus = 0
        self.selected = 1  # coder id
        self.log_scroll = 0
        self.overlay: Optional[str] = None
        self.query = ""
        self.pick = 0
        self.heaps = False   # the hub shows the heaps instead
        self.dongle = 0      # dongle selected in the heaps view
        self.lab = Lab()
        self._actions: Dict[str, Callable[[str], None]] = {
            "play": self._play, "step": self._step, "focus": self._focus,
            "scroll": self._scroll, "speed": self._speed,
            "jump": self._jump, "burnout": self._burnout,
            "issues": self._open, "help": self._open,
            "palette": self._open, "lab": self._open,
            "heaps": self._toggle_heaps,
        }

    @property
    def focused(self) -> str:
        return _FOCUS[self.focus]

    # -------------------------------------------------------------- keys
    def handle(self, key: str) -> bool:
        """Apply one key; return False to quit."""
        if self.overlay == "palette":
            return self._palette_key(key)
        if self.overlay == "lab":
            self._lab_key(key)
            return True
        if self.overlay is not None:
            if key in ("?", "i", k.ESC, "q", k.ENTER):
                self.overlay = None
            return True
        binding = KEYMAP.find(key)
        return True if binding is None else self.run(binding.action, key)

    def run(self, action: str, key: str) -> bool:
        if action == "quit":
            return False
        if action in _OVERLAYS:
            key = action
        self._actions[action](key)
        return True

    def _play(self, _key: str) -> None:
        if self.time >= self.line.end:
            self.time = 0.0
        self.playing = not self.playing

    def _step(self, key: str) -> None:
        if key == k.RIGHT:
            self._goto(self.line.next_stop(self.time))
        else:
            self._goto(self.line.prev_stop(self.time))

    def _jump(self, key: str) -> None:
        self._goto(0 if key == k.HOME else self.line.end)

    def _burnout(self, _key: str) -> None:
        if self.line.final.burned is not None:
            self._goto(self.line.final.burned.time)
            self.selected = self.line.final.burned.coder

    def _scroll(self, key: str) -> None:
        if self.focused == "log":
            self.log_scroll += 1 if key == k.UP else -1
            return
        step = 1 if key == k.DOWN else -1
        if self.focused == "hub" and self.heaps:
            self.dongle = min(self.line.params.coders - 1,
                              max(0, self.dongle + step))
            return
        self.selected = min(self.line.params.coders,
                            max(1, self.selected + step))

    def _speed(self, key: str) -> None:
        step = 1 if key == "+" else -1
        self.speed = min(len(SPEEDS) - 1, max(0, self.speed + step))

    def _focus(self, _key: str) -> None:
        self.focus = (self.focus + 1) % len(_FOCUS)

    def _toggle_heaps(self, _key: str) -> None:
        self.heaps = not self.heaps

    def _lab_key(self, key: str) -> None:
        lab = self.lab
        if key in (k.ESC, "q", "L"):
            self.overlay = None
        elif key == k.ENTER:
            lab.push()
        elif key == "p":
            lab.pop()
        elif key == "c":
            lab.clear()
        elif key in (k.LEFT, k.RIGHT):
            lab.step(1 if key == k.RIGHT else -1)
        elif key == k.BACKSPACE:
            lab.erase()
        else:
            lab.type(key)

    def _open(self, which: str) -> None:
        self.overlay = which
        self.query, self.pick = "", 0

    def _goto(self, time: float) -> None:
        self.time = float(min(self.line.end, max(0, time)))
        self.playing = False
        self.log_scroll = 0

    def matches(self) -> List[Binding]:
        q = self.query.lower()
        return [b for b in KEYMAP.commands()
                if q in b.help.lower() or q in b.label.lower()]

    def _palette_key(self, key: str) -> bool:
        found = self.matches()
        if key == k.ESC:
            self.overlay = None
        elif key == k.UP:
            self.pick = max(0, self.pick - 1)
        elif key == k.DOWN:
            self.pick = min(max(0, len(found) - 1), self.pick + 1)
        elif key == k.BACKSPACE:
            self.query, self.pick = self.query[:-1], 0
        elif key == k.ENTER:
            self.overlay = None
            if found:
                action = found[self.pick].action
                return self.run(action, _PALETTE_KEYS.get(action, ""))
        elif len(key) == 1 and key.isprintable():
            self.query, self.pick = self.query + key, 0
        return True

    # -------------------------------------------------------------- time
    def tick(self, seconds: float = FRAME_SECONDS) -> bool:
        """Advance playback by ``seconds`` of real time; return True if
        the time moved."""
        if not self.playing:
            return False
        self.time += seconds * 1000 * SPEEDS[self.speed]
        self.log_scroll = 0
        if self.time >= self.line.end:
            self.time = float(self.line.end)
            self.playing = False
        return True

    # -------------------------------------------------------------- draw
    def draw(self, width: int, height: int, now: float) -> Canvas:
        canvas = Canvas(width, height)
        area = Layout.compute(width, height)
        state = self.line.state_at(self.time)
        panels.header(canvas, area.header, self.line, self.time)
        if self.heaps:
            draw_heaps(canvas, area.hub, self.line, state, self.time,
                       self.focused == "hub", self.dongle)
        else:
            draw_hub(canvas, area.hub, self.line, state, self.time,
                     self.focused == "hub", self.selected)
        self.log_scroll = panels.log_panel(
            canvas, area.log, self.line, state, self.log_scroll,
            self.focused == "log")
        spin = theme.SPINNER[int(now / FRAME_SECONDS) % len(theme.SPINNER)]
        panels.progress_panel(canvas, area.progress, self.line, state,
                              self.time, self.playing,
                              f"×{SPEEDS[self.speed]:g}", spin)
        panels.coders_panel(canvas, area.coders, self.line, state,
                            self.time, self.selected,
                            self.focused == "coders")
        molecules.key_hints(canvas, area.hints, KEYMAP.hints())
        screen = Rect(0, 0, width, height)
        if self.overlay == "help":
            overlays.help_overlay(canvas, screen, KEYMAP.commands())
        elif self.overlay == "palette":
            overlays.palette_overlay(canvas, screen, self.query,
                                     self.matches(), self.pick)
        elif self.overlay == "issues":
            overlays.issues_overlay(canvas, screen, self.line.issues)
        elif self.overlay == "lab":
            lab_overlay(canvas, screen, self.lab)
        return canvas


def run_viewer(params: Params, events: List[Event]) -> int:
    """Open the interactive viewer; return the process exit code."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Error: the viewer needs an interactive terminal "
              "(use --check otherwise)", file=sys.stderr)
        return 1
    from term import terminal

    viewer = Viewer(params, events)
    try:
        with terminal() as term:
            shown = None
            dirty = True
            last = clock.monotonic()
            while True:
                size = term.size()
                if dirty or size != shown or viewer.playing:
                    frame = viewer.draw(size[0], size[1], clock.monotonic())
                    term.write(frame.render())
                    shown, dirty = size, False
                keys = term.read_keys(FRAME_SECONDS)
                for key in keys:
                    if not viewer.handle(key):
                        return 0
                now = clock.monotonic()
                # Real elapsed time, so playback speed stays true even
                # when drawing a frame is slow.
                moved = viewer.tick(now - last)
                last = now
                dirty = bool(keys) or moved
    except KeyboardInterrupt:
        return 0
