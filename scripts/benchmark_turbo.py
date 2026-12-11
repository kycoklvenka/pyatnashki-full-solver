"""One CLI run per field. Compare --turbo with a selected solver checkout."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from test_large_full import ROOT, Case, cases, checked_order, format_result, parse, permuted


def fields(public_dir):
    yield from cases()
    for i, (rows, cols, costs) in enumerate((
        (10, 10, (1, 1, 1, 1)), (20, 30, (1, 1, 1, 1)), (30, 20, (1, 8, 2, 2)),
        (47, 47, (7, 2, 1, 0)), (70, 90, (1, 1, 1, 1)), (100, 100, (8, 0, 1, 1)),
        (100, 100, (2, 4, 3, 3)),
    )):
        yield Case(f"new-{rows}x{cols}-{i}", permuted(rows, cols, costs, 851184 + i))
    if public_dir:
        for name in ("task5x4", "task89x98", "task100x100"):
            data = (public_dir / f"{name}.txt").read_bytes()
            yield Case(name, parse(data, strict=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--solver", type=Path, default=ROOT / "solver.py")
    parser.add_argument("--public-dir", type=Path, help="optional tests directory from juzoou/p15")
    parser.add_argument("--jobs", type=int, default=1, help="concurrent boards, one worker per board")
    parser.add_argument("--turbo", action="store_true")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    selected = sorted(fields(args.public_dir), key=lambda x: -len(x.puzzle.board))
    args.out.mkdir(exist_ok=False, parents=True)
    for folder in ("inputs", "orders", "logs"):
        (args.out / folder).mkdir()

    def run(case):
        source = args.out / "inputs" / f"{case.name}.txt"
        if case.name.startswith("task"):
            source.write_bytes((args.public_dir / source.name).read_bytes())
        else:
            source.write_text(format_result(case.puzzle, None), encoding="utf-8")
        dest = args.out / "orders" / source.name
        seconds = 25 if len(case.puzzle.board) >= 5000 else 8
        cmd = [sys.executable, str(args.solver), str(source), "--full", "--seconds",
               str(seconds), "--workers", "1", "-o", str(dest)]
        if args.turbo:
            cmd.append("--turbo")
        started = perf_counter()
        proc = subprocess.run(cmd, capture_output=True, timeout=seconds+100)
        elapsed = round(perf_counter()-started, 3)
        (args.out / "logs" / f"{case.name}.log").write_bytes(proc.stderr)
        if case.unreachable:
            if proc.returncode != 2 or b"FULL_UNREACHABLE" not in proc.stderr or dest.exists():
                raise ValueError(f"{case.name} should be unreachable")
            result = (None, 0, 0, None, False)
            status = "FULL_UNREACHABLE"
        else:
            proc.check_returncode()
            result = checked_order(case, dest)
            status = "VERIFIED"
        print(case.name, status, result[0], elapsed, flush=True)
        return (case.name, status, seconds, elapsed, *result)

    with (args.out / "metrics.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("case", "status", "budget", "wall", "price", "placed", "moves",
                         "bound", "proven"))
        with ThreadPoolExecutor(args.jobs) as pool:
            for row in pool.map(run, selected):
                writer.writerow(row)
                file.flush()


if __name__ == "__main__":
    main()
