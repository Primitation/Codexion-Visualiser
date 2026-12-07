"""Header and panels: Progress, Coders and Log."""

from __future__ import annotations

from collections import Counter
from typing import List

import molecules
import theme
import timeline as tl
from canvas import Canvas, Rect
from timeline import Event, State, Timeline


def header(canvas: Canvas, rect: Rect, line: Timeline, time: float) -> None:
    p = line.params
    canvas.fill(rect, theme.BASE)
    x = rect.x + 1
    x += canvas.put(x, rect.y, f"{theme.ICON_APP} Codexion", theme.APP_TITLE)
    sep = f" {theme.ICON_SEP} "
    info = sep.join([f"{p.coders} coders", p.scheduler,
                     f"burnout {p.burnout}", f"compile {p.compile}",
                     f"debug {p.debug}", f"refactor {p.refactor}",
                     f"cooldown {p.cooldown}", f"{p.required} compiles"])
    clock = f"t = {int(time)} / {line.end} ms"
    canvas.put(x, rect.y, sep + info, theme.MUTED,
               limit=rect.w - x - len(clock) - 3)
    canvas.put(rect.x + rect.w - len(clock) - 1, rect.y, clock, theme.BASE)


def progress_panel(canvas: Canvas, rect: Rect, line: Timeline, state: State,
                   time: float, playing: bool, speed: str,
                   spinner: str) -> None:
    inner = molecules.frame(canvas, rect, "Progress", False)
    if inner.h <= 0:
        return
    p = line.params
    x, w, y = inner.x, inner.w, inner.y
    goal = p.coders * p.required
    done = sum(min(c.compiles, p.required) for c in state.coders)
    for label, value, val, tot in (
            ("Time", f"{int(time)} / {line.end} ms", time, line.end),
            ("Compiles", f"{done} / {goal}", done, goal)):
        molecules.labeled_value(canvas, x, y, w, label, value, theme.BASE)
        molecules.gauge(canvas, x, y + 1, w, val, tot)
        y += 3
    counts = Counter(line.shown_state(c, time) for c in state.coders)
    for name in (tl.COMPILING, tl.HOLDING, tl.WAITING, tl.DEBUGGING,
                 tl.REFACTORING):
        label = f"{theme.STATE_GLYPHS[name]} {name}"
        canvas.put(x, y, label[:2], theme.STATE_STYLES[name])
        molecules.labeled_value(canvas, x + 2, y, w - 2, label[2:],
                                str(counts[name]), theme.BASE)
        y += 1
    cooling = sum(1 for d in state.dongles if d.holder is None
                  and d.released_at is not None
                  and time < d.released_at + p.cooldown)
    held = sum(1 for d in state.dongles if d.holder is not None)
    molecules.labeled_value(canvas, x, y, w, "Dongles held / cooling",
                            f"{held} / {cooling}", theme.BASE)
    y += 2
    y = _result(canvas, x, y, w, line, state, time, playing, speed, spinner)
    _checks(canvas, x, y + 1, w, inner.y + inner.h, line.issues)


def _result(canvas: Canvas, x: int, y: int, w: int, line: Timeline,
            state: State, time: float, playing: bool, speed: str,
            spinner: str) -> int:
    """How the run ended (once there), else playing / paused."""
    if state.burned is not None:
        b = state.burned
        late = b.time - line.deadline(state.coders[b.coder - 1])
        molecules.status(canvas, x, y, theme.ICON_ERR,
                         f"coder {b.coder} burned out at {b.time} ms",
                         theme.ERR, w)
        canvas.put(x + 2, y + 1, f"{late:+d} ms after its deadline",
                   theme.MUTED, limit=w - 2)
        return y + 2
    if time >= line.end and line.events:
        molecules.status(canvas, x, y, theme.ICON_OK,
                         f"everyone compiled {line.params.required} times",
                         theme.OK, w)
    elif playing:
        canvas.put(x, y, spinner, theme.ACCENT)
        canvas.put(x + 2, y, f"Playing {theme.ICON_SEP} speed {speed}",
                   theme.MUTED, limit=w - 2)
    else:
        canvas.put(x, y, f"Paused {theme.ICON_SEP} speed {speed}",
                   theme.MUTED, limit=w)
    return y + 1


def _checks(canvas: Canvas, x: int, y: int, w: int, bottom: int,
            issues: List[str]) -> None:
    if not issues:
        molecules.status(canvas, x, y, theme.ICON_OK, "log checks passed",
                         theme.OK, w)
        return
    molecules.status(canvas, x, y, theme.ICON_WARN,
                     f"{len(issues)} log issue(s), i to list", theme.WARN, w)
    for text in issues:
        y += 1
        if y >= bottom:
            break
        canvas.put(x + 2, y, text, theme.MUTED, limit=w - 2)


def coders_panel(canvas: Canvas, rect: Rect, line: Timeline, state: State,
                 time: float, selected: int, focused: bool) -> None:
    """One row per coder; the selected one stays visible."""
    inner = molecules.frame(canvas, rect, "Coders", focused)
    if inner.h <= 0:
        return
    first = min(max(0, selected - 1 - inner.h // 2),
                max(0, len(state.coders) - inner.h))
    for row, coder in enumerate(state.coders[first:first + inner.h]):
        y = inner.y + row
        shown = line.shown_state(coder, time)
        left = line.time_left(coder, time)
        text = f"{coder.id:>3} {theme.STATE_GLYPHS[shown]} {shown:<11}" \
               f" ×{coder.compiles:<3}"
        is_selected = coder.id == selected
        molecules.list_row(canvas, inner, y, text, is_selected, focused,
                           theme.STATE_STYLES[shown])
        bar_x = inner.x + len(text) + 1
        bar_w = inner.x + inner.w - bar_x - 6
        if shown != tl.BURNED and bar_w > 2:
            ratio = left / line.params.burnout if line.params.burnout else 0
            molecules.gauge(canvas, bar_x, y, bar_w, left,
                            line.params.burnout, theme.urgency(ratio))
            canvas.put(inner.x + inner.w - 5, y, f"{int(left):>5}",
                       theme.MUTED)


def log_panel(canvas: Canvas, rect: Rect, line: Timeline, state: State,
              scroll: int, focused: bool) -> int:
    """codexion's lines up to now, newest at the bottom; the lines of
    the latest instant are lit. Return the scroll actually used."""
    inner = molecules.frame(canvas, rect, "Log", focused)
    if inner.h <= 0:
        return 0
    shown = state.count
    scroll = min(max(0, scroll), max(0, shown - inner.h))
    if scroll:
        note = f" {theme.ICON_SEP} {scroll} newer below "
        canvas.put(rect.x + rect.w - len(note) - 2, rect.y + rect.h - 1,
                   note, theme.MUTED)
    end = shown - scroll
    latest = line.events[shown - 1].time if shown else -1
    for row, event in enumerate(line.events[max(0, end - inner.h):end]):
        _log_line(canvas, inner, inner.y + row, event,
                  event.time == latest)
    return scroll


def _log_line(canvas: Canvas, inner: Rect, y: int, event: Event,
              lit: bool) -> None:
    """One output line, its columns aligned; lit = colored by state."""
    stamp, coder, text = event.line.split(" ", 2)
    # Every action is also a state, except "take" (shown as holding).
    state = tl.HOLDING if event.action == tl.TAKE else event.action
    styles = (theme.MUTED, theme.TAG, theme.STATE_STYLES[state]) if lit \
        else (theme.FAINT, theme.FAINT, theme.FAINT)
    x = inner.x
    for part, style in zip((f"{stamp:>6} ", f"{coder:>3} ", text), styles):
        x += canvas.put(x, y, part, style, limit=inner.x + inner.w - x)
