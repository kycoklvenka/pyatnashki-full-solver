"""Find a complete route, then search for lower-cost complete routes."""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from heapq import heappop, heappush
from itertools import count
import math
from time import perf_counter

from .axis_proof import projection_full_cost_bound
from .bridge import bridge
from .goal_beam import goal_beam
from .ida import ida
from .macros import construct
from .problem import PuzzleError, replay
from .repair import repair
from .search import Grid, Solution, goal_reachable, initial_placed, path, swapped


FULL_METHODS = ("hybrid", "construct", "bridge", "astar", "ida")


def require_full(result):
    if result.placed != len(result.board) - 1:
        raise PuzzleError(
            f"ORDER places only {result.placed} of {len(result.board) - 1} tiles",
            "ORDER_INCOMPLETE",
        )
    return result


def _checked(puzzle, order, bound, method):
    # A push immediately followed by its inverse changes neither endpoint.
    reduced = []
    for move in order:
        if reduced and reduced[-1] == (move[0], move[1] ^ 1):
            reduced.pop()
        else:
            reduced.append(move)
    order = tuple(reduced)
    result = require_full(replay(puzzle, order))
    if result.score > bound:
        raise RuntimeError("full route exceeds its computed score bound")
    return Solution(order, result.score, bound, "verified full route", method)


def _astar(puzzle, grid, incumbent, deadline, max_nodes):
    """A* with directed prices and a lower bound for the canonical goal only."""
    root = bytes(puzzle.board) if grid.n <= 256 else puzzle.board
    goal = type(root)((*range(1, grid.n), 0))
    reward = puzzle.k * (grid.n - 1)
    upper = reward - incumbent.score
    serial = count()
    h = grid.full_cost_bound(root)
    queue = [(h, h, next(serial), root, root.index(0), None)]
    best_cost = {root: 0}
    expanded = 0
    while queue:
        lower, h, _, state, blank, trace = queue[0]
        if lower >= upper:
            break
        if perf_counter() >= deadline or len(best_cost) >= max_nodes:
            bound = min(incumbent.upper_bound, reward - lower)
            return replace(incumbent, upper_bound=bound, reason="A* limit", expanded=expanded)
        heappop(queue)
        g = lower - h
        if g != best_cost[state]:
            continue
        if state == goal:
            return Solution(path(trace), reward - g, reward - g,
                            "minimum full-goal cost proven", "astar", expanded)
        expanded += 1
        for source, direction in grid.edges[blank]:
            price = g + grid.costs[direction]
            child = swapped(state, blank, source)
            if price >= best_cost.get(child, upper):
                continue
            remaining = grid.full_cost_bound(child)
            if price + remaining >= upper:
                continue
            best_cost[child] = price
            heappush(queue, (price + remaining, remaining, next(serial), child, source,
                             (trace, (state[source], direction))))
    return replace(incumbent, upper_bound=incumbent.score,
                   reason="minimum full-goal cost proven", expanded=expanded)


def _exact(puzzle, grid, best, deadline, max_nodes, method):
    if (method != "astar" and 9 < grid.n <= 25
            and min(sum(grid.costs[:2]), sum(grid.costs[2:])) > 0):
        return ida(puzzle, grid, deadline, full_incumbent=best, max_states=max_nodes)
    cap = min(max_nodes, max(500, 4_000_000 // grid.n))
    return _astar(puzzle, grid, best, deadline, cap)


def _quality(candidate):
    return candidate.score, -len(candidate.order)


def _improve(puzzle, best, method, seconds, proof_seconds, width, max_nodes, seed):
    started = perf_counter()
    deadline = started + seconds
    grid = Grid(puzzle)
    expanded = 0

    def retain(candidate):
        nonlocal best, expanded
        if candidate is None:
            return
        expanded += candidate.expanded
        bound = min(best.upper_bound, candidate.upper_bound)
        if candidate.order is not best.order:
            candidate = _checked(puzzle, candidate.order, bound, candidate.method)
        best = replace(max((best, candidate), key=_quality), upper_bound=bound)

    if seconds and method in ("hybrid", "construct") and grid.n > 9:
        # Try both border orders and vary blank routing and obstacle costs.
        construction_budget = seconds if method == "construct" or grid.n > 256 else seconds * 0.20
        stop = started + construction_budget
        for i in range(4):
            if best.optimal or perf_counter() >= stop:
                break
            variant = seed + i + 1
            guided = 1 + (variant - 1) % 3 if grid.n > 256 else (variant // 2) % 3
            retain(construct(puzzle, grid, stop, full=True, upper_bound=best.upper_bound,
                             axis=bool(variant & 1), guided=guided,
                             detours=variant % 7 != 6, vertical_first=not bool(variant & 2)))
    if (seconds and method in ("hybrid", "bridge") and not best.optimal and 9 < grid.n <= 64
            and perf_counter() < deadline):
        stop = deadline if method == "bridge" else started + seconds * 0.55
        if perf_counter() < stop:
            retain(bridge(puzzle, grid, stop, width=max(320, width * (5 + seed % 4)),
                          weight=2 + seed % 3, full_incumbent=best))
    if seconds and method == "hybrid" and not best.optimal and 25 < grid.n <= 256:
        stop = started + seconds * 0.75
        if perf_counter() < stop:
            retain(goal_beam(puzzle, grid, stop, width=max(width, 120), variant=seed,
                             full_incumbent=best))
    if (method == "hybrid" and not best.optimal and grid.n > 9
            and 4 <= len(best.order) <= 500 and grid.n <= 256 and perf_counter() < deadline):
        stop = deadline if grid.n > 25 else started + seconds * 0.65
        if perf_counter() < stop:
            order = repair(puzzle, best.order, seconds=stop - perf_counter())
            retain(replace(best, order=order, method="repair", expanded=0))
    if proof_seconds and grid.n > 25 and not best.optimal:
        projection_seconds = proof_seconds * 0.25
        floor = projection_full_cost_bound(puzzle, grid, projection_seconds)
        bound = puzzle.k * (grid.n - 1) - floor
        best = replace(best, upper_bound=min(best.upper_bound, bound))
        proof_seconds -= projection_seconds
    exact_budget = proof_seconds
    if method in ("astar", "ida") or (method == "hybrid" and grid.n <= 25):
        exact_budget += max(0, deadline - perf_counter())
    if exact_budget > 0 and not best.optimal:
        retain(_exact(puzzle, grid, best, perf_counter() + exact_budget, max_nodes, method))
    if best.score > best.upper_bound:
        raise RuntimeError("full route exceeds its computed score bound")
    return replace(best, expanded=expanded,
                   reason="minimum full-goal cost proven" if best.optimal else best.reason)


def solve_full(puzzle, *, method="hybrid", seconds=3.0, proof_seconds=0.0, width=72,
               max_nodes=170_000, workers=1, seed=0, incumbent=()):
    """Require the canonical board and minimize cost within that constraint."""
    if puzzle.order is not None:
        raise ValueError("solve_full requires an absent ORDER; use replay to check submitted moves")
    if method not in FULL_METHODS:
        raise ValueError(f"--full methods: {', '.join(FULL_METHODS)}")
    if not all(math.isfinite(s) and s >= 0 for s in (seconds, proof_seconds)):
        raise ValueError("budgets must be finite and nonnegative")
    if width < 1 or max_nodes < 1 or not 1 <= workers <= 32:
        raise ValueError("width and max_nodes must be positive; workers must be in 1..32")
    grid = Grid(puzzle)
    if not goal_reachable(puzzle.board, grid):
        raise PuzzleError("the canonical goal is unreachable from DATA", "FULL_UNREACHABLE")
    bound = puzzle.k * (grid.n - 1) - grid.full_cost_bound(puzzle.board)
    incumbent = tuple(incumbent)
    verified = replay(puzzle, incumbent) if incumbent else None
    blank = puzzle.board.index(0)
    if min(grid.rows, grid.cols) == 1:
        order = tuple((puzzle.board[i + 1], grid.direction[i][i + 1])
                      for i in range(blank, grid.n - 1))
        return _checked(puzzle, order, bound, "line")
    if grid.n - 1 == initial_placed(puzzle.board):
        return _checked(puzzle, (), bound, "already solved")

    if verified is not None and verified.placed == grid.n - 1:
        best = _checked(puzzle, incumbent, bound, "incumbent")
    else:
        first = construct(puzzle, grid, math.inf, full=True, upper_bound=bound,
                          axis=bool(seed % 2))
        if first is None:
            raise RuntimeError("construction failed on a reachable board")
        best = _checked(puzzle, first.order, bound, first.method)
    if best.optimal or not (seconds or proof_seconds):
        return best
    if method != "hybrid" or grid.n <= 9 or not seconds or workers == 1:
        return _improve(puzzle, best, method, seconds, proof_seconds, width, max_nodes, seed)

    with ProcessPoolExecutor(max_workers=workers - 1) as pool:
        jobs = [pool.submit(_improve, puzzle, best, method, seconds, 0, width, max_nodes, seed + i)
                for i in range(1, workers)]
        candidates = [_improve(puzzle, best, method, seconds, proof_seconds, width, max_nodes, seed),
                      *(job.result() for job in jobs)]
    best = max(candidates, key=_quality)
    bound = min(x.upper_bound for x in candidates)
    if best.score > bound:
        raise RuntimeError("full-search workers disagree on the cost lower bound")
    return replace(best, upper_bound=bound, expanded=sum(x.expanded for x in candidates))
