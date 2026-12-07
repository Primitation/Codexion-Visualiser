"""Heap drawings: a heap as a tree and as an array, the Heaps view
(each dongle's waiting queue, rebuilt from the log) and the Heap Lab
popup (push and pop step by step)."""

from __future__ import annotations

import math
from typing import Callable, List, Sequence, Tuple

import molecules
import queues
import theme
from canvas import Canvas, Rect
from heap import Item, Lab, Step
from timeline import State, Timeline

Label = Callable[[Item], str]
MOVING = theme.Style(theme.QUAG_HI, theme.RAISED, bold=True)
OTHER = theme.Style(theme.WARN_INK, theme.RAISED, bold=True)


def _plain(item: Item) -> str:
    return item.label


def _with_key(item: Item) -> str:
    return f"{item.label} {item.key}·{item.rank}"


def _node_style(i: int, marks: Sequence[int], base: theme.Style
                ) -> theme.Style:
    """The item an operation moves is lit, the one it is compared or
    swapped with is in warning color."""
    if marks and i == marks[0]:
        return MOVING
    if i in marks:
        return OTHER
    return base


def tree_height(count: int) -> int:
    """Rows a tree of ``count`` items needs (node rows + link rows)."""
    levels = math.floor(math.log2(count)) + 1 if count else 0
    return max(0, levels * 2 - 1)


def draw_tree(canvas: Canvas, rect: Rect, items: Sequence[Item],
              marks: Sequence[int] = (), label: Label = _plain,
              base: theme.Style = theme.BASE) -> None:
    """Level by level: item i is at level floor(log2(i + 1)); its
    parent (i - 1) // 2 sits on the level above, with ╱ or ╲ between."""
    centers: List[Tuple[int, int]] = []
    for i, item in enumerate(items):
        level = math.floor(math.log2(i + 1))
        slot = i - (2 ** level - 1)
        cx = rect.x + rect.w * (2 * slot + 1) // (2 ** (level + 1))
        y = rect.y + level * 2
        centers.append((cx, y))
        if y >= rect.y + rect.h:
            continue
        text = f" {label(item)} "
        canvas.put(cx - len(text) // 2, y, text,
                   _node_style(i, marks, base))
        if i:
            px, py = centers[(i - 1) // 2]
            link = "╱" if i % 2 else "╲"
            canvas.put((px + cx) // 2, y - 1, link, theme.FAINT.on(base.bg))


def draw_array(canvas: Canvas, x: int, y: int, width: int,
               items: Sequence[Item], marks: Sequence[int] = (),
               label: Label = _plain, base: theme.Style = theme.BASE
               ) -> None:
    """``index`` row above ``│ a │ b │`` cells: what the C code stores."""
    if not items:
        canvas.put(x, y + 1, "[ ] empty", theme.MUTED.on(base.bg))
        return
    cell = max(len(label(item)) for item in items) + 2
    for i, item in enumerate(items):
        cx = x + i * (cell + 1)
        if cx + cell + 1 > x + width:
            canvas.put(cx, y + 1, "…", theme.MUTED.on(base.bg))
            return
        canvas.put(cx + 1, y, str(i).center(cell), theme.FAINT.on(base.bg))
        canvas.put(cx, y + 1, "│", theme.FAINT.on(base.bg))
        canvas.put(cx + 1, y + 1, label(item).center(cell),
                   _node_style(i, marks, base))
    canvas.put(x + len(items) * (cell + 1), y + 1, "│",
               theme.FAINT.on(base.bg))


# ------------------------------------------------------------ Heaps view
def draw_heaps(canvas: Canvas, rect: Rect, line: Timeline, state: State,
               time: float, focused: bool, selected: int) -> None:
    """One row per dongle (holder, heap array), then the selected
    dongle's heap as a tree and why its first waiter still waits."""
    inner = molecules.frame(canvas, rect, "Heaps", focused)
    if inner.w < 30 or inner.h < 3:
        return
    n = line.params.coders
    key = "deadline" if line.params.scheduler == "edf" else "ready at"
    canvas.put(inner.x, inner.y, f"dongle  state      heap ({key}·rank)",
               theme.HEADING, limit=inner.w)
    detail_h = min(9, inner.h // 2) if inner.h >= 14 else 0
    rows = inner.h - 1 - detail_h
    first = min(max(0, selected - rows // 2), max(0, n - rows))
    for d in range(first, min(n, first + rows)):
        y = inner.y + 1 + d - first
        _dongle_row(canvas, inner, y, line, state, d, time, d == selected,
                    focused)
    if detail_h:
        _detail(canvas, Rect(inner.x, inner.y + inner.h - detail_h,
                             inner.w, detail_h), line, state, selected,
                time)


def _dongle_status(line: Timeline, state: State, d: int,
                   time: float) -> Tuple[str, theme.Style]:
    dongle = state.dongles[d]
    if dongle.holder is not None:
        return f"◆ C{dongle.holder}", theme.DONGLE_HELD
    if dongle.released_at is not None \
            and time < dongle.released_at + line.params.cooldown:
        return f"◈ →{dongle.released_at + line.params.cooldown}", \
            theme.DONGLE_COOLING
    return "◇ free", theme.DONGLE_FREE


def _dongle_row(canvas: Canvas, inner: Rect, y: int, line: Timeline,
                state: State, d: int, time: float, selected: bool,
                focused: bool) -> None:
    if selected:
        molecules.list_row(canvas, inner, y, f"d{d}", True, focused)
    else:
        canvas.put(inner.x, y, f"d{d}", theme.MUTED)
    text, style = _dongle_status(line, state, d, time)
    canvas.put(inner.x + 8, y, text, style)
    heap = queues.dongle_heap(line, state, d, time)
    draw = inner.x + 19
    if not heap.items:
        canvas.put(draw, y, "—", theme.FAINT)
    for i, item in enumerate(heap.items):
        cell = f"[{i}] {_with_key(item)}  "
        if draw + len(cell) > inner.x + inner.w:
            break
        style = theme.ACCENT if i == 0 else theme.MUTED
        draw += canvas.put(draw, y, cell, style)


def _detail(canvas: Canvas, rect: Rect, line: Timeline, state: State,
            d: int, time: float) -> None:
    heap = queues.dongle_heap(line, state, d, time)
    canvas.put(rect.x, rect.y, "─" * rect.w, theme.BORDER_LINE)
    canvas.put(rect.x, rect.y, f" d{d}'s heap ", theme.HEADING)
    note = " rebuilt from the log: same-ms requests are in id order "
    if len(note) + 14 < rect.w:
        canvas.put(rect.x + rect.w - len(note), rect.y, note, theme.FAINT)
    tree_w = min(30, rect.w // 3)
    body = Rect(rect.x, rect.y + 2, tree_w, rect.h - 2)
    if heap.items:
        draw_tree(canvas, body, heap.items, (0,), _with_key)
    else:
        canvas.put(body.x, body.y, "nobody waits", theme.FAINT)
    x = rect.x + tree_w + 2
    width = rect.w - tree_w - 2
    top, checks = queues.why_waiting(line, state, d, time)
    if not top:
        canvas.put(x, body.y, "No request: the coders using this dongle "
                   "hold it or are busy.", theme.MUTED, limit=width)
        return
    canvas.put(x, body.y, f"{top} is first in line. res_take_pair "
               "needs all of:", theme.BASE, limit=width)
    for i, (ok, text) in enumerate(checks[:body.h - 1]):
        icon, style = (theme.ICON_OK, theme.OK) if ok \
            else (theme.ICON_ERR, theme.ERR)
        molecules.status(canvas, x, body.y + 1 + i, icon, text, style,
                         width)


# ------------------------------------------------------------ Heap Lab
def lab_overlay(canvas: Canvas, screen: Rect, lab: Lab) -> None:
    w, h = min(96, screen.w - 2), min(24, screen.h - 2)
    rect = Rect(screen.x + (screen.w - w) // 2,
                screen.y + (screen.h - h) // 2, w, h)
    inner = molecules.frame(canvas, rect, "Heap Lab", True, popup=True)
    if inner.w < 20 or inner.h < 8:
        return
    step: Step = lab.shown
    on = theme.RAISED
    title = lab.op or "min-heap: every parent ≤ its children"
    count = f"step {lab.index + 1}/{len(lab.steps)}"
    canvas.put(inner.x, inner.y, title, theme.HEADING.on(on),
               limit=inner.w - len(count) - 1)
    canvas.put(inner.x + inner.w - len(count), inner.y, count,
               theme.MUTED.on(on))
    canvas.put(inner.x, inner.y + 1, step.text, theme.POPUP,
               limit=inner.w)
    tree = Rect(inner.x, inner.y + 3, inner.w, min(7, inner.h - 9))
    draw_tree(canvas, tree, step.items, step.marks, base=theme.POPUP)
    y = inner.y + 3 + tree.h + 1
    canvas.put(inner.x, y, "array (what pq.c stores)",
               theme.MUTED.on(on))
    draw_array(canvas, inner.x, y + 1, inner.w, step.items, step.marks,
               base=theme.POPUP)
    canvas.put(inner.x, y + 3, "parent(i) = (i - 1) / 2   ·   children "
               "= 2i + 1, 2i + 2", theme.FAINT.on(on), limit=inner.w)
    prompt = f"push › {lab.typed}▏"
    keys = "Enter push · p pop · ← → step · c clear · Esc close"
    bottom = inner.y + inner.h - 1
    canvas.put(inner.x, bottom, prompt, theme.ACCENT.on(on))
    canvas.put(inner.x + inner.w - len(keys), bottom, keys,
               theme.TAG.on(on))
