"""Codexion viewer: replay a run in the terminal.

Usage::

    python3 visual/visualize.py 5 800 200 200 200 5 10 edf
    python3 visual/visualize.py 5 800 200 200 200 5 10 edf --log out.txt
    python3 visual/visualize.py 5 800 200 200 200 5 10 edf --check

The 8 arguments are the ones given to codexion. Without ``--log`` the
viewer runs ``./codexion`` with them and reads its output; with it, it
reads a saved output instead. ``--check`` prints what the log gets wrong
(or that it follows every checked rule) without opening the viewer.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from timeline import LogError, Params, Timeline, parse_log

ROOT = Path(__file__).resolve().parent.parent


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="visualize.py",
        description="Replay a codexion run in the terminal.")
    parser.add_argument(
        "params", nargs=8, metavar="ARG",
        help="number_of_coders time_to_burnout time_to_compile "
        "time_to_debug time_to_refactor number_of_compiles_required "
        "dongle_cooldown fifo|edf")
    parser.add_argument("--log", metavar="FILE",
                        help="read a saved codexion output instead of "
                        "running codexion")
    parser.add_argument("--bin", default=str(ROOT / "codexion"),
                        help="the codexion binary (default: ./codexion)")
    parser.add_argument("--check", action="store_true",
                        help="print the log checks and exit")
    parser.add_argument("--timeout", type=float, default=120,
                        help="seconds before giving up on codexion")
    return parser.parse_args(argv)


def read_output(args: argparse.Namespace) -> str:
    """codexion's stdout, from a file or from a fresh run."""
    if args.log:
        return Path(args.log).read_text(encoding="utf-8")
    run = subprocess.run([args.bin] + args.params, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True,
                         timeout=args.timeout)
    if run.returncode != 0:
        raise RuntimeError(f"codexion exited with {run.returncode}: "
                           f"{run.stderr.strip()}")
    return run.stdout


def print_checks(params: Params, line: Timeline) -> int:
    """The --check report; exit code 0 if the log has no issue."""
    final = line.final
    if final.burned is not None:
        result = (f"coder {final.burned.coder} burned out at "
                  f"{final.burned.time} ms")
    else:
        result = f"everyone compiled {params.required} times"
    print(f"{len(line.events)} lines · {line.end} ms · {result}")
    for issue in line.issues:
        print(f"! {issue}")
    if not line.issues:
        print("✓ the log follows every checked rule")
    return 1 if line.issues else 0


def main(argv: Optional[List[str]] = None) -> int:
    # ✓ and the box characters even where the default is not UTF-8
    # (a Windows pipe, for instance).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    try:
        params = Params.from_args(args.params)
        events = parse_log(read_output(args), params.coders)
    except (ValueError, LogError, RuntimeError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    except FileNotFoundError as err:
        print(f"Error: {err.filename} not found (run make first?)",
              file=sys.stderr)
        return 1
    except subprocess.TimeoutExpired:
        print("Error: codexion did not finish in time", file=sys.stderr)
        return 1
    if args.check:
        return print_checks(params, Timeline(params, events))
    from page import run_viewer
    return run_viewer(params, events)


if __name__ == "__main__":
    sys.exit(main())
