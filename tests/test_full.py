from dataclasses import replace
from heapq import heappop, heappush
from itertools import permutations
from pathlib import Path
from random import Random
import subprocess
import sys
import tempfile
from time import perf_counter
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pyatnashki.checkpoint import directions_to_order
from pyatnashki.full import _construct_variant, _crop, solve_full
from pyatnashki.local_route import shorten_rectangles
from pyatnashki.problem import Puzzle, PuzzleError, parse, replay
from pyatnashki.search import Grid


def all_full_costs(rows, cols, costs, *, target=None):
    """Reverse Dijkstra with coordinate moves and the canonical goal as source."""
    goal = (*range(1, rows * cols), 0)
    best = {goal: 0}
    frontier = [(0, goal)]
    while frontier:
        paid, board = heappop(frontier)
        if paid != best[board]:
            continue
        if board == target:
            break
        blank = board.index(0)
        r, c = divmod(blank, cols)
        for direction, (rr, cc) in enumerate(((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1))):
            if 0 <= rr < rows and 0 <= cc < cols:
                cell = rr * cols + cc
                previous = list(board)
                previous[blank], previous[cell] = previous[cell], 0
                previous = tuple(previous)
                price = paid + costs[direction]
                if previous not in best or price < best[previous]:
                    best[previous] = price
                    heappush(frontier, (price, previous))
    return best


class FullTests(unittest.TestCase):
    def test_exact_on_all_six_cell_permutations(self):
        for rows, cols in ((2, 3), (3, 2)):
            for costs in ((1, 1, 1, 1), (0, 3, 8, 1), (0, 0, 8, 1), (0, 0, 0, 0)):
                expected = all_full_costs(rows, cols, costs)
                for board in permutations(range(rows * cols)):
                    puzzle = Puzzle(rows, cols, board, k=0, costs=costs)
                    if board not in expected:
                        with self.assertRaises(PuzzleError) as error:
                            solve_full(puzzle, seconds=0)
                        self.assertEqual(error.exception.status, "FULL_UNREACHABLE")
                        continue
                    answer = solve_full(puzzle)
                    result = replay(puzzle, answer.order)
                    self.assertEqual((result.board, result.cost), ((1, 2, 3, 4, 5, 0), expected[board]))
                    self.assertTrue(answer.optimal)

    def test_cost_can_favor_more_moves(self):
        puzzle = Puzzle(3, 3, (1, 8, 2, 0, 6, 3, 4, 7, 5), k=0)
        shortest = solve_full(puzzle)
        puzzle = replace(puzzle, costs=(30, 20, 1, 0))
        cheapest = solve_full(puzzle)
        self.assertEqual(len(shortest.order), 11)
        self.assertEqual(replay(puzzle, cheapest.order).cost, 135)
        self.assertGreater(len(cheapest.order), len(shortest.order))
        self.assertTrue(cheapest.optimal)

    def test_verified_incumbent_and_search_limit(self):
        puzzle = Puzzle(2, 3, (1, 2, 0, 5, 3, 4), k=0, costs=(0, 9, 1, 6))
        expected = all_full_costs(2, 3, puzzle.costs)[puzzle.board]
        initial = solve_full(puzzle, seconds=0)
        limited = solve_full(puzzle, method="astar", max_nodes=1, incumbent=initial.order)
        checked = replay(puzzle, limited.order)
        self.assertEqual(checked.placed, 5)
        self.assertLessEqual(checked.cost, replay(puzzle, initial.order).cost)
        self.assertLessEqual(-limited.upper_bound, expected)
        self.assertLessEqual(expected, checked.cost)
        self.assertFalse(limited.optimal)

    def test_ida_proves_directed_cost(self):
        puzzle = Puzzle(3, 4, (5, 1, 2, 3, 9, 7, 0, 4, 10, 6, 11, 8), k=0,
                        costs=(11, 1, 7, 5))
        expected = all_full_costs(3, 4, puzzle.costs, target=puzzle.board)[puzzle.board]
        found = solve_full(puzzle, method="ida", seconds=3)
        replayed = replay(puzzle, found.order)
        self.assertEqual((replayed.placed, replayed.cost), (11, expected))
        self.assertTrue(found.optimal)

    def test_line_price_and_unreachable_order(self):
        for rows, cols, cost in ((1, 4, 7), (4, 1, 3)):
            puzzle = Puzzle(rows, cols, (1, 0, 2, 3), costs=(3, 10, 7, 100))
            found = solve_full(puzzle, seconds=0)
            self.assertEqual(replay(puzzle, found.order).cost, 2 * cost)
            self.assertTrue(found.optimal)
            with self.assertRaises(PuzzleError):
                solve_full(replace(puzzle, board=(2, 0, 1, 3)))
        self.assertTrue(solve_full(Puzzle(1, 1, (0,))).optimal)

    def test_construction_without_an_optimization_budget(self):
        for rows, cols in ((2, 100), (100, 2), (10, 11)):
            n = rows * cols
            board = list(range(n))
            Random(0).shuffle(board)
            for _ in range(2):
                puzzle = Puzzle(rows, cols, tuple(board), k=0, costs=(0, 3, 5, 1))
                try:
                    answer = solve_full(puzzle, seconds=0)
                except PuzzleError as error:
                    self.assertEqual(error.status, "FULL_UNREACHABLE")
                    i, j = board.index(1), board.index(2)
                    board[i], board[j] = board[j], board[i]
                    continue
                self.assertEqual(replay(puzzle, answer.order).board, (*range(1, n), 0))
                break
            else:
                self.fail("swapping tiles 1 and 2 did not change reachability")

    def test_reflected_candidates_preserve_goal_and_directional_price(self):
        solved = Puzzle(3, 5, (*range(1, 15), 0), k=0, costs=(0, 3, 11, 2))
        order = directions_to_order(solved, "RDRDLUURDLUR")
        puzzle = replace(solved, board=replay(solved, order).board)
        grid = Grid(puzzle)
        bound = -grid.full_cost_bound(puzzle.board)
        for variant in (0, 8, 16, 24, 32, 40, 48, 56):
            candidate = _construct_variant(puzzle, grid, float("inf"), bound, variant)
            checked = replay(puzzle, candidate.order)
            self.assertEqual(checked.board, solved.board)
            self.assertEqual(candidate.score, -checked.cost)

    def test_rectangle_shortening_preserves_the_exact_endpoint(self):
        puzzle = Puzzle(2, 3, (1, 2, 3, 4, 5, 0), k=0, costs=(0, 3, 8, 1))
        order = directions_to_order(puzzle, "DRUL" * 7 + "D")
        earlier = replay(puzzle, order)
        improved = shorten_rectangles(puzzle, order, perf_counter() + 3)
        later = replay(puzzle, improved)
        self.assertEqual(earlier.board, later.board)
        self.assertLess(later.cost, earlier.cost)

    def test_cropped_route_uses_global_tile_labels(self):
        solved = Puzzle(7, 9, (*range(1, 63), 0), k=0, costs=(0, 3, 11, 2))
        shuffled = replay(solved, directions_to_order(solved, "DRDRULDLUR"))
        puzzle = replace(solved, board=shuffled.board)
        order = _crop(puzzle, Grid(puzzle), 0.1, 72, 170_000, 0)
        self.assertEqual(replay(puzzle, order).board, solved.board)

    def test_announced_incumbents_never_increase_in_price(self):
        puzzle = Puzzle(2, 3, (1, 2, 0, 5, 3, 4), k=0, costs=(0, 9, 1, 6))
        checkpoints = []
        result = solve_full(puzzle, on_improvement=checkpoints.append)
        costs = []
        for checkpoint in checkpoints:
            checked = replay(puzzle, checkpoint.order)
            self.assertEqual(checked.placed, 5)
            costs.append(checked.cost)
        self.assertGreater(len(costs), 1)
        self.assertEqual(costs, sorted(costs, reverse=True))
        self.assertEqual(costs[-1], -result.score)

    def test_cli_partial_order_and_full_roundtrip(self):
        raw = "DATA\nSIZE 2 3\n1 2 3\n= 4 5\n/\nSCORE\n0 /\nCOST\n3 1 2 1 /\nORDER\n/\n"
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / "in.txt"
            out = Path(work) / "out.txt"
            checkpoint = Path(work) / "checkpoint.txt"
            src.write_text(raw)
            cli = [sys.executable, str(ROOT / "solver.py")]
            rejected = subprocess.run([*cli, str(src), "--full", "-o", str(out)], capture_output=True)
            self.assertEqual(rejected.returncode, 2)
            self.assertIn(b"ORDER_INCOMPLETE", rejected.stderr)
            self.assertFalse(out.exists())
            solve = subprocess.run([*cli, str(src), "--full", "--improve", "--seconds", "0",
                                    "--checkpoint", str(checkpoint), "-o", str(out)], capture_output=True)
            self.assertEqual(solve.returncode, 0, solve.stderr)
            self.assertIn(b"-- COST_LOWER_BOUND 4", out.read_bytes())
            self.assertEqual(checkpoint.read_bytes(), out.read_bytes())
            puzzle = parse(out.read_bytes())
            self.assertEqual(replay(puzzle, puzzle.order).cost, 4)
            checked = subprocess.run([*cli, str(out), "--full"], capture_output=True)
            self.assertEqual(checked.returncode, 0, checked.stderr)
            self.assertIn(b"-- F = -4, P = 5, cost = 4", checked.stdout)


if __name__ == "__main__":
    unittest.main()
