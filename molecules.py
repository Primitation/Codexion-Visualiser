"""Molecules: small drawn parts made of atoms (adapted from FlyIn)."""

from __future__ import annotations

import theme
from canvas import Canvas, Rect
from theme import Style

ROUNDED = ("╭", "╮", "╰", "╯", "─", "│")
EIGHTHS = "▏▎▍▌▋▊▉"
LEVELS = " ▁▂▃▄▅▆▇█"


def frame(canvas: Canvas, rect: Rect, title: str, focused: bool,
          popup: bool = False) -> Rect:
    """Rounded border with a title; return the padded inner area."""
    if rect.w < 4 or rect.h < 3:
        return Rect(rect.x, rect.y, 0, 0)
    if popup:
        line, title_style, inner = (theme.POPUP_BORDER,
                                    theme.TITLE_FOCUSED.on(theme.RAISED),
                                    theme.POPUP)
    elif focused:
        line, title_style, inner = (theme.BORDER_FOCUSED,
                                    theme.TITLE_FOCUSED, theme.BASE)
    else:
        line, title_style, inner = (theme.BORDER_LINE, theme.TITLE,
                                    theme.BASE)
    canvas.fill(rect, inner)
    tl, tr, bl, br, hz, vt = ROUNDED
    right, bottom = rect.x + rect.w - 1, rect.y + rect.h - 1
    canvas.put(rect.x, rect.y, tl + hz * (rect.w - 2) + tr, line)
    canvas.put(rect.x, bottom, bl + hz * (rect.w - 2) + br, line)
    for y in range(rect.y + 1, bottom):
        canvas.put(rect.x, y, vt, line)
        canvas.put(right, y, vt, line)
    if title:
        canvas.put(rect.x + 2, rect.y, f" {title} ", title_style,
                   limit=rect.w - 4)
    pad_x, pad_y = (3, 2) if popup else (2, 1)
    return Rect(rect.x + pad_x, rect.y + pad_y,
                max(0, rect.w - 2 * pad_x), max(0, rect.h - 2 * pad_y))


def key_hints(canvas: Canvas, rect: Rect,
              hints: list[tuple[str, str]]) -> None:
    """Bottom bar: bold keys, muted labels, faint separators."""
    canvas.fill(rect, theme.BAR)
    x = rect.x + 1
    end = rect.x + rect.w
    for i, (key, label) in enumerate(hints):
        need = len(key) + 1 + len(label) + (3 if i else 0)
        if x + need > end:
            break
        if i:
            x += canvas.put(x, rect.y, f" {theme.ICON_SEP} ", theme.HINT_SEP)
        x += canvas.put(x, rect.y, key, theme.KEY)
        x += canvas.put(x, rect.y, " " + label, theme.HINT)


def gauge(canvas: Canvas, x: int, y: int, width: int, value: float,
          total: float, style: Style = theme.GAUGE_FILL) -> None:
    """A filled bar on a track, in eighths of a cell."""
    if width <= 0:
        return
    ratio = 0.0 if total <= 0 else min(1.0, max(0.0, value / total))
    filled = ratio * width
    full = int(filled)
    part = int((filled - full) * 8)
    bar = "█" * full
    if full < width and part:
        bar += EIGHTHS[part - 1]
    canvas.put(x, y, bar.ljust(width), style)


def level(ratio: float) -> str:
    """One cell showing a ratio as a block height (``▁`` to ``█``)."""
    ratio = min(1.0, max(0.0, ratio))
    return LEVELS[round(ratio * (len(LEVELS) - 1))]


def labeled_value(canvas: Canvas, x: int, y: int, width: int,
                  label: str, value: str, value_style: Style) -> None:
    """``label ........ value`` on one line."""
    canvas.put(x, y, label, theme.MUTED, limit=width)
    canvas.put(x + width - len(value), y, value, value_style)


def list_row(canvas: Canvas, rect: Rect, y: int, text: str,
             selected: bool, focused: bool,
             style: Style = theme.BASE) -> None:
    """A list row; the selected one gets the ``▌`` marker."""
    if selected:
        row_style = theme.SELECTED_FOCUSED if focused else theme.SELECTED
        canvas.put(rect.x - 1, y, " " * (rect.w + 1), row_style)
        canvas.put(rect.x - 1, y, theme.ICON_SELECT, row_style)
        canvas.put(rect.x, y, text, row_style, limit=rect.w)
    else:
        canvas.put(rect.x, y, text, style, limit=rect.w)


def status(canvas: Canvas, x: int, y: int, icon: str, text: str,
           style: Style, limit: int) -> None:
    """Status message: color plus icon plus short text."""
    canvas.put(x, y, f"{icon} {text}", style, limit=limit)
