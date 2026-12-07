# visual: the Codexion viewer

A full-screen terminal viewer that replays a codexion run and checks its
log against the subject's rules. It is built like the FlyIn viewer (same
layers, same look) and uses only the Python standard library (3.7+).

It is a development tool and is not part of the graded program. It lives
in its own repository; Codexion's Makefile clones it into `visual/` the
first time `make visual` runs.

## Usage

From the Codexion project root, after `make` (and once `visual/` is
cloned):

```sh
python3 visual/visualize.py 5 800 200 200 200 5 10 edf          # run + view
python3 visual/visualize.py 5 800 200 200 200 5 10 edf --check  # checks only
./codexion 5 800 200 200 200 5 10 edf > out.txt
python3 visual/visualize.py 5 800 200 200 200 5 10 edf --log out.txt
make visual ARGS="5 800 200 200 200 5 10 edf"
```

- The 8 arguments are codexion's. The viewer needs them to know the
  deadlines, the cooldown and the goal.
- Without `--log` it runs `./codexion` (or `--bin PATH`) and reads its output.
- `--check` prints the result and every broken rule, then exits with 0 if
  the log is clean and 1 otherwise. It works without a terminal, on any OS.
- The interactive viewer works on Linux and macOS (`termios`), in a terminal at
  least 80×24. Truecolor is used when `COLORTERM=truecolor`, otherwise 256 colors.

## The screen

```
◆ Codexion · 5 coders · edf · burnout 800 · ...            t = 500 / 2059 ms
╭ Hub ───────────────────────────────────╮╭ Progress ────────────────╮
│              Coder 1   ×1              ││ Time / Compiles gauges   │
│              ◒ debugging               ││ coders per state         │
│              ██████▌  524              ││ dongles held / cooling   │
│  Coder 5 ×0      ◆0    ◇1   Coder 2 ×1 ││ result, log checks       │
│  ● compiling   500 ms   ◓ refactoring  │╰──────────────────────────╯
│  ...                                   │╭ Coders ──────────────────╮
╰────────────────────────────────────────╯│ one row per coder:       │
╭ Log ───────────────────────────────────╮│ state, compiles, time    │
│ codexion's lines up to now             ││ left before burnout      │
╰────────────────────────────────────────╯╰──────────────────────────╯
 Space Play · ← → Event · Tab Focus · ↑ ↓ Select · - + Speed · h Heaps ...
```

- **Hub**:
  - Up to 16 coders sit around the table as tiles. Each tile shows the name
    and number of compiles, the state, and a gauge of the time left before
    burnout. The gauge turns green → yellow → red as the deadline gets close.
  - Dongle `d` sits between coder `d` and coder `d + 1`: `◆` held,
    `◈` cooling down, `◇` free.
  - With more coders, the hub becomes a grid of one-line cells:
    number, state glyph, urgency level.
- **Progress**: time and compiles gauges, how many coders are in each state,
  dongles held / cooling, the result (burnout and how late it was logged, or
  "everyone compiled N times"), and the log checks.
- **Coders**: one row per coder. ↑ ↓ select (also in the hub).
- **Log**: codexion's output up to the current time. The lines of the latest
  instant are colored by state. ↑ ↓ scroll it when focused.

States: `●` compiling, `◐` holding dongles, `◒` debugging,
`◓` refactoring, `○` waiting, `✗` burned out. No line says when a
refactor ends, so a coder is shown waiting once `time_to_refactor` has passed.

## Keys

| Key | Action |
|---|---|
| Space | play / pause (real time at ×1) |
| ← → | previous / next instant with output |
| Home End | start / end of the run |
| b | jump to the burnout |
| - + | playback speed ×0.1 to ×4 |
| Tab | focus: hub (or heaps) / log / coders |
| ↑ ↓ | select a coder (a dongle in the heaps view), or scroll the log |
| h | switch the hub and the heaps view |
| L | open the Heap Lab |
| i | list of log issues |
| ? | every key |
| Ctrl K | command palette (type to filter, Enter to run) |
| q Esc | close the popup, then quit |

## Heaps view (`h`)

Each dongle has its own waiting queue in codexion, a binary min-heap
(`libs/libresource/pq.c`). The `h` key shows them in place of the hub:

```
dongle  state      heap (deadline·rank)
d0      ◈ →211     [0] C5 800·5
d2      ◇ free     [0] C3 800·3  [1] C2 800·7
───────────────────────────────────────────────
 d3's heap
      C3 800·3       C3 is first in line. res_take_pair needs all of:
                     ✓ first in d2's heap
                     ✓ d2 is free and cooled down
                     ✓ first in d3's heap
                     ✗ d3 cools down until 211 ms
```

- One row per dongle: its state (`◆` holder, `◈ →t` cooling until `t`,
  `◇` free) and its heap array. `[0]` is the root, the coder served first.
- Each item is `coder key·rank`: the key is the deadline (edf) or the time
  the coder became ready (fifo), and the rank breaks ties (odd coders first).
- Under the rows, the selected dongle (↑ ↓) is drawn as a tree, with the
  conditions `res_take_pair` checks for the coder at its root.

The log never shows the queues. The viewer **rebuilds** them with
codexion's rules: a coder joins both its dongles' heaps at the start and
when its refactor ends, and leaves them when it takes its dongles. Requests
made in the same millisecond are pushed in id order. Codexion's threads may
have arrived in another order, so at such instants the real heap can
differ.

## Heap Lab (`L`)

The heaps in codexion hold at most 2 coders: too small to see sift up and
sift down at work. The Lab is a heap of numbers (up to 15, like a `t_pq`
of capacity 15) where every operation is replayed step by step.

- Type a number, then Enter: `pq_push`, add at the end, then sift up.
  Enter alone pushes a random number.
- `p`: `pq_pop`, take the root, move the last item up, then sift down.
- ← →: go through the steps. Each step shows the tree, the array (what
  `pq.c` stores) and a sentence: "0 < its parent 1: swap, 0 goes up to
  index 0". The moving item is lit, and the one it is compared with is in
  yellow.
- `c` clears the heap, and Esc closes the Lab.

`heap.py` is a line-by-line copy of `pq.c` and `pq_utils.c`: same index
formulas, same order (key, then rank). Equal numbers keep their push order,
like FIFO.

## Log checks

While replaying, the viewer checks each line:

- a coder compiles holding fewer than 2 dongles
- a dongle is taken while held by the neighbour (two hands on one dongle)
- a dongle is taken during its cooldown
- the burnout is logged more than 10 ms after the deadline, or before it
- a coder starts compiling more than 10 ms after its deadline, or the log
  ends past someone's deadline, and no burnout was logged
- a line is printed after the burnout, or time goes backwards
- a compile lasts less than `time_to_compile`, or debugging starts without
  a compile
- the run stops before everyone compiled `number_of_compiles_required` times

The log does not say which dongle is taken. The viewer seats coders like
codexion does (coder `k` between dongles `k - 1` and `k % n`) and gives the
first "has taken a dongle" the lower free one.

## Files

```
visualize.py   entry point: arguments, run codexion or read a log, --check
timeline.py    the model: Params, parse_log, Replay (state + checks), Timeline
theme.py       colors and styles (the only file with hex values)
canvas.py      drawing surface: styled cells, one write per frame
term.py        raw terminal: alternate screen, keys (termios)
keymap.py      bindings shared by hints, help and palette
molecules.py   frame, gauge, key hints, rows
hub_view.py    Hub panel: ring of tiles or grid
heap.py        the heap of pq.c, recording each step; the Heap Lab state
queues.py      the dongles' heaps rebuilt from the log, and why a coder waits
heap_view.py   heap drawn as a tree and an array; Heaps view; Heap Lab popup
panels.py      header, Progress, Coders, Log
overlays.py    help, command palette, log issues
page.py        layout, Viewer (keys, playback, drawing), play loop
test_visual.py unittest suite: python3 -m unittest discover -s visual
```

`Viewer` never touches the terminal, so everything except `term.py` is
tested without one.
