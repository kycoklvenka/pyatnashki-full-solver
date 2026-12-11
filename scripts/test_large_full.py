"""Generate and validate reproducible large-board full-solver cases via the CLI."""

import argparse
import csv
from dataclasses import dataclass, replace
from pathlib import Path
from random import Random
import re
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pyatnashki.problem import Move, Puzzle, format_result, parse, replay
from pyatnashki.search import Grid, goal_reachable


@dataclass(frozen=True)
class Case:
    name: str
    puzzle: Puzzle
    known_cost: int | None = None
    oracle_order: tuple[Move, ...] | None = None
    unreachable: bool = False


def permuted(rows, cols, costs, seed, *, blank=None):
    board = list(range(rows * cols))
    Random(seed).shuffle(board)
    if blank is not None:
        old = board.index(0)
        board[old], board[blank] = board[blank], board[old]
    puzzle = Puzzle(rows, cols, tuple(board), k=0, costs=costs)
    if not goal_reachable(puzzle.board, Grid(puzzle)):
        a, b = board.index(1), board.index(2)
        board[a], board[b] = board[b], board[a]
        puzzle = replace(puzzle, board=tuple(board))
    return puzzle


def snake(rows, cols, costs):
    """Each tile is displaced by exactly one cell, giving a known optimum."""
    board = [*range(1, rows * cols), 0]
    blank = len(board) - 1
    price = 0
    inverse = []
    for band, row in enumerate(reversed(range(rows))):
        order = reversed(range(cols)) if band % 2 == 0 else range(cols)
        for col in order:
            cell = row * cols + col
            if cell == blank:
                continue
            dr = row - blank // cols
            dc = col - blank % cols
            direction = ((-1, 0), (1, 0), (0, -1), (0, 1)).index((dr, dc))
            price += costs[direction]
            inverse.append((board[cell], direction))
            board[blank], board[cell] = board[cell], 0
            blank = cell
    return Puzzle(rows, cols, tuple(board), costs=costs), price, tuple(reversed(inverse))


def local_walk(rows, cols, costs, seed, *, size=6, moves=1000):
    rng = Random(seed)
    board = [*range(1, rows * cols), 0]
    blank, previous = len(board) - 1, -1
    for _ in range(moves):
        r, c = divmod(blank, cols)
        choices = [rr * cols + cc for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))
                   if rows - size <= rr < rows and cols - size <= cc < cols
                   and rr * cols + cc != previous]
        source = rng.choice(choices)
        board[blank], board[source] = board[source], 0
        previous, blank = blank, source
    return Puzzle(rows, cols, tuple(board), costs=costs)


def cases():
    yield Case("02x100-asymmetric", permuted(2, 100, (1, 3, 7, 0), 48101))
    yield Case("08x100-free-vertical", permuted(8, 100, (0, 0, 9, 2), 48102))
    yield Case("100x08-free-horizontal", permuted(100, 8, (12, 3, 0, 0), 48103))
    yield Case("35x61-middle-blank", permuted(35, 61, (2, 9, 4, 0), 48104, blank=1071))
    yield Case("64x67-free", permuted(64, 67, (0, 0, 0, 0), 48105), known_cost=0)
    yield Case("73x100-snake", *snake(73, 100, (4, 1, 7, 2)))
    yield Case("100x01-line", *snake(100, 1, (4, 11, 0, 9)))
    yield Case("100x96-local-walk", local_walk(100, 96, (4, 0, 6, 2), 48106))
    yield Case("100x99-wide-integers", permuted(100, 99, (2**63 + 13, 0, 7, 2**61 + 1), 48107))
    yield Case("100x100-unit", permuted(100, 100, (1, 1, 1, 1), 48108, blank=0))
    weighted = permuted(100, 100, (1, 7, 0, 9), 48109, blank=5049)
    yield Case("100x100-asymmetric", weighted)
    bad = tuple(3 - tile if tile in (1, 2) else tile for tile in weighted.board)
    yield Case("100x100-unreachable", replace(weighted, board=bad), unreachable=True)


def checked_order(case, path):
    raw = path.read_bytes()
    puzzle = parse(raw, strict=True)
    if puzzle.order is None or replace(puzzle, order=None) != case.puzzle:
        raise ValueError("solver output does not describe the original input and an ORDER")
    result = replay(puzzle, puzzle.order)
    expected_board = (*range(1, len(puzzle.board)), 0)
    bound = re.search(rb"^-- COST_LOWER_BOUND (\d+)$", raw, re.MULTILINE)
    if result.board != expected_board or bound is None or int(bound[1]) > result.cost:
        raise ValueError("ORDER did not reach the full goal or contradicted its cost bound")
    proven = b"-- OPTIMALITY PROVEN\n" in raw
    floor = int(bound[1])
    if proven != (floor == result.cost):
        raise ValueError("OPTIMALITY disagrees with COST_LOWER_BOUND")
    if case.known_cost is not None and not floor <= case.known_cost <= result.cost:
        raise ValueError(f"known optimum {case.known_cost} falls outside the reported cost interval")
    return result.cost, result.placed, len(puzzle.order), floor, proven


def run_solver(source, dest, log, *, seconds, workers, improve=False):
    command = [sys.executable, str(ROOT / "solver.py"), str(source), "--full",
               "--seconds", str(seconds), "--workers", str(workers), "-o", str(dest)]
    if improve:
        command.extend(("--improve", "--checkpoint", str(dest)))
    start = perf_counter()
    process = subprocess.run(command, capture_output=True, timeout=seconds + 180)
    elapsed = round(perf_counter() - start, 3)
    log.write_bytes(process.stderr)
    return process, elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seconds", type=int, default=6, help="resume budget on smaller fields")
    parser.add_argument("--large-seconds", type=int, default=20, help="resume budget from 8000 cells")
    parser.add_argument("--case", action="append", help="run the named case, repeat as needed")
    args = parser.parse_args()
    selected = [case for case in cases() if not args.case or case.name in args.case]
    if args.case and set(args.case) != {case.name for case in selected}:
        parser.error("unknown --case")
    if min(args.seconds, args.large_seconds) < 0 or not 1 <= args.workers <= 32:
        parser.error("budgets must be nonnegative and workers must be in 1..32")
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "inputs").mkdir()
    (args.out / "orders").mkdir()
    (args.out / "logs").mkdir()
    (args.out / "oracles").mkdir()
    columns = ("case", "rows", "cols", "status", "tiles_placed", "initial_cost", "final_cost",
               "moves", "cost_lower_bound", "known_minimum", "gap_to_known", "optimality",
               "initial_wall_s", "resume_wall_s", "resume_budget_s", "error")
    failures = 0
    with (args.out / "metrics.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        for case in selected:
            source = args.out / "inputs" / f"{case.name}.txt"
            base = args.out / "orders" / f"{case.name}.initial.txt"
            final = args.out / "orders" / f"{case.name}.final.txt"
            log = args.out / "logs" / f"{case.name}.initial.log"
            source.write_text(format_result(case.puzzle, None), encoding="utf-8")
            row = dict(case=case.name, rows=case.puzzle.rows, cols=case.puzzle.cols)
            try:
                if case.oracle_order is not None:
                    oracle = replay(case.puzzle, case.oracle_order)
                    if oracle.placed != len(case.puzzle.board) - 1 or oracle.cost != case.known_cost:
                        raise ValueError("the independently generated optimum witness is invalid")
                    data = format_result(case.puzzle, case.oracle_order, oracle, full=True,
                                         optimal=True, cost_lower_bound=case.known_cost)
                    (args.out / "oracles" / f"{case.name}.txt").write_text(data, encoding="utf-8")
                process, elapsed = run_solver(source, base, log, seconds=0, workers=1)
                row["initial_wall_s"] = elapsed
                if case.unreachable:
                    if process.returncode != 2 or b"FULL_UNREACHABLE" not in process.stderr or base.exists():
                        raise ValueError("unreachable board was not rejected cleanly")
                    row["status"] = "FULL_UNREACHABLE"
                else:
                    process.check_returncode()
                    initial, placed, moves, floor, proven = checked_order(case, base)
                    cost = initial
                    if not proven:
                        budget = args.large_seconds if len(case.puzzle.board) >= 8000 else args.seconds
                        row["resume_budget_s"] = budget
                        if budget:
                            resume_log = args.out / "logs" / f"{case.name}.resume.log"
                            resumed, elapsed = run_solver(base, final, resume_log, seconds=budget,
                                                          workers=args.workers, improve=True)
                            row["resume_wall_s"] = elapsed
                            resumed.check_returncode()
                            cost, placed, moves, floor, proven = checked_order(case, final)
                            if cost > initial:
                                raise ValueError(f"resumed price {cost} exceeds initial price {initial}")
                    row.update(status="VERIFIED", tiles_placed=placed, initial_cost=initial,
                               final_cost=cost, moves=moves, cost_lower_bound=floor,
                               optimality="PROVEN" if proven else "NOT_CLAIMED")
                    if case.known_cost is not None:
                        row.update(known_minimum=case.known_cost, gap_to_known=cost - case.known_cost)
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                failures += 1
                row.update(status="FAILED", error=str(error))
            writer.writerow(row)
            file.flush()
            print(case.name, row["status"], row.get("initial_cost", "-"),
                  "->", row.get("final_cost", "-"), row.get("error", ""), flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
