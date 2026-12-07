"""The dongles' waiting queues, rebuilt from the log.

The log never shows the queues, only takes and releases. They are
rebuilt with codexion's own rules:

- a coder joins the heaps of BOTH its dongles when it is ready to
  compile: at the start, or when its refactor ends;
- its key is its deadline (edf) or the time it became ready (fifo);
- ties are broken by rank: odd coders first (1, 3, 5, ..., then 2, 4).

Requests are pushed in arrival order, so each array is the real heap
layout codexion would have.
"""

from __future__ import annotations

from typing import List, Tuple

import timeline as tl
from heap import Heap, Item
from timeline import Coder, State, Timeline


def rank_of(coder: int, n: int) -> int:
    """codexion's tie-breaker: odd coders before even ones."""
    return coder if coder % 2 else n + coder


def coders_of(dongle: int, n: int) -> List[int]:
    """The two coders sharing a dongle (one if there is one coder)."""
    return sorted({dongle + 1, dongle if dongle else n})


def ready_at(line: Timeline, coder: Coder) -> int:
    """When the coder asked for its dongles."""
    if coder.state == tl.REFACTORING:
        return coder.phase_start + line.params.refactor
    return coder.phase_start  # waiting since the start, or holding


def key_of(line: Timeline, coder: Coder) -> int:
    if line.params.scheduler == "edf":
        return line.deadline(coder)
    return ready_at(line, coder)


def waits_for(line: Timeline, state: State, coder: Coder, dongle: int,
              time: float) -> bool:
    """Is this coder's request in this dongle's heap right now?"""
    shown = line.shown_state(coder, time)
    if shown == tl.WAITING:
        return True
    return shown == tl.HOLDING and state.dongles[dongle].holder != coder.id


def dongle_heap(line: Timeline, state: State, dongle: int,
                time: float) -> Heap:
    """The heap of one dongle, built by pushing in arrival order."""
    n = line.params.coders
    waiting = [state.coders[c - 1] for c in coders_of(dongle, n)
               if waits_for(line, state, state.coders[c - 1], dongle,
                            time)]
    waiting.sort(key=lambda c: (ready_at(line, c), c.id))
    heap = Heap()
    for coder in waiting:
        heap.push(Item(key_of(line, coder), rank_of(coder.id, n),
                       f"C{coder.id}"))
    return heap


def why_waiting(line: Timeline, state: State, dongle: int,
                time: float) -> Tuple[str, List[Tuple[bool, str]]]:
    """For the coder at the top of this dongle's heap: every condition
    res_take_pair needs, each with True if it holds right now."""
    top = dongle_heap(line, state, dongle, time).top()
    if top is None:
        return "", []
    coder = int(top.label[1:])
    checks: List[Tuple[bool, str]] = []
    for d in tl.dongles_of(coder, line.params.coders):
        dongle_now = state.dongles[d]
        if dongle_now.holder == coder:
            checks.append((True, f"already holds d{d}"))
            continue
        first = dongle_heap(line, state, d, time).top()
        if first is not None and first.label == top.label:
            checks.append((True, f"first in d{d}'s heap"))
        elif first is not None:
            checks.append((False, f"not first in d{d}'s heap: {first.label}"
                           f" ({first.key}·{first.rank}) comes before "
                           f"{top.label} ({top.key}·{top.rank})"))
        if dongle_now.holder is not None:
            checks.append((False, f"d{d} is held by C{dongle_now.holder}"))
        elif dongle_now.released_at is not None \
                and time < dongle_now.released_at + line.params.cooldown:
            end = dongle_now.released_at + line.params.cooldown
            checks.append((False, f"d{d} cools down until {end} ms"))
        else:
            checks.append((True, f"d{d} is free and cooled down"))
    return top.label, checks
