"""A Python copy of libresource's heap (pq.c and pq_utils.c) that
records every step, so the viewer can replay push and pop slowly.

Same layout as the C code: an array where the parent of index i is
(i - 1) // 2 and its children are 2i + 1 and 2i + 2. Same order:
smaller key first, then smaller rank (pq_less).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class Item:
    key: int
    rank: int
    label: str  # how the item is drawn ("C5" or "42")


@dataclass(frozen=True)
class Step:
    """One moment of an operation: what happens, the array at that
    moment, and the indices it is about (drawn highlighted)."""

    text: str
    items: Tuple[Item, ...]
    marks: Tuple[int, ...] = ()


def less(a: Item, b: Item) -> bool:
    """pq_less: smaller key first, then smaller rank."""
    if a.key != b.key:
        return a.key < b.key
    return a.rank < b.rank


class Heap:
    """Binary min-heap; push and pop return the steps they took."""

    def __init__(self) -> None:
        self.items: List[Item] = []

    def top(self) -> Optional[Item]:
        return self.items[0] if self.items else None

    def _snap(self, text: str, *marks: int) -> Step:
        return Step(text, tuple(self.items), marks)

    def _swap(self, i: int, j: int) -> None:
        self.items[i], self.items[j] = self.items[j], self.items[i]

    def push(self, item: Item) -> List[Step]:
        """pq_push: add at the end, then sift up."""
        self.items.append(item)
        i = len(self.items) - 1
        steps = [self._snap(f"push {item.label}: add it at the end "
                            f"(index {i})", i)]
        while i > 0:
            parent = (i - 1) // 2
            me, up = self.items[i], self.items[parent]
            if not less(me, up):
                steps.append(self._snap(
                    f"{me.label} is not smaller than its parent "
                    f"{up.label} (index {parent}): it stays", i, parent))
                return steps
            self._swap(i, parent)
            steps.append(self._snap(
                f"{me.label} < its parent {up.label}: swap, {me.label} "
                f"goes up to index {parent}", parent, i))
            i = parent
        steps.append(self._snap(f"{self.items[0].label} is at the root: "
                                "the smallest of all", 0))
        return steps

    def pop(self) -> List[Step]:
        """pq_pop: take the root, move the last item up, sift down."""
        if not self.items:
            return [self._snap("the heap is empty: nothing to pop")]
        top = self.items[0]
        last = self.items.pop()
        if not self.items:
            return [self._snap(f"pop {top.label}: it was the only item")]
        self.items[0] = last
        steps = [self._snap(f"pop {top.label} (the root). The last item, "
                            f"{last.label}, moves up to the root", 0)]
        i = 0
        while True:
            small = self._smallest(i)
            me = self.items[i]
            if small == i:
                steps.append(self._snap(
                    f"{me.label} has no smaller child: "
                    "it stays", i))
                return steps
            child = self.items[small]
            self._swap(i, small)
            steps.append(self._snap(
                f"{me.label} > its smaller child {child.label}: swap, "
                f"{me.label} goes down to index {small}", i, small))
            i = small

    def _smallest(self, i: int) -> int:
        """Index of the smallest of i and its children (sift down)."""
        small = i
        for child in (2 * i + 1, 2 * i + 2):
            if child < len(self.items) \
                    and less(self.items[child], self.items[small]):
                small = child
        return small


LAB_MAX = 15   # 4 full levels: fits the screen
LAB_START = (7, 3, 9, 1, 5)
LAB_HELP = "Type a number and press Enter to push it (Enter alone: random), p to pop"


class Lab:
    """The Heap Lab: a heap of numbers you push and pop by hand. Each
    operation keeps its steps so they can be replayed one by one."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self.heap = Heap()
        self.random = random.Random(seed)
        self.pushed = 0       # rank of the next item: equal numbers
        self.typed = ""       # keep their arrival order (like FIFO)
        self.op = ""
        for value in LAB_START:
            self._push(value)
        self.steps: List[Step] = [Step(
            f"A heap built from {' '.join(map(str, LAB_START))}. "
            + LAB_HELP, tuple(self.heap.items))]
        self.index = 0

    @property
    def shown(self) -> Step:
        return self.steps[self.index]

    def _push(self, value: int) -> List[Step]:
        self.pushed += 1
        return self.heap.push(Item(value, self.pushed, str(value)))

    def type(self, char: str) -> None:
        if char.isdigit() and len(self.typed) < 3:
            self.typed += char

    def erase(self) -> None:
        self.typed = self.typed[:-1]

    def push(self) -> None:
        if len(self.heap.items) >= LAB_MAX:
            self._show("pq_push", [Step(
                f"The heap is full ({LAB_MAX} items, its capacity): "
                "pq_push returns -1", tuple(self.heap.items))])
            return
        value = int(self.typed) if self.typed else self.random.randint(1, 99)
        self.typed = ""
        self._show("pq_push → pq_sift_up", self._push(value))

    def pop(self) -> None:
        self._show("pq_pop → pq_sift_down", self.heap.pop())

    def clear(self) -> None:
        self.heap = Heap()
        self._show("", [Step("Empty heap. " + LAB_HELP, ())])

    def step(self, delta: int) -> None:
        self.index = min(len(self.steps) - 1, max(0, self.index + delta))

    def _show(self, op: str, steps: List[Step]) -> None:
        self.op, self.steps, self.index = op, steps, 0
