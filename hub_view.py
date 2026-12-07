"""The Hub panel: the coders around the table, the dongles between them.

Up to ``RING_MAX`` coders sit on an ellipse as tiles, with each dongle
drawn between its two coders. With more coders (or a small panel) they
are shown as a compact grid of one-line cells.
"""

from __future__ import annotations

import math
from typing import List, Tuple

import molecules
import theme
import timeline as tl
from canvas import Canvas, Rect
from timeline import State, Timeline

TILE_W = 17
TILE_H = 3
RING_MAX = 16
CELL_W = 8          # grid cell: " 12 ● ▆"
DONGLE_RADIUS = 0.55  # dongles sit on a smaller ellipse than the coders

LEGEND = [
    (theme.STATE_GLYPHS[tl.COMPILING], tl.COMPILING),
    (theme.STATE_GLYPHS[tl.HOLDING], "1 dongle"),
    (theme.STATE_GLYPHS[tl.DEBUGGING], tl.DEBUGGING),
    (theme.STATE_GLYPHS[tl.REFACTORING], tl.REFACTORING),
    (theme.STATE_GLYPHS[tl.WAITING], tl.WAITING),
    (theme.STATE_GLYPHS[tl.BURNED], tl.BURNED),
]


def draw_hub(canvas: Canvas, rect: Rect, line: Timeline, state: State,
             time: float, focused: bool, selected: int) -> None:
    inner = molecules.frame(canvas, rect, "Hub", focused)
    if inner.w < 12 or inner.h < 3:
        return
    legend = inner.h > 8
    area = Rect(inner.x, inner.y, inner.w, inner.h - (2 if legend else 0))
    spots = _ring_spots(area, line.params.coders)
    if spots:
        _center(canvas, area, line, time)
        _dongles(canvas, area, line, state, time)
        for coder, (x, y) in zip(state.coders, spots):
            _tile(canvas, x, y, line, coder, time, coder.id == selected)
    else:
        _grid(canvas, area, line, state, time, selected)
    if legend:
        _legend(canvas, inner.x, inner.y + inner.h - 1, inner.w)


def _angle(index: float, n: int) -> float:
    """Clockwise from the top of the table."""
    return -math.pi / 2 + 2 * math.pi * index / n


def _ellipse(area: Rect, angle: float, scale: float) -> Tuple[float, float]:
    """Point on the ellipse that fits the tiles inside ``area``."""
    rx = max(0.0, (area.w - TILE_W) / 2) * scale
    ry = max(0.0, (area.h - TILE_H) / 2) * scale
    return (area.x + area.w / 2 + rx * math.cos(angle),
            area.y + area.h / 2 + ry * math.sin(angle))


def _ring_spots(area: Rect, n: int) -> List[Tuple[int, int]]:
    """Top-left corner of every tile, or [] if they would overlap."""
    if n > RING_MAX or area.w < TILE_W or area.h < TILE_H:
        return []
    spots = []
    for i in range(n):
        cx, cy = _ellipse(area, _angle(i, n), 1.0)
        spots.append((round(cx - TILE_W / 2), round(cy - TILE_H / 2)))
    for i, (x1, y1) in enumerate(spots):
        for x2, y2 in spots[i + 1:]:
            if abs(x1 - x2) < TILE_W + 1 and abs(y1 - y2) < TILE_H:
                return []
    return spots


def _center(canvas: Canvas, area: Rect, line: Timeline,
            time: float) -> None:
    """Time and settings in the middle of the table."""
    p = line.params
    texts = [(f"{int(time)} ms", theme.APP_TITLE),
             (f"{p.scheduler} {theme.ICON_SEP} cooldown {p.cooldown}",
              theme.MUTED)]
    cy = area.y + area.h // 2 - 1
    for i, (text, style) in enumerate(texts):
        canvas.put(area.x + (area.w - len(text)) // 2, cy + i, text, style)


def _dongles(canvas: Canvas, area: Rect, line: Timeline, state: State,
             time: float) -> None:
    """Dongle d sits between coder d and coder d + 1: ``◆`` held,
    ``◈`` cooling down, ``◇`` free."""
    n = line.params.coders
    for d, dongle in enumerate(state.dongles):
        x, y = _ellipse(area, _angle(d - 0.5, n), DONGLE_RADIUS)
        if dongle.holder is not None:
            text, style = f"◆{d}", theme.DONGLE_HELD
        elif dongle.released_at is not None \
                and time < dongle.released_at + line.params.cooldown:
            text, style = f"◈{d}", theme.DONGLE_COOLING
        else:
            text, style = f"◇{d}", theme.DONGLE_FREE
        canvas.put(round(x - len(text) / 2), round(y), text, style)


def _tile(canvas: Canvas, x: int, y: int, line: Timeline, coder: tl.Coder,
          time: float, selected: bool) -> None:
    """3 lines: name and compiles, state, time left before burnout."""
    state = line.shown_state(coder, time)
    busy = state == tl.COMPILING
    bg = theme.RAISED if busy or selected else theme.SURFACE
    canvas.fill(Rect(x, y, TILE_W, TILE_H), theme.TILE.on(bg))
    name_style = theme.SELECTED_FOCUSED if selected else theme.TILE.on(bg)
    canvas.put(x + 1, y, f"Coder {coder.id}", name_style)
    count = f"×{coder.compiles}"
    canvas.put(x + TILE_W - len(count) - 1, y, count, theme.MUTED.on(bg))
    canvas.put(x + 1, y + 1,
               f"{theme.STATE_GLYPHS[state]} {_label(state, coder)}",
               theme.STATE_STYLES[state].on(bg), limit=TILE_W - 2)
    left = line.time_left(coder, time)
    ratio = left / line.params.burnout if line.params.burnout else 0.0
    if state == tl.BURNED:
        canvas.put(x + 1, y + 2, f"{theme.ICON_ERR} burned out",
                   theme.ERR.on(bg))
        return
    molecules.gauge(canvas, x + 1, y + 2, TILE_W - 7, left,
                    line.params.burnout, theme.urgency(ratio))
    canvas.put(x + TILE_W - 5, y + 2, f"{int(left):>4}", theme.MUTED.on(bg))


def _label(state: str, coder: tl.Coder) -> str:
    if state == tl.HOLDING:
        return f"{coder.held} dongle" + ("s" if coder.held > 1 else "")
    return state


def _grid(canvas: Canvas, area: Rect, line: Timeline, state: State,
          time: float, selected: int) -> None:
    """One cell per coder: number, state glyph, burnout level. The rows
    scroll so the selected coder stays visible."""
    cols = max(1, area.w // CELL_W)
    rows = math.ceil(len(state.coders) / cols)
    first_row = min(max(0, (selected - 1) // cols - area.h // 2),
                    max(0, rows - area.h))
    for coder in state.coders[first_row * cols:]:
        row, col = divmod(coder.id - 1, cols)
        y = area.y + row - first_row
        if y >= area.y + area.h:
            break
        x = area.x + col * CELL_W
        shown = line.shown_state(coder, time)
        left = line.time_left(coder, time)
        ratio = left / line.params.burnout if line.params.burnout else 0.0
        number_style = theme.SELECTED_FOCUSED if coder.id == selected \
            else theme.MUTED
        canvas.put(x, y, f"{coder.id:>4}", number_style)
        canvas.put(x + 5, y, theme.STATE_GLYPHS[shown],
                   theme.STATE_STYLES[shown])
        canvas.put(x + 6, y, molecules.level(ratio),
                   theme.urgency(ratio).on(theme.BG))
    hidden = rows - area.h
    if hidden > 0:
        note = f" {theme.ICON_SEP} {hidden} more rows "
        canvas.put(area.x + area.w - len(note), area.y + area.h, note,
                   theme.FAINT)


def _legend(canvas: Canvas, x: int, y: int, width: int) -> None:
    end = x + width
    for glyph, label in LEGEND:
        state = {"1 dongle": tl.HOLDING}.get(label, label)
        need = len(glyph) + len(label) + 3
        if x + need > end:
            return
        x += canvas.put(x, y, glyph, theme.STATE_STYLES[state])
        x += canvas.put(x, y, f" {label}   ", theme.MUTED)
    for text, style, label in (("◆", theme.DONGLE_HELD, "held"),
                               ("◈", theme.DONGLE_COOLING, "cooling"),
                               ("◇", theme.DONGLE_FREE, "free")):
        if x + len(label) + 4 > end:
            return
        x += canvas.put(x, y, text, style)
        x += canvas.put(x, y, f" {label}   ", theme.MUTED)
