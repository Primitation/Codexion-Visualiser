"""Tests for the viewer: log reading, rule checks, keys and drawing.

Run from the project root:  python3 -m unittest discover -s visual
No terminal and no codexion binary needed: logs are written by hand.
"""

import unittest

import keymap as k
import queues
from heap import Heap, Item, Lab
from page import KEYMAP, Viewer
from timeline import (COMPILING, DEBUGGING, WAITING, LogError, Params,
                      Timeline, parse_log)

P3 = Params.from_args("3 800 200 100 100 1 10 edf".split())

GOOD = """\
0 1 has taken a dongle
0 1 has taken a dongle
0 1 is compiling
200 1 is debugging
210 2 has taken a dongle
210 2 has taken a dongle
210 2 is compiling
300 1 is refactoring
410 2 is debugging
420 3 has taken a dongle
420 3 has taken a dongle
420 3 is compiling
"""


def checks(text: str, params: Params = P3) -> list:
    return Timeline(params, parse_log(text, params.coders)).issues


class ParseTest(unittest.TestCase):
    def test_params(self) -> None:
        self.assertEqual(P3.coders, 3)
        self.assertEqual(P3.scheduler, "edf")
        for bad in ("3 800 200 100 100 1 10 lifo", "0 1 1 1 1 1 1 edf",
                    "3 -1 200 100 100 1 10 edf", "3 800"):
            with self.assertRaises(ValueError):
                Params.from_args(bad.split())

    def test_bad_lines(self) -> None:
        for bad in ("0 1 is sleeping", "x 1 is compiling",
                    "0 4 is compiling", "0 1"):
            with self.assertRaises(LogError):
                parse_log(bad, 3)


class CheckTest(unittest.TestCase):
    def test_good_log(self) -> None:
        self.assertEqual(checks(GOOD), [])

    def test_compiling_with_one_dongle(self) -> None:
        issues = checks("0 1 has taken a dongle\n0 1 is compiling\n")
        self.assertIn("compiles holding 1 dongle", issues[0])

    def test_dongle_in_two_hands(self) -> None:
        issues = checks("0 1 has taken a dongle\n0 1 has taken a dongle\n"
                        "0 2 has taken a dongle\n0 2 has taken a dongle\n")
        self.assertIn("coder 2 takes a dongle", issues[0])

    def test_cooldown(self) -> None:
        issues = checks(GOOD.replace("210 2", "205 2"))
        self.assertIn("during its cooldown", issues[0])

    def test_late_burnout(self) -> None:
        issues = checks("815 2 burned out\n")
        self.assertIn("15 ms late", issues[0])

    def test_line_after_burnout(self) -> None:
        issues = checks("801 2 burned out\n802 1 is compiling\n")
        self.assertIn("after the burnout", issues[0])

    def test_missed_burnout(self) -> None:
        issues = checks(GOOD + "900 1 has taken a dongle\n"
                        "900 1 has taken a dongle\n900 1 is compiling\n")
        self.assertTrue(any("no burnout was logged" in i for i in issues))

    def test_stopped_too_early(self) -> None:
        issues = checks("0 1 has taken a dongle\n0 1 has taken a dongle\n"
                        "0 1 is compiling\n200 1 is debugging\n")
        self.assertIn("compiled only 0 of 1", issues[0])


class StateTest(unittest.TestCase):
    def test_state_at(self) -> None:
        line = Timeline(P3, parse_log(GOOD, 3))
        state = line.state_at(250)
        self.assertEqual(state.coders[0].state, DEBUGGING)
        self.assertEqual(state.coders[1].state, COMPILING)
        self.assertEqual(state.dongles[1].holder, 2)
        self.assertEqual(state.dongles[0].holder, None)
        # refactor 300 -> 400: waiting again afterwards
        self.assertEqual(line.shown_state(line.state_at(450).coders[0],
                                          450), WAITING)
        # going back in time rebuilds the state
        self.assertEqual(line.state_at(100).coders[1].state, WAITING)


class ViewerTest(unittest.TestCase):
    def viewer(self, args: str = "3 800 200 100 100 1 10 edf",
               text: str = GOOD) -> Viewer:
        params = Params.from_args(args.split())
        return Viewer(params, parse_log(text, params.coders))

    def test_parse_keys(self) -> None:
        from term import parse_keys, parse_windows_keys
        self.assertEqual(parse_keys("\x1b[C\x1b[D \t?\x0b\x1bq\r"),
                         [k.RIGHT, k.LEFT, k.SPACE, k.TAB, "?", k.CTRL_K,
                          k.ESC, "q", k.ENTER])
        self.assertEqual(parse_windows_keys(
            ["\xe0", "M", "\xe0", "K", "\x00", "G", " ", "\x1b", "\x0b"]),
            [k.RIGHT, k.LEFT, k.HOME, k.SPACE, k.ESC, k.CTRL_K])

    def test_every_key_is_in_the_keymap_once(self) -> None:
        keys = [key for b in KEYMAP.bindings for key in b.keys]
        self.assertEqual(len(keys), len(set(keys)))

    def test_stepping(self) -> None:
        v = self.viewer()
        v.handle(k.RIGHT)
        self.assertEqual(v.time, 200)
        v.handle(k.RIGHT)
        self.assertEqual(v.time, 210)
        v.handle(k.LEFT)
        self.assertEqual(v.time, 200)
        v.handle(k.END)
        self.assertEqual(v.time, 420)
        v.handle(k.HOME)
        self.assertEqual(v.time, 0)

    def test_playback_reaches_the_end(self) -> None:
        v = self.viewer()
        v.handle(k.SPACE)
        for _ in range(100):
            v.tick(0.05)
        self.assertEqual(v.time, 420)
        self.assertFalse(v.playing)

    def test_draw_any_size(self) -> None:
        alone = "0 1 has taken a dongle\n801 1 burned out\n"
        for args in ("1 800 200 100 100 1 10 edf",
                     "3 800 200 100 100 1 10 edf",
                     "16 800 200 100 100 1 10 fifo",
                     "200 800 200 100 100 1 10 fifo"):
            v = self.viewer(args, alone if args[0:2] == "1 " else GOOD)
            v.handle(k.RIGHT)
            for heaps, lab in ((False, False), (True, False), (True, True)):
                v.heaps = heaps
                v.overlay = "lab" if lab else None
                for size in ((140, 40), (80, 24), (40, 12), (10, 5)):
                    v.draw(size[0], size[1], 0.0)

    def test_screen_shows_the_run(self) -> None:
        v = self.viewer()
        v.time = 250
        text = v.draw(140, 40, 0.0).text()
        self.assertIn("Coder 2", text)
        self.assertIn("compiling", text)
        self.assertIn("log checks passed", text)

    def test_overlays_open_and_close(self) -> None:
        v = self.viewer()
        for key in ("?", "i", k.CTRL_K):
            v.handle(key)
            self.assertIsNotNone(v.overlay)
            v.draw(120, 40, 0.0)
            v.handle(k.ESC)
            self.assertIsNone(v.overlay)
        self.assertFalse(v.handle("q"))



class HeapTest(unittest.TestCase):
    def test_same_order_as_pq_c(self) -> None:
        """The pops of tests/test_libresource.c, minus the remove."""
        heap = Heap()
        for key, rank in ((5, 0), (1, 1), (1, 3), (2, 4)):
            heap.push(Item(key, rank, str(rank)))
        popped = []
        while heap.items:
            popped.append((heap.items[0].key, heap.items[0].rank))
            heap.pop()
        self.assertEqual(popped, [(1, 1), (1, 3), (2, 4), (5, 0)])

    def test_every_step_keeps_a_valid_heap_at_the_end(self) -> None:
        lab = Lab(seed=4)
        for _ in range(12):
            lab.push()
            items = lab.steps[-1].items
            for i in range(1, len(items)):
                parent = items[(i - 1) // 2]
                self.assertLessEqual((parent.key, parent.rank),
                                     (items[i].key, items[i].rank))

    def test_push_steps(self) -> None:
        lab = Lab()                     # heap 1 3 9 7 5
        lab.type("0")
        lab.push()
        texts = [step.text for step in lab.steps]
        self.assertEqual(len(texts), 4)  # add, swap with 9, with 1, root
        self.assertIn("index 5", texts[0])
        self.assertEqual(lab.steps[-1].items[0].label, "0")

    def test_lab_full_and_empty(self) -> None:
        lab = Lab()
        for _ in range(20):
            lab.push()
        self.assertEqual(len(lab.heap.items), 15)
        self.assertIn("full", lab.shown.text)
        lab.clear()
        lab.pop()
        self.assertIn("empty", lab.shown.text)


class QueuesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.line = Timeline(P3, parse_log(GOOD, 3))

    def heap_at(self, dongle: int, time: float) -> list:
        state = self.line.state_at(time)
        heap = queues.dongle_heap(self.line, state, dongle, time)
        return [(item.label, item.key, item.rank) for item in heap.items]

    def test_rank(self) -> None:
        self.assertEqual([queues.rank_of(c, 5) for c in range(1, 6)],
                         [1, 7, 3, 9, 5])

    def test_start(self) -> None:
        # d2 is shared by coders 2 and 3: equal deadlines, so the odd
        # rank wins: C3 was pushed second and went up to the root
        self.assertEqual(self.heap_at(2, 0), [("C3", 800, 3),
                                               ("C2", 800, 5)])

    def test_after_take(self) -> None:
        # coder 1 holds d0 and d1: only coder 2 still waits on d1
        self.assertEqual(self.heap_at(1, 100), [("C2", 800, 5)])
        top, checks = queues.why_waiting(
            self.line, self.line.state_at(205), 1, 205)
        self.assertEqual(top, "C2")
        self.assertIn((False, "d1 cools down until 210 ms"), checks)

    def test_back_in_line_after_refactor(self) -> None:
        # coder 1 compiled at 0, refactors 300..400: back in line at 400
        # on d0 with its new deadline, 0 + 800 (it compiled at 0)
        self.assertNotIn("C1", [x[0] for x in self.heap_at(0, 350)])
        self.assertIn(("C1", 800, 1), self.heap_at(0, 400))

    def test_viewer_keys(self) -> None:
        v = Viewer(P3, parse_log(GOOD, 3))
        v.handle("h")
        v.handle(k.DOWN)
        self.assertTrue(v.heaps)
        self.assertEqual(v.dongle, 1)
        self.assertIn("d1's heap", v.draw(140, 40, 0.0).text())
        v.handle("L")
        self.assertEqual(v.overlay, "lab")
        for key in ("4", "2", k.ENTER, k.RIGHT, "p", k.ESC):
            v.handle(key)
        self.assertIsNone(v.overlay)
        self.assertIn("pq_pop", v.lab.op)


if __name__ == "__main__":
    unittest.main()
