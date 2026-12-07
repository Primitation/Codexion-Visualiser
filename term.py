"""Terminal plumbing: alternate screen, key reading, size.

Two keyboard backends, chosen at import: ``termios`` (Linux, macOS, as
in the FlyIn viewer) and ``msvcrt`` (Windows). Drawing is the same on
both: ANSI sequences, which Windows Terminal and Windows 10+ consoles
understand once virtual-terminal processing is on.
"""

from __future__ import annotations

import os
import shutil
import sys
import time
from contextlib import contextmanager
from typing import Iterator

import keymap as k

try:
    import termios
    import tty
    import select
    WINDOWS = False
except ImportError:  # Windows
    import msvcrt
    WINDOWS = True

_SEQUENCES = {
    "\x1b[A": k.UP, "\x1b[B": k.DOWN, "\x1b[C": k.RIGHT, "\x1b[D": k.LEFT,
    "\x1bOA": k.UP, "\x1bOB": k.DOWN, "\x1bOC": k.RIGHT, "\x1bOD": k.LEFT,
    "\x1b[H": k.HOME, "\x1b[1~": k.HOME, "\x1bOH": k.HOME,
    "\x1b[F": k.END, "\x1b[4~": k.END, "\x1bOF": k.END,
}
_SINGLE = {
    "\t": k.TAB, "\r": k.ENTER, "\n": k.ENTER, " ": k.SPACE,
    "\x7f": k.BACKSPACE, "\x08": k.BACKSPACE, "\x0b": k.CTRL_K,
    "\x1b": k.ESC,
}
# Windows: special keys arrive as a prefix ("\xe0" or "\x00") + a code.
_WIN_SPECIAL = {"H": k.UP, "P": k.DOWN, "K": k.LEFT, "M": k.RIGHT,
                "G": k.HOME, "O": k.END}


def parse_keys(data: str) -> list[str]:
    """Split raw terminal input (ANSI sequences) into key names."""
    keys: list[str] = []
    i = 0
    while i < len(data):
        if data[i] == "\x1b":
            for seq, name in _SEQUENCES.items():
                if data.startswith(seq, i):
                    keys.append(name)
                    i += len(seq)
                    break
            else:
                if data.startswith("\x1b[", i):  # unknown sequence: skip it
                    j = i + 2
                    while j < len(data) and not data[j].isalpha() \
                            and data[j] != "~":
                        j += 1
                    i = j + 1
                else:
                    keys.append(k.ESC)
                    i += 1
            continue
        ch = data[i]
        keys.append(_SINGLE.get(ch, ch))
        i += 1
    return keys


def parse_windows_keys(chars: list[str]) -> list[str]:
    """Key names from msvcrt.getwch() characters."""
    keys: list[str] = []
    i = 0
    while i < len(chars):
        if chars[i] in ("\xe0", "\x00") and i + 1 < len(chars):
            name = _WIN_SPECIAL.get(chars[i + 1])
            if name:
                keys.append(name)
            i += 2
            continue
        keys.append(_SINGLE.get(chars[i], chars[i]))
        i += 1
    return keys


class Terminal:
    def __init__(self) -> None:
        self.fd = sys.stdin.fileno()

    def size(self) -> tuple[int, int]:
        size = shutil.get_terminal_size()
        return size.columns, size.lines

    def read_keys(self, timeout: float) -> list[str]:
        """Keys pressed within ``timeout`` seconds (maybe none)."""
        if WINDOWS:
            return self._read_windows(timeout)
        ready, _, _ = select.select([self.fd], [], [], timeout)
        if not ready:
            return []
        data = os.read(self.fd, 64).decode("utf-8", errors="ignore")
        return parse_keys(data)

    @staticmethod
    def _read_windows(timeout: float) -> list[str]:
        end = time.monotonic() + timeout
        while not msvcrt.kbhit():
            if time.monotonic() >= end:
                return []
            time.sleep(0.01)
        chars = []
        while msvcrt.kbhit():
            chars.append(msvcrt.getwch())
        return parse_windows_keys(chars)

    @staticmethod
    def write(text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()


@contextmanager
def terminal() -> Iterator[Terminal]:
    """Raw keys on the alternate screen; always restored on exit."""
    if WINDOWS:
        os.system("")  # turns on ANSI processing in the Windows console
        saved = None
    else:
        saved = termios.tcgetattr(sys.stdin.fileno())
        tty.setcbreak(sys.stdin.fileno())
    try:
        Terminal.write("\x1b[?1049h\x1b[?25l\x1b[2J")
        yield Terminal()
    finally:
        Terminal.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        if saved is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, saved)
