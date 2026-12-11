"""Optional compiled full-goal search. Python remains the price and route verifier."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter

from .checkpoint import directions_to_order
from .problem import replay
from .search import Solution

SOURCES = Path(__file__).resolve().parents[2] / "scripts" / "native"


def _build(directory, exact, deadline):
    names = ("cc", "gcc", "clang") if exact else ("c++", "g++", "clang++")
    compiler = next((path for name in names if (path := shutil.which(name))), None)
    if compiler is None:
        raise OSError("no C/C++ compiler found")
    source = "threshold.c" if exact else "layers.cpp"
    standard = "-std=c99" if exact else "-std=c++17"
    exe = Path(directory) / ("worker.exe" if os.name == "nt" else "worker")
    subprocess.run([compiler, standard, "-O3", str(SOURCES / source), "-o", str(exe)],
                   check=True, timeout=max(0.01, deadline - perf_counter()))
    return exe


def _exact(exe, puzzle, best, seconds):
    """Use only the bundled positive-price exhaustive search within its limits."""
    n = len(puzzle.board)
    reward = puzzle.k * (n - 1)
    ceiling = min(500, reward - best.score)
    if ceiling <= reward - best.upper_bound:
        return best
    request = (puzzle.rows, puzzle.cols, ceiling, math.ceil(seconds), *puzzle.costs,
               *puzzle.board, *range(1, n), 0)
    output = subprocess.check_output([exe], input=" ".join(map(str, request)),
                                     text=True, timeout=seconds + 0.25)
    floor = reward - best.upper_bound
    order, price = best.order, reward - best.score
    lines = output.splitlines()
    if not lines or lines[-1].split()[0] not in ("nodes", "timeout"):
        raise ValueError("unfinished exact search log")
    floors = [int(line.split()[1]) for line in lines if line.startswith("floor ")]
    if not floors or floors != list(range(floors[0], floors[-1] + 1)):
        raise ValueError("nonconsecutive cost thresholds")
    for line in lines:
        label, number, *tail = line.split()
        if label == "floor":
            floor = max(floor, int(number))
        elif label == "solution":
            order = directions_to_order(puzzle, tail[0])
            result = replay(puzzle, order)
            if result.placed != n - 1 or result.cost != int(number) or result.cost != floors[-1]:
                raise ValueError("inconsistent native exact result")
            price = result.cost
    if floor > min(ceiling, price):
        raise ValueError("exact price contradicts the reported bound")
    if order is best.order:
        return replace(best, upper_bound=reward-floor)
    return Solution(order, reward-price, reward-floor, "verified full route", "native-ida")


def _candidate(exe, puzzle, seconds, seed):
    # For fixed endpoints the difference between up/down counts is fixed,
    # and so is left/right. Normalize the two sums only for heuristic ranking.
    v, h = sum(puzzle.costs[:2]), sum(puzzle.costs[2:])
    scale = max(v, h, 1)
    weights = [max(1, (100*w + scale//2)//scale) for w in (v, h)]
    request = (puzzle.rows, puzzle.cols, *weights, seed % 2**32, seconds, *puzzle.board)
    raw = subprocess.check_output([exe], input=" ".join(map(str, request)).encode(),
                                  timeout=seconds+1).strip()
    if not raw:
        return None
    price = sum(raw.count(code) * w for code, w in zip(b"UDLR", puzzle.costs))
    return price, len(raw), raw


def _accept(puzzle, best, candidate):
    price, length, codes = candidate
    reward = puzzle.k * (len(puzzle.board) - 1)
    if (price, length) >= (reward - best.score, len(best.order)):
        return best
    order = directions_to_order(puzzle, codes.decode("ascii"))
    result = replay(puzzle, order)
    if result.placed != len(puzzle.board)-1 or result.cost != price or result.score > best.upper_bound:
        raise ValueError("inconsistent native route")
    return Solution(order, result.score, best.upper_bound, "verified full route", "native-layers")


def _candidates(puzzle, best, deadline, workers, seed, cropped):
    """Compile and yield candidate solutions without handling checkpoint I/O."""
    exact = (len(puzzle.board) <= 25 and 1 <= min(puzzle.costs)
             and max(puzzle.costs) <= 100 and puzzle.k * (len(puzzle.board) - 1) - best.upper_bound < 500)
    # Directions in a bottom-right subrectangle lift to the full board.
    # Only complete-board bounds and replays contribute to certification.
    target = cropped or puzzle
    with tempfile.TemporaryDirectory(prefix="puzzle-") as directory:
        exe = _build(directory, exact, deadline)
        if exact:
            remaining = deadline - perf_counter()
            if remaining > 0.1:
                yield _exact(exe, puzzle, best, remaining)
            return
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for batch in range(0, 128, workers):
                remaining = deadline - perf_counter()
                if remaining < 0.15 or best.optimal:
                    return
                seconds = min(remaining, 7 if not batch else 30)
                jobs = [pool.submit(_candidate, exe, target, seconds, seed + batch + i)
                        for i in range(workers)]
                candidates = [found for job in jobs if (found := job.result())]
                if not candidates:
                    return
                better = _accept(puzzle, best, min(candidates))
                if better is not best:
                    best = better
                    yield best


def accelerate(puzzle, best, deadline, workers, seed, on_improvement, *, cropped=None):
    """A missing compiler or failed worker must leave a verified answer available."""
    stream = _candidates(puzzle, best, deadline, workers, seed, cropped)
    with closing(stream):
        while True:
            try:
                trial = next(stream, None)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                print(f"WARNING: native search unavailable ({error}), using Python", file=sys.stderr)
                return best
            if trial is None:
                return best
            if trial.order is not best.order and on_improvement:
                on_improvement(trial)
            best = trial
