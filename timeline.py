"""The run, read from codexion's output.

``Params`` are the 8 arguments, ``Event`` one output line, and
``Timeline`` rebuilds the state of every coder and dongle at any time
by replaying the events. While replaying, it also checks the log
against the subject's rules and collects every broken one as an issue.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from typing import List, Optional

# Coder states.
WAITING = "waiting"          # wants its dongles, holds none
HOLDING = "holding"          # has taken 1 dongle (or 2, not compiling yet)
COMPILING = "compiling"
DEBUGGING = "debugging"
REFACTORING = "refactoring"
BURNED = "burned out"

# Output line text -> state it starts ("take" changes the dongles).
TAKE = "take"
ACTIONS = {
    "has taken a dongle": TAKE,
    "is compiling": COMPILING,
    "is debugging": DEBUGGING,
    "is refactoring": REFACTORING,
    "burned out": BURNED,
}
BURNOUT_SLACK = 10  # ms allowed between a burnout and its log line


class LogError(ValueError):
    """The output is not made of codexion log lines."""


@dataclass(frozen=True)
class Params:
    coders: int
    burnout: int
    compile: int
    debug: int
    refactor: int
    required: int
    cooldown: int
    scheduler: str

    @classmethod
    def from_args(cls, args: List[str]) -> Params:
        """The 8 codexion arguments, checked like codexion does."""
        if len(args) != 8:
            raise ValueError("expected 8 arguments")
        if not all(a.isdigit() for a in args[:7]):
            raise ValueError("the first 7 arguments must be integers >= 0")
        values = [int(a) for a in args[:7]]
        if values[0] < 1:
            raise ValueError("number_of_coders must be at least 1")
        if args[7] not in ("fifo", "edf"):
            raise ValueError("scheduler must be fifo or edf")
        return cls(*values, scheduler=args[7])


@dataclass(frozen=True)
class Event:
    time: int
    coder: int
    action: str  # a value of ACTIONS
    line: str


def parse_log(text: str, coders: int) -> List[Event]:
    """Every output line as an Event; blank lines are skipped."""
    events: List[Event] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split(" ", 2)
        if len(parts) != 3 or not parts[0].isdigit() \
                or not parts[1].isdigit() or parts[2] not in ACTIONS:
            raise LogError(f"line {number}: not a codexion line: {line!r}")
        coder = int(parts[1])
        if not 1 <= coder <= coders:
            raise LogError(f"line {number}: no coder {coder}")
        events.append(Event(int(parts[0]), coder, ACTIONS[parts[2]], line))
    return events


def dongles_of(coder: int, n: int) -> List[int]:
    """Dongle indices of coder ``coder`` (1-based), lower first, seated
    like codexion: coder k sits between dongles k - 1 and k % n."""
    a, b = coder - 1, coder % n
    return [a] if a == b else sorted((a, b))


@dataclass
class Coder:
    id: int
    state: str = WAITING
    held: int = 0
    compiles: int = 0
    last_compile: int = 0   # start of the last compile (burnout clock)
    phase_start: int = 0    # when the current state began


@dataclass
class Dongle:
    holder: Optional[int] = None
    released_at: Optional[int] = None


@dataclass
class State:
    """Everything at one moment, after the first ``count`` events."""

    time: int
    count: int
    coders: List[Coder]
    dongles: List[Dongle]
    burned: Optional[Event] = None
    issues: List[str] = field(default_factory=list)

    @classmethod
    def start(cls, params: Params) -> State:
        return cls(0, 0, [Coder(i + 1) for i in range(params.coders)],
                   [Dongle() for _ in range(params.coders)])


class Replay:
    """Applies events one by one to a State, checking the rules."""

    def __init__(self, params: Params) -> None:
        self.params = params
        self.state = State.start(params)

    def issue(self, event: Event, text: str) -> None:
        self.state.issues.append(f"{event.time} ms: {text}")

    def apply(self, event: Event) -> None:
        s = self.state
        if s.burned is not None:
            self.issue(event, "a line printed after the burnout")
        if event.time < s.time:
            self.issue(event, "time goes backwards")
        s.time = max(s.time, event.time)
        s.count += 1
        coder = s.coders[event.coder - 1]
        if event.action == TAKE:
            self._take(event, coder)
        elif event.action == COMPILING:
            self._compile(event, coder)
        elif event.action == DEBUGGING:
            self._debug(event, coder)
        elif event.action == BURNED:
            self._burn(event, coder)
        else:
            self._enter(event, coder, REFACTORING)

    def _enter(self, event: Event, coder: Coder, state: str) -> None:
        coder.state = state
        coder.phase_start = event.time

    def _take(self, event: Event, coder: Coder) -> None:
        mine = dongles_of(coder.id, self.params.coders)
        free = [d for d in mine if self.state.dongles[d].holder is None]
        if not free:
            self.issue(event, f"coder {coder.id} takes a dongle, but both "
                       "of its dongles are already held")
            return
        dongle = self.state.dongles[free[0]]
        if dongle.released_at is not None \
                and event.time < dongle.released_at + self.params.cooldown:
            self.issue(event, f"dongle {free[0]} taken during its cooldown "
                       f"(released at {dongle.released_at} ms)")
        dongle.holder = coder.id
        coder.held += 1
        self._enter(event, coder, HOLDING)

    def _compile(self, event: Event, coder: Coder) -> None:
        if coder.held < 2:
            self.issue(event, f"coder {coder.id} compiles holding "
                       f"{coder.held} dongle(s)")
        late = event.time - (coder.last_compile + self.params.burnout)
        if late > BURNOUT_SLACK:
            self.issue(event, f"coder {coder.id} compiles {late} ms after "
                       "its burnout deadline, but no burnout was logged")
        coder.last_compile = event.time
        self._enter(event, coder, COMPILING)

    def _debug(self, event: Event, coder: Coder) -> None:
        if coder.state != COMPILING:
            self.issue(event, f"coder {coder.id} debugs without compiling")
        elif event.time - coder.phase_start < self.params.compile - 1:
            self.issue(event, f"coder {coder.id} compiled for only "
                       f"{event.time - coder.phase_start} ms")
        coder.compiles += 1
        for d in dongles_of(coder.id, self.params.coders):
            if self.state.dongles[d].holder == coder.id:
                self.state.dongles[d] = Dongle(None, event.time)
        coder.held = 0
        self._enter(event, coder, DEBUGGING)

    def _burn(self, event: Event, coder: Coder) -> None:
        deadline = coder.last_compile + self.params.burnout
        delay = event.time - deadline
        if delay > BURNOUT_SLACK:
            self.issue(event, f"burnout of coder {coder.id} logged {delay} "
                       f"ms late (limit {BURNOUT_SLACK} ms)")
        elif delay < 0:
            self.issue(event, f"coder {coder.id} burned out {-delay} ms "
                       "before its deadline")
        self.state.burned = event
        self._enter(event, coder, BURNED)

    def finish(self, end: int) -> None:
        """Checks that need the whole log: the stop condition."""
        s, p = self.state, self.params
        if s.burned is not None:
            return
        for coder in s.coders:
            # A compile still running when the log ends counts: the
            # run stops right after it, so "is debugging" is never shown.
            done = coder.compiles + (coder.state == COMPILING)
            if done < p.required:
                s.issues.append(f"end: the run stopped, but coder "
                                f"{coder.id} compiled only {done}"
                                f" of {p.required} times")
                return
            if end - coder.last_compile > p.burnout + BURNOUT_SLACK \
                    and coder.state != COMPILING:
                s.issues.append(f"end: coder {coder.id} passed its deadline "
                                "but no burnout was logged")


class Timeline:
    """The events, the instants to step through, and the state at any
    time (rebuilt by replaying, cached for the last time asked)."""

    def __init__(self, params: Params, events: List[Event]) -> None:
        self.params = params
        self.events = events
        self.times = [e.time for e in events]
        self.end = max(self.times) if events else 0
        self.stops = sorted(set([0] + self.times))
        full = Replay(params)
        for event in events:
            full.apply(event)
        full.finish(self.end)
        self.final = full.state
        self.issues = full.state.issues
        self._replay = Replay(params)

    def state_at(self, time: float) -> State:
        """State after every event at or before ``time`` (do not modify
        it: it is reused while ``time`` moves forward)."""
        count = bisect_right(self.times, time)
        if count < self._replay.state.count:
            self._replay = Replay(self.params)
        while self._replay.state.count < count:
            self._replay.apply(self.events[self._replay.state.count])
        return self._replay.state

    def shown_state(self, coder: Coder, time: float) -> str:
        """The coder's state at ``time``. No line says when a refactor
        ends, so a coder whose refactor is over is waiting again."""
        if coder.state == REFACTORING \
                and time >= coder.phase_start + self.params.refactor:
            return WAITING
        return coder.state

    def deadline(self, coder: Coder) -> int:
        return coder.last_compile + self.params.burnout

    def time_left(self, coder: Coder, time: float) -> float:
        """Ms before this coder burns out (0 once burned out)."""
        if coder.state == BURNED:
            return 0.0
        return max(0.0, self.deadline(coder) - time)

    def next_stop(self, time: float) -> int:
        i = bisect_right(self.stops, time)
        return self.stops[min(i, len(self.stops) - 1)]

    def prev_stop(self, time: float) -> int:
        i = bisect_right(self.stops, time - 1) - 1
        return self.stops[max(i, 0)]
