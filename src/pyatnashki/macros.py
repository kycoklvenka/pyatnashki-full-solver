"""Tile-routing heuristics with explicit, replayable moves."""

from heapq import heappop, heappush, nsmallest
from itertools import count
from time import perf_counter

from .search import Solution, initial_placed


class OutOfTime(Exception):
    pass


class Route:
    def __init__(self, puzzle, grid, deadline, *, protect=0, guided=0, detours=True,
                 full=False, vertical_first=True, lookahead=False):
        self.grid = grid
        self.deadline = deadline
        self.protect = protect
        self.guided = guided
        self.detours = detours
        self.full = full
        self.vertical_first = vertical_first
        self.lookahead = lookahead
        self.toward_cost = tuple(price * (1 - guided) for price in grid.costs)
        self.away_cost = tuple(price + guided * grid.costs[d ^ 1]
                               for d, price in enumerate(grid.costs))
        self.move_labels = (tuple(tuple((tile, d) for d in range(4)) for tile in range(grid.n))
                            if full else None)
        self.board = list(puzzle.board)
        self.position = [0] * grid.n
        for cell, tile in enumerate(self.board):
            self.position[tile] = cell
        self.placed = initial_placed(self.board)
        self.cost = 0
        self.moves = []
        self.sources = []
        self.best_score = self.score if not full or self.placed == grid.n - 1 else None
        self.best_length = 0
        self.best_route = ()
        self.operations = 0

    @property
    def score(self):
        return self.grid.k * self.placed - self.cost

    def check(self):
        if perf_counter() >= self.deadline:
            raise OutOfTime

    def step(self, source, *, remember=True):
        blank = self.position[0]
        tile = self.board[source]
        direction = self.grid.direction[blank][source]
        self.placed += (tile == blank + 1) - (tile == source + 1)
        self.cost += self.grid.costs[direction]
        self.board[blank], self.board[source] = tile, 0
        self.position[0], self.position[tile] = source, blank
        move = self.move_labels[tile][direction] if self.full else (tile, direction)
        self.moves.append(move)
        self.sources.append(blank)
        if (remember and (not self.full or self.placed == self.grid.n - 1)
                and (self.best_score is None or self.score > self.best_score)):
            self.best_score = self.score
            self.best_length = len(self.moves)

    def undo(self, checkpoint):
        while len(self.moves) > checkpoint:
            tile, direction = self.moves.pop()
            old_blank = self.sources.pop()
            source = self.position[0]
            self.board[source], self.board[old_blank] = tile, 0
            self.position[0], self.position[tile] = old_blank, source
            self.placed -= (tile == old_blank + 1) - (tile == source + 1)
            self.cost -= self.grid.costs[direction]

    def solution(self, upper_bound, reason, method):
        if self.best_score is None:
            return None
        best = tuple(self.moves[:self.best_length]) if self.best_length else self.best_route
        return Solution(best, self.best_score, upper_bound, reason, method, self.operations)

    def straight(self, start, end, forbidden, vertical_first):
        grid = self.grid
        trail = []
        row, col = grid.coordinates[start]
        r2, c2 = grid.coordinates[end]
        cell = start
        for is_row in (vertical_first, not vertical_first):
            shift = r2 - row if is_row else c2 - col
            stride = grid.cols if is_row else 1
            if shift:
                stride = stride if shift > 0 else -stride
            for _ in range(abs(shift)):
                cell += stride
                if cell in forbidden:
                    return None
                trail.append(cell)
        return trail

    def walk(self, start, end, forbidden, *, blank):
        """Find a path of cells, preferring cheap steps and preserving placements."""
        if start == end:
            return []
        if end in forbidden or start in forbidden:
            return None
        grid = self.grid
        r, c = grid.coordinates[start]
        rr, cc = grid.coordinates[end]
        axes = (self.vertical_first, not self.vertical_first)
        if self.full and (r == rr or c == cc):
            axes = axes[:1]
        direct = [trail for axis in axes
                  if (trail := self.straight(start, end, forbidden, axis)) is not None]
        if self.detours and blank and not direct:
            # Most pushes along a line require walking around the tile.
            # Try both sides before invoking a grid-wide shortest-path search.
            if r == rr or c == cc:
                for side, _ in grid.edges[start]:
                    sr, sc = grid.coordinates[side]
                    if (r == rr) != (sr != r) or side in forbidden:
                        continue
                    end_side = end + side - start
                    middle = self.straight(side, end_side, forbidden, True)
                    if middle is not None:
                        direct.append([side, *middle, end])
        if direct:
            if not blank or not self.protect:
                if (blank and self.lookahead and r != rr and c != cc
                        and abs(r - rr) + abs(c - cc) >= 8):
                    for turn, row_first in ((((r + rr) // 2) * grid.cols + c, True),
                                            (r * grid.cols + (c + cc) // 2, False)):
                        prefix = self.straight(start, turn, forbidden, row_first)
                        suffix = self.straight(turn, end, forbidden, not row_first)
                        if prefix is not None and suffix is not None:
                            direct.append(prefix + suffix)
                if blank and self.full and self.guided and len(direct) > 1:
                    return min(direct, key=lambda trail: self.approach_rank(start, trail))
                return direct[0]
            direct.sort(key=lambda trail: sum(self.board[i] == i + 1 for i in trail))
            if all(self.board[i] != i + 1 for i in direct[0]):
                return direct[0]

        def estimate(cell):
            cost = grid.distance(end, cell) if blank else grid.distance(cell, end)
            return cost + grid.taxicab(cell, end)

        parent = {start: None}
        length = {start: 0}
        queue = [(estimate(start), 0, start)]
        visited = 0
        while queue:
            _, g, cell = heappop(queue)
            if g != length[cell]:
                continue
            if cell == end:
                trail = []
                while cell != start:
                    trail.append(cell)
                    cell = parent[cell]
                return trail[::-1]
            visited += 1
            if visited % 128 == 0:
                self.check()
            for nxt, direction in grid.edges[cell]:
                if nxt in forbidden:
                    continue
                price = grid.costs[direction if blank else direction ^ 1] + 1
                if blank and self.board[nxt] == nxt + 1:
                    price += self.protect
                ng = g + price
                if nxt not in length or ng < length[nxt]:
                    length[nxt], parent[nxt] = ng, cell
                    heappush(queue, (ng + estimate(nxt), ng, nxt))
        return None

    def projected(self, tiles, goals, allowed, *, remember, cap=20_000):
        """Search exactly in the projection onto blank and selected tiles."""
        grid = self.grid
        root = (self.position[0], *(self.position[tile] for tile in tiles))
        if any(cell not in allowed for cell in (*root, *goals)):
            return False
        if root[1:] == goals:
            return True

        def h(state):
            return sum(grid.distance(cell, goal) + grid.taxicab(cell, goal)
                       for cell, goal in zip(state[1:], goals))

        serial = count()
        queue = [(h(root), 0, next(serial), root)]
        best = {root: 0}
        previous = {}
        while queue and len(best) <= cap:
            _, g, _, state = heappop(queue)
            if g != best[state]:
                continue
            if state[1:] == goals:
                path = []
                while state != root:
                    path.append(state[0])
                    state = previous[state]
                for source in reversed(path):
                    self.step(source, remember=remember)
                return True
            if len(best) % 64 < 5:
                self.check()
            blank = state[0]
            for source, direction in grid.edges[blank]:
                if source not in allowed:
                    continue
                child = (source, *(blank if c == source else c for c in state[1:]))
                ng = g + grid.costs[direction] + 1
                if child not in best or ng < best[child]:
                    best[child], previous[child] = ng, state
                    heappush(queue, (ng + h(child), ng, next(serial), child))
        return False

    def put(self, tile, target, locked, *, remember):
        self.check()
        self.operations += 1
        checkpoint = len(self.moves)
        if self.guided:
            self.advance(tile, target, locked, remember)
        tile_path = self.walk(self.position[tile], target, locked, blank=False)
        if tile_path is not None:
            for next_cell in tile_path:
                self.check()
                cell = self.position[tile]
                locked.add(cell)
                try:
                    blank_path = self.walk(self.position[0], next_cell, locked, blank=True)
                finally:
                    locked.remove(cell)
                if blank_path is None:
                    break
                for source in blank_path:
                    self.step(source, remember=remember)
                self.step(cell, remember=remember)
            if self.position[tile] == target:
                return True
        if remember and self.best_length > checkpoint:
            self.best_route = tuple(self.moves[:self.best_length])
            self.best_length = 0
        self.undo(checkpoint)
        grid = self.grid
        if grid.n > 100:
            return False
        return self.projected((tile,), (target,), set(range(grid.n)) - locked,
                              remember=remember)

    def approach_rank(self, hole, trail):
        grid = self.grid
        if self.full:
            rank = len(trail)
            for source in trail:
                direction = grid.direction[hole][source]
                axis = direction // 2
                origin = grid.coordinates[source][axis]
                target = grid.coordinates[self.board[source] - 1][axis]
                toward = target > origin if direction & 1 else target < origin
                rank += self.toward_cost[direction] if toward else self.away_cost[direction]
                hole = source
            return rank
        price = damage = 0
        for source in trail:
            tile = self.board[source]
            price += grid.costs[grid.direction[hole][source]]
            damage += grid.taxicab(hole, tile - 1) - grid.taxicab(source, tile - 1)
            hole = source
        return price + len(trail) + self.guided * damage

    def advance(self, tile, target, locked, remember):
        """Choose the push direction using the actual approach of the blank."""
        grid = self.grid
        goal_r, goal_c = grid.coordinates[target]
        while (cell := self.position[tile]) != target:
            self.check()
            hole = self.position[0]
            remaining = grid.taxicab(cell, target)
            choice = None
            locked.add(cell)
            try:
                for nxt, push in grid.edges[cell]:
                    if nxt in locked or grid.taxicab(nxt, target) >= remaining:
                        continue
                    trail = self.walk(hole, nxt, locked, blank=True)
                    if trail is None:
                        continue
                    estimate = grid.costs[push ^ 1] + self.approach_rank(hole, trail)
                    if self.lookahead:
                        # Consecutive pushes on one axis need a blank detour
                        # on the perpendicular axis. Count unavoidable repeats.
                        r, c = grid.coordinates[nxt]
                        v, h = abs(goal_r - r), abs(goal_c - c)
                        estimate += max(0, v - h - (push >= 2)) * sum(grid.costs[2:])
                        estimate += max(0, h - v - (push < 2)) * sum(grid.costs[:2])
                    rank = (estimate, len(trail), nxt)
                    if choice is None or rank < choice[0]:
                        choice = rank, trail
            finally:
                locked.remove(cell)
            if choice is None:
                return
            for source in choice[1]:
                self.step(source, remember=remember)
            self.step(cell, remember=remember)


def construct(puzzle, grid, deadline, *, axis=False, protect=0, upper_bound=None,
              guided=0, detours=True, full=False, vertical_first=True, border_run=1,
              lookahead=False, both_ends=False):
    """Fix one border at a time and plan the last pair in a 2×3 rectangle."""
    route = Route(puzzle, grid, deadline, protect=protect, guided=guided, detours=detours,
                  full=full, vertical_first=vertical_first, lookahead=lookahead)
    bound = upper_bound
    if bound is None:
        bound = (grid.k * (grid.n - 1) - grid.full_cost_bound(puzzle.board)
                 if full else grid.score_bound(puzzle.board))
    if route.best_score == bound:
        return route.solution(bound, "root bound", "construct")
    locked = set()
    top = left = 0
    rows, cols = grid.rows, grid.cols

    def index(r, c, row_axis):
        return r * cols + c if row_axis else c * cols + r

    def border(row_axis):
        r, c, height, width = (top, left, rows, cols) if row_axis else (left, top, cols, rows)
        lo, hi = c, width - 1
        while hi - lo > 1:
            goal = index(r, lo, row_axis)
            if both_ends:
                other = index(r, hi, row_axis)
                blank = route.position[0]
                a, b = route.position[goal + 1], route.position[other + 1]
                # Leaving two adjacent gaps keeps the remaining board routable.
                rank_a = 3 * grid.distance(a, goal) + grid.distance(a, blank)
                rank_b = 3 * grid.distance(b, other) + grid.distance(b, blank)
                if (b == other, -rank_b) > (a == goal, -rank_a):
                    goal = other
                    hi -= 1
                else:
                    lo += 1
            else:
                lo += 1
            if not route.put(goal + 1, goal, locked, remember=True):
                return False
            locked.add(goal)
        strip = {index(rr, cc, row_axis) for rr in range(r, min(height, r + 3))
                 for cc in (lo, hi)}
        goal1, goal2 = index(r, lo, row_axis), index(r, hi, row_axis)
        tile1, tile2 = goal1 + 1, goal2 + 1
        if route.position[tile1] == goal1 and route.position[tile2] == goal2:
            locked.update((goal1, goal2))
            return True
        if (route.position[0] in strip and route.position[tile1] in strip
                and route.position[tile2] in strip
                and route.projected((tile1, tile2), (goal1, goal2), strip, remember=True)):
            locked.update((goal1, goal2))
            return True
        # Stage the pair in the final column and seal it with two moves.
        checkpoint = len(route.moves)
        below_goal2 = index(r + 1, hi, row_axis)
        if route.put(tile1, goal2, locked, remember=True):
            below_goal1 = index(r + 1, lo, row_axis)
            # With goal2 blocked, goal1 is a leaf. In these two cases
            # moving tile2 must temporarily move tile1 as well.
            if full and (route.position[tile2] == goal1
                         or (route.position[0] == goal1
                             and route.position[tile2] == below_goal1)):
                if route.position[0] not in strip:
                    trail = route.walk(route.position[0], below_goal1, locked | {goal2, goal1},
                                       blank=True)
                    if trail is None:
                        raise RuntimeError("blank cannot enter the free border strip")
                    for source in trail:
                        route.step(source)
                if route.projected((tile1, tile2), (goal1, goal2), strip, remember=True):
                    locked.update((goal1, goal2))
                    return True
            elif route.put(tile2, below_goal2, locked | {goal2}, remember=True):
                approach = route.walk(route.position[0], goal1,
                                      locked | {goal2, below_goal2}, blank=True)
                if approach is not None:
                    for source in approach:
                        route.step(source)
                    route.step(goal2)
                    route.step(below_goal2)
                    locked.update((goal1, goal2))
                    return True
        if route.best_length > checkpoint:
            route.best_route = tuple(route.moves[:route.best_length])
            route.best_length = 0
        route.undo(checkpoint)
        stage1 = index(r + 2, lo, row_axis)
        stage2 = index(r + 2, hi, row_axis)
        staged = (route.put(tile1, stage1, locked, remember=True)
                  and route.put(tile2, stage2, locked | {stage1}, remember=True))
        if staged and route.position[0] not in strip:
            blank = route.position[0]
            entries = sorted(strip - {stage1, stage2}, key=lambda c: grid.taxicab(blank, c))
            for entry in entries:
                trail = route.walk(blank, entry, locked | {stage1, stage2}, blank=True)
                if trail is not None:
                    for source in trail:
                        route.step(source)
                    break
        if not (staged and route.projected((tile1, tile2), (goal1, goal2), strip, remember=True)):
            # Either staging order can trap the blank in a dead end. With at most
            # 28 free cells the entire (blank, tile1, tile2) space fits the cap.
            if grid.n - len(locked) > 28:
                return False
            remaining = set(range(grid.n)) - locked
            if not route.projected((tile1, tile2), (goal1, goal2), remaining, remember=True):
                return False
        locked.update((goal1, goal2))
        return True

    try:
        while route.best_score != bound and (rows - top > 2 or cols - left > 2):
            route.check()
            more_rows, more_cols = rows - top > 2, cols - left > 2
            row_axis = more_rows and (not more_cols or axis)
            if not border(row_axis):
                return route.solution(bound, "blocked border", "construct")
            if row_axis:
                top += 1
            else:
                left += 1
            if (top + left) % border_run == 0:
                axis = not axis
        if route.best_score != bound:
            tail = {r * cols + c for r in range(top, rows) for c in range(left, cols)}
            # Exactly one legal cycle in the residual 2×2. Evaluate both paths
            # since the move costs in opposite directions can differ.
            checkpoint = len(route.moves)
            first = [c for c, _ in grid.edges[route.position[0]] if c in tail]
            for source in first:
                previous = route.position[0]
                for _ in range(11):
                    route.step(source)
                    nxt, = (c for c, _ in grid.edges[route.position[0]]
                            if c != previous and c in tail)
                    previous, source = route.position[0], nxt
                if route.best_length > checkpoint:
                    route.best_route = tuple(route.moves[:route.best_length])
                    route.best_length = 0
                route.undo(checkpoint)
        return route.solution(bound, "construction finished", "construct")
    except OutOfTime:
        return route.solution(bound, "time limit", "construct")


def macro(puzzle, grid, deadline, *, upper_bound=None, breadth=9, protect=None,
          guided=0, detours=True):
    """Pick profitable tile placements, allowing temporary losses inside macros."""
    if protect is None:
        protect = min(grid.k // 6, max(grid.costs) * 8 + 3)
    route = Route(puzzle, grid, deadline, protect=protect, guided=guided, detours=detours)
    bound = grid.score_bound(puzzle.board) if upper_bound is None else upper_bound
    visited = set()
    stagnant = 0
    reason = "no useful macro"
    locked = set()
    excluded = set()
    try:
        while route.best_score < bound:
            route.check()
            blank = route.position[0]
            candidates = []

            def priority(tile):
                src, dst = route.position[tile], tile - 1
                distance = grid.taxicab(src, dst)
                access = grid.taxicab(src, blank)
                # Penalize moving far from the current area and targeting a
                # distant tile. Cost is ranked before distances on expensive boards.
                lower = grid.tile_distance(tile, src)
                return (3 * distance + access, lower, distance, tile)

            def consider(tile):
                if tile not in excluded and route.position[tile] != tile - 1:
                    if grid.tile_distance(tile, route.position[tile]) <= grid.k:
                        candidates.append(tile)

            if grid.n <= 400 or guided:
                for tile in range(1, grid.n):
                    consider(tile)
            else:
                # For a goal at Manhattan radius R from the blank, the
                # primary key is at least R, by the triangle inequality.
                row, col = grid.coordinates[blank]
                max_radius = min(36, grid.rows + grid.cols - 2)
                for radius in range(max_radius + 1):
                    for dr in range(-radius, radius + 1):
                        rr = row + dr
                        if not 0 <= rr < grid.rows:
                            continue
                        dc = radius - abs(dr)
                        for cc in ((col - dc, col + dc) if dc else (col,)):
                            tile = rr * grid.cols + cc + 1
                            if 0 <= cc < grid.cols and tile < grid.n:
                                consider(tile)
                    if len(candidates) >= breadth * 3:
                        break
                if not candidates:
                    for tile in range(1, grid.n):
                        consider(tile)
            if not candidates:
                break
            checkpoint = len(route.moves)
            best = None
            current = route.score
            for tile in nsmallest(breadth, candidates, key=priority):
                route.check()
                success = route.put(tile, tile - 1, locked, remember=False)
                if success:
                    key = (route.position[0], tile, route.position[tile])
                    rank = (route.score, -len(route.moves))
                    if key not in visited and (best is None or rank > best[0]):
                        best = (rank, key,
                                tuple(route.sources[checkpoint + 1:]) + (route.position[0],),
                                tile)
                route.undo(checkpoint)
            if best is None:
                break
            rank, key, trail, tile = best
            if rank[0] <= current and (stagnant >= 2 or rank[0] < current - grid.k):
                excluded.add(tile)
                if len(excluded) >= breadth:
                    break
                continue
            for source in trail:
                route.step(source)
            if rank[0] > current:
                stagnant = 0
                excluded.clear()
            else:
                stagnant += 1
            visited.add(key)
    except OutOfTime:
        reason = "time limit"
    if route.best_score == bound:
        reason = "root bound"
    return route.solution(bound, reason, "macro")
