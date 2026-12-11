"""Find a complete route, then search for lower-cost complete routes."""

from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from heapq import heappop, heappush
from itertools import count
import math
from time import perf_counter

from .axis_proof import projection_full_cost_bound
from .bridge import bridge
from .goal_beam import goal_beam
from .ida import ida
from .local_route import shorten_rectangles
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


def _direct_chain(puzzle, grid):
    """Recognize any simple blank path from the goal, in linear time.

    A tile adjacent to its own empty target can be placed in one slide.
    Every accepted slide pays exactly its directed Manhattan contribution.
    A disconnected cycle leaves wrong tiles, so reaching the corner alone
    does not establish a solution.
    """
    hole = puzzle.board.index(0)
    remaining = grid.n - 1 - initial_placed(puzzle.board)
    order = []
    while hole != grid.n - 1:
        for cell, direction in grid.edges[hole]:
            if puzzle.board[cell] == hole + 1:
                order.append((hole + 1, direction))
                hole = cell
                break
        else:
            return None
    return tuple(order) if len(order) == remaining else None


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


def _construct_variant(puzzle, grid, deadline, bound, variant):
    """Vary the fixed border and optionally finish at a different corner first."""
    schedule = (1, 1, 3, 8)
    options = dict(axis=bool(variant & 1), guided=1 + (variant // 2) % 3,
                   vertical_first=not bool(variant & 2), border_run=schedule[(variant // 4) % 4],
                   lookahead=variant % 4 < 2, both_ends=bool(variant & 32), full=True)
    flip = (variant // 8) % 4
    if not flip:
        return construct(puzzle, grid, deadline, upper_bound=bound, **options)

    # Move the goal blank to the chosen corner before reflecting the board.
    # The inverse of this short path restores the true goal after construction.
    target = [*range(1, grid.n), 0]
    return_moves = []
    blank = grid.n - 1
    for axis, stride, count in ((1, grid.cols, grid.rows - 1), (2, 1, grid.cols - 1)):
        if flip & axis:
            for _ in range(count):
                source = blank - stride
                tile = target[source]
                return_moves.append((tile, grid.direction[blank][source] ^ 1))
                target[blank], target[source] = tile, 0
                blank = source

    cells = tuple((grid.rows - 1 - r if flip & 1 else r) * grid.cols
                  + (grid.cols - 1 - c if flip & 2 else c)
                  for r, c in grid.coordinates)
    labels = [target[i] for i in cells]
    local = [0] * grid.n
    for i, tile in enumerate(labels[:-1], 1):
        local[tile] = i
    directions = tuple(d ^ bool(flip & (1 << (d // 2))) for d in range(4))
    costs = tuple(puzzle.costs[d] for d in directions)
    reflected = replace(puzzle, board=tuple(local[puzzle.board[i]] for i in cells),
                        k=0, costs=costs)
    result = construct(reflected, Grid(reflected), deadline, **options)
    if result is None:
        return None
    moves = tuple(tuple((tile, d) for d in directions) for tile in labels)
    order = tuple(moves[t - 1][d] for t, d in result.order) + tuple(reversed(return_moves))
    score = grid.k * (grid.n - 1) + result.score - sum(grid.costs[d] for _, d in return_moves)
    return replace(result, order=order, score=score, upper_bound=bound)


def _active_corner(puzzle, grid):
    """Keep the already solved top and left margins fixed in one candidate."""
    wrong = [cell for cell, tile in enumerate(puzzle.board)
             if tile != (cell + 1) % grid.n]
    if not wrong:
        return None
    top = min(grid.coordinates[cell][0] for cell in wrong)
    left = min(grid.coordinates[cell][1] for cell in wrong)
    rows, cols = grid.rows - top, grid.cols - left
    if rows * cols > 256 or not (top or left):
        return None
    cells = tuple(r * grid.cols + c for r in range(top, grid.rows)
                  for c in range(left, grid.cols))
    labels = tuple(i + 1 for i in cells[:-1])
    index = {tile: i for i, tile in enumerate(labels, 1)}
    index[0] = 0
    cropped = replace(puzzle, rows=rows, cols=cols,
                      board=tuple(index[puzzle.board[i]] for i in cells))
    if not goal_reachable(cropped.board, Grid(cropped)):
        return None
    return cropped, labels


def _crop(puzzle, grid, seconds, width, max_nodes, seed):
    area = _active_corner(puzzle, grid)
    if area is None:
        return None
    cropped, labels = area
    child = solve_full(cropped, seconds=seconds, width=width, max_nodes=max_nodes, seed=seed)
    return tuple((labels[tile - 1], d) for tile, d in child.order)


def _improve(puzzle, best, method, seconds, proof_seconds, width, max_nodes, seed,
             stride=1, on_improvement=None):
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
        if _quality(candidate) > _quality(best):
            best = replace(candidate, upper_bound=bound)
            if on_improvement is not None:
                on_improvement(best)
        else:
            best = replace(best, upper_bound=bound)

    if method == "hybrid" and grid.n > 25 and seconds >= 1:
        cropped = _crop(puzzle, grid, min(seconds * 0.15, 20), width, max_nodes, seed)
        if cropped is not None:
            retain(replace(best, order=cropped, method="crop", expanded=0))
    if seconds and method in ("hybrid", "construct") and grid.n > 9:
        # Try both border orders and vary blank routing and obstacle costs.
        construction_budget = seconds if method == "construct" or grid.n > 256 else seconds * 0.20
        stop = started + construction_budget
        variants = 96 // stride if seconds >= 10 else 4
        for i in range(variants):
            if best.optimal or perf_counter() >= stop:
                break
            variant = seed + i * stride
            if grid.n > 256 or i >= 4:
                retain(_construct_variant(puzzle, grid, stop, best.upper_bound, variant))
            else:
                legacy = seed + i + 1
                retain(construct(puzzle, grid, stop, full=True, upper_bound=best.upper_bound,
                                 axis=bool(legacy & 1), guided=(legacy // 2) % 3,
                                 detours=legacy % 7 != 6, vertical_first=not bool(legacy & 2)))
    if (seconds and method in ("hybrid", "bridge") and not best.optimal and 9 < grid.n <= 64
            and perf_counter() < deadline):
        stop = deadline if method == "bridge" else started + seconds * 0.55
        if perf_counter() < stop:
            retain(bridge(puzzle, grid, stop, width=max(320, width * (5 + seed % 4)),
                          weight=2 + seed % 3, full_incumbent=best))
    if seconds and method == "hybrid" and not best.optimal and 25 < grid.n <= 256:
        stop = started + seconds * 0.75
        rounds = 6 if seconds >= 10 else 1
        for i in range(rounds):
            now = perf_counter()
            if now >= stop or best.optimal:
                break
            stage = now + (stop - now) / (rounds - i)
            prefixes = []
            retain(goal_beam(puzzle, grid, stage, width=max(width, 120) * (1 + i // 2),
                             variant=seed + i,
                             full_incumbent=best, prefixes=prefixes))
            suffix_stop = min(deadline, stage + seconds * 0.10)
            for board, paid, trace in reversed(prefixes[-6:]):
                if perf_counter() >= suffix_stop or best.optimal:
                    break
                tail_puzzle = replace(puzzle, board=tuple(board))
                for axis in (True, False):
                    tail = construct(tail_puzzle, grid, suffix_stop, axis=axis, full=True,
                                     guided=1 + seed % 2, lookahead=seed % 2 == 0)
                    if tail is not None:
                        retain(replace(tail, order=path(trace) + tail.order, score=tail.score - paid,
                                       upper_bound=best.upper_bound, method="beam-construct"))
    if (method == "hybrid" and not best.optimal and grid.n > 9
            and 4 <= len(best.order) <= 2000 and grid.n <= 256 and perf_counter() < deadline):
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
               max_nodes=170_000, workers=1, seed=0, incumbent=(), on_improvement=None,
               turbo=False):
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
        best = _checked(puzzle, order, bound, "line")
    elif grid.n - 1 == initial_placed(puzzle.board):
        best = _checked(puzzle, (), bound, "already solved")
    elif grid.n > 9 and (direct := _direct_chain(puzzle, grid)) is not None:
        best = _checked(puzzle, direct, bound, "direct-chain")
    elif verified is not None and verified.placed == grid.n - 1:
        best = _checked(puzzle, incumbent, bound, "incumbent")
    else:
        first = construct(puzzle, grid, math.inf, full=True, upper_bound=bound,
                          axis=bool(seed % 2))
        if first is None:
            raise RuntimeError("construction failed on a reachable board")
        best = _checked(puzzle, first.order, bound, first.method)
    if on_improvement is not None:
        on_improvement(best)
    if best.optimal or not (seconds or proof_seconds):
        return best
    deadline = perf_counter() + seconds
    native_polish = False
    if turbo and method == "hybrid" and grid.n > 9 and seconds >= 1:
        from .turbo import accelerate
        share = 0.55 if grid.n <= 25 else 0.80
        area = _active_corner(puzzle, grid) if grid.n > 256 else None
        cropped = area[0] if area is not None and min(area[0].rows, area[0].cols) >= 2 else None
        best = accelerate(puzzle, best, deadline - seconds * (1 - share),
                          workers, seed, on_improvement, cropped=cropped)
        if best.optimal:
            return replace(best, reason="minimum full-goal cost proven")
        seconds = max(0, deadline - perf_counter())
        # Avoid serializing millions of moves for a Python variant that
        # cannot finish in the remaining time. Keep extra proof time intact.
        if grid.n > 256 and best.method == "native-layers" and len(best.order) > 10000:
            seconds = 0
            native_polish = True
    polish_large = method == "hybrid" and grid.n > 256 and seconds >= 15
    search_seconds = seconds * 0.75 if polish_large else seconds
    if native_polish and not proof_seconds:
        return _polish_large(puzzle, best, deadline, on_improvement)
    if method != "hybrid" or grid.n <= 9 or not seconds or workers == 1:
        best = _improve(puzzle, best, method, search_seconds, proof_seconds, width, max_nodes,
                        seed, on_improvement=on_improvement)
    else:
        expanded = 0
        with ProcessPoolExecutor(max_workers=workers) as pool:
            jobs = [pool.submit(_improve, puzzle, best, method, search_seconds,
                                proof_seconds if i == 0 else 0, width, max_nodes, seed + i,
                                workers) for i in range(workers)]
            for job in as_completed(jobs):
                candidate = job.result()
                expanded += candidate.expanded
                bound = min(best.upper_bound, candidate.upper_bound)
                improved = _quality(candidate) > _quality(best)
                best = replace(candidate if improved else best, upper_bound=bound)
                if best.score > bound:
                    raise RuntimeError("full-search workers disagree on the cost lower bound")
                if improved and on_improvement is not None:
                    on_improvement(best)
        best = replace(best, expanded=expanded)
    if polish_large or native_polish:
        return _polish_large(puzzle, best, deadline, on_improvement)
    return best


def _polish_large(puzzle, best, deadline, on_improvement):
    if not best.optimal and perf_counter() < deadline:
        order = shorten_rectangles(puzzle, best.order, deadline)
        if order is not best.order:
            candidate = _checked(puzzle, order, best.upper_bound, "rectangle-repair")
            if _quality(candidate) > _quality(best):
                best = replace(candidate, expanded=best.expanded)
                if on_improvement is not None:
                    on_improvement(best)
    return best
