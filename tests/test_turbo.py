"""Full-goal native search and proof boundaries."""

from contextlib import redirect_stderr
from dataclasses import replace
from io import StringIO
from pathlib import Path
import shutil
import sys
import tempfile
from time import perf_counter
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from pyatnashki.full import _active_corner, _direct_chain, solve_full
from pyatnashki.problem import Puzzle, format_result, parse, replay
from pyatnashki.search import Grid
from pyatnashki.turbo import _accept, _build, _candidate, _exact, accelerate
from test_large_full import local_walk, permuted, snake
from test_full import all_full_costs


class TurboTests(unittest.TestCase):
    def test_chain_matches_known_optimum_with_long_prices(self):
        puzzle, optimum, _ = snake(37, 48, (2**80, 0, 9, 3))
        answer = solve_full(puzzle, seconds=0)
        self.assertEqual(answer.method, "direct-chain")
        self.assertTrue(answer.optimal)
        checked = replay(puzzle, answer.order)
        self.assertEqual((checked.cost, checked.placed), (optimum, 37*48-1))

    def test_chain_does_not_ignore_disconnected_cycle(self):
        puzzle = Puzzle(3, 4, (2, 3, 1, 4, 5, 6, 7, 8, 9, 10, 0, 11))
        self.assertIsNone(_direct_chain(puzzle, Grid(puzzle)))
        self.assertEqual(replay(puzzle, solve_full(puzzle, seconds=0).order).placed, 11)

    def test_default_full_output_has_only_competition_blocks(self):
        puzzle = Puzzle(2, 2, (1, 2, 0, 3))
        data = format_result(puzzle, ((3, 2),), full=True)
        self.assertNotIn("SCORE", data)
        self.assertEqual(parse(data, strict=True).k, 100)
        changed = replace(puzzle, k=0)
        self.assertEqual(parse(format_result(changed, (), full=True)).k, 0)

    def test_missing_compiler_preserves_incumbent(self):
        puzzle = permuted(5, 6, (1, 2, 3, 4), 872)
        best = solve_full(puzzle, seconds=0)
        with patch("pyatnashki.turbo.shutil.which", return_value=None), redirect_stderr(StringIO()):
            found = accelerate(puzzle, best, perf_counter()+2, 1, 0, None)
        self.assertIs(found, best)

    def test_invalid_or_more_expensive_candidate_cannot_replace_route(self):
        puzzle = permuted(5, 6, (1, 2, 3, 4), 872)
        best = solve_full(puzzle, seconds=0)
        with self.assertRaises(ValueError):
            _accept(puzzle, best, (0, 1, b"L"))
        self.assertIs(_accept(puzzle, best, (10**30, 1, b"L")), best)

    def test_checkpoint_error_propagates(self):
        puzzle = permuted(5, 6, (1, 2, 3, 4), 872)
        best = solve_full(puzzle, seconds=0)
        def fail(_):
            raise OSError("checkpoint failed")
        with patch("pyatnashki.turbo._candidates", return_value=(
                result for result in [replace(best, order=tuple(list(best.order)))])):
            with self.assertRaisesRegex(OSError, "checkpoint failed"):
                accelerate(puzzle, best, perf_counter()+1, 1, 0, fail)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("gcc") or shutil.which("clang"),
                         "C compiler unavailable")
    def test_exact_native_bound_against_independent_dijkstra(self):
        with tempfile.TemporaryDirectory() as work:
            exe = _build(work, True, perf_counter()+30)
            for costs in ((1, 1, 1, 1), (2, 7, 5, 1)):
                expected = all_full_costs(2, 3, costs)
                for board in list(expected)[::29]:
                    puzzle = Puzzle(2, 3, board, k=0, costs=costs)
                    best = solve_full(puzzle, seconds=0)
                    answer = _exact(exe, puzzle, best, 2)
                    self.assertTrue(answer.optimal)
                    self.assertEqual(replay(puzzle, answer.order).cost, expected[board])

    @unittest.skipUnless(shutil.which("c++") or shutil.which("g++") or shutil.which("clang++"),
                         "C++17 compiler unavailable")
    def test_native_rectangles_and_cropped_directions(self):
        with tempfile.TemporaryDirectory() as work:
            exe = _build(work, False, perf_counter()+30)
            local = local_walk(44, 58, (4, 0, 6, 2), 1789)
            cropped, _ = _active_corner(local, Grid(local))
            fields = [(local, cropped)]
            for r, c in ((2, 41), (32, 2), (11, 20), (12, 12)):
                puzzle = permuted(r, c, (2**80, 2, 0, 0), 250*r+c)
                fields.append((puzzle, puzzle))
            for puzzle, active in fields:
                candidate = _candidate(exe, active, 0.25, 0)
                self.assertIsNotNone(candidate)
                base = solve_full(puzzle, seconds=0)
                found = _accept(puzzle, replace(base, score=-10**100), candidate)
                result = replay(puzzle, found.order)
                self.assertEqual(result.placed, len(puzzle.board)-1)
                self.assertEqual(result.cost, candidate[0])


if __name__ == "__main__":
    unittest.main()
