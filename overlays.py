"""Popups drawn over the page: key help, command palette and the list
of log issues (adapted from FlyIn)."""

from __future__ import annotations

import molecules
import theme
from canvas import Canvas, Rect
from keymap import Binding


def _popup_rect(screen: Rect, width: int, height: int) -> Rect:
    w, h = min(width, screen.w - 2), min(height, screen.h - 2)
    return Rect(screen.x + (screen.w - w) // 2,
                screen.y + (screen.h - h) // 2, w, h)


def help_overlay(canvas: Canvas, screen: Rect,
                 bindings: list[Binding]) -> None:
    key_w = max(len(b.key_label) for b in bindings) + 2
    width = key_w + max(len(b.help) for b in bindings) + 8
    rect = _popup_rect(screen, width, len(bindings) + 4)
    inner = molecules.frame(canvas, rect, "Keys", True, popup=True)
    for i, b in enumerate(bindings[:inner.h]):
        canvas.put(inner.x, inner.y + i, b.key_label,
                   theme.TAG.on(theme.RAISED))
        canvas.put(inner.x + key_w, inner.y + i, b.help, theme.POPUP,
                   limit=inner.w - key_w)


def palette_overlay(canvas: Canvas, screen: Rect, query: str,
                    matches: list[Binding], selected: int) -> None:
    rect = _popup_rect(screen, 52, min(len(matches), 10) + 6)
    inner = molecules.frame(canvas, rect, "Commands", True, popup=True)
    canvas.put(inner.x, inner.y, "› ", theme.ACCENT.on(theme.RAISED))
    canvas.put(inner.x + 2, inner.y, query + "▏", theme.POPUP,
               limit=inner.w - 2)
    if not matches:
        canvas.put(inner.x, inner.y + 2, "No command matches.",
                   theme.MUTED.on(theme.RAISED))
        return
    for i, b in enumerate(matches[:inner.h - 2]):
        y = inner.y + 2 + i
        if i == selected:
            molecules.list_row(canvas, inner, y, b.help, True, True)
        else:
            canvas.put(inner.x, y, b.help, theme.POPUP, limit=inner.w)
        key = b.key_label
        style = theme.SELECTED_FOCUSED if i == selected \
            else theme.TAG.on(theme.RAISED)
        canvas.put(inner.x + inner.w - len(key), y, key, style)


def issues_overlay(canvas: Canvas, screen: Rect,
                   issues: list[str]) -> None:
    """Every rule the log breaks, or a short all-clear."""
    lines = issues or ["No issue: the log follows every checked rule."]
    width = min(screen.w - 4, max(len(line) for line in lines) + 8)
    rect = _popup_rect(screen, max(40, width), len(lines) + 4)
    inner = molecules.frame(canvas, rect, "Log checks", True, popup=True)
    icon, style = (theme.ICON_WARN, theme.WARN) if issues \
        else (theme.ICON_OK, theme.OK)
    for i, line in enumerate(lines[:inner.h]):
        molecules.status(canvas, inner.x, inner.y + i, icon, line,
                         style.on(theme.RAISED), inner.w)
