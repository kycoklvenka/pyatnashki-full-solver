"""Shorten long ORDERs using exact paths inside small rectangles."""

from functools import lru_cache
from heapq import heappop, heappush
from time import perf_counter

from .problem import DELTA


@lru_cache(maxsize=32)
def _rectangle_paths(height, width, blank, costs):
    """Canonical tile labels are the one-based starting cells."""
    shifts = tuple(range(0, 4 * height * width, 4))
    edges = []
    for cell in range(height * width):
        r, c = divmod(cell, width)
        edges.append(tuple((rr * width + cc, d) for d, (dr, dc) in enumerate(DELTA)
                           if 0 <= (rr := r - dr) < height and 0 <= (cc := c - dc) < width))
    root = sum((cell + 1) << shift for cell, shift in enumerate(shifts) if cell != blank)
    paths = {root: (0, b"")}
    queue = [(0, 0, root, blank)]
    while queue:
        paid, length, state, hole = heappop(queue)
        saved_paid, route = paths[state]
        if (paid, length) != (saved_paid, len(route)):
            continue
        for source, d in edges[hole]:
            tile = (state >> shifts[source]) & 15
            child = state ^ (tile << shifts[hole]) ^ (tile << shifts[source])
            cost = paid + costs[d]
            old = paths.get(child)
            if old is None or (cost, length + 1) < (old[0], len(old[1])):
                paths[child] = (cost, route + bytes((d,)))
                heappush(queue, (cost, length + 1, child, source))
    return root, paths


def shorten_rectangles(puzzle, order, deadline):
    """Return a candidate with identical endpoints, committing only cheaper windows."""
    rows, cols = puzzle.rows, puzzle.cols
    shapes = ((2, 3), (3, 2))
    shapes = tuple((h, w) for h, w in shapes if h <= rows and w <= cols)
    if not shapes or len(order) < 6:
        return order
    coords = tuple(divmod(i, cols) for i in range(len(puzzle.board)))
    stride = (cols, -cols, 1, -1)
    directions = bytes(d for _, d in order)
    costs = puzzle.costs
    improved = bytearray()
    start = 0
    blank = puzzle.board.index(0)
    size = len(directions)
    tables = {}
    next_check = 0
    changed = False

    while start + 5 < size:
        if start >= next_check:
            if perf_counter() >= deadline:
                break
            next_check = start + 4096
        hole = blank
        r0, c0 = coords[hole]
        top = bottom = r0
        left = right = c0
        stops = [0] * len(shapes)
        charge = 0
        cells = [hole]
        prices = [0]
        for d in directions[start:start + 20]:
            hole += stride[d]
            r, c = coords[hole]
            top, bottom = min(top, r), max(bottom, r)
            left, right = min(left, c), max(right, c)
            height, width = bottom - top + 1, right - left + 1
            fit = False
            for index, (h, w) in enumerate(shapes):
                if height <= h and width <= w:
                    stops[index] = len(cells)
                    fit = True
            if not fit:
                break
            cells.append(hole)
            charge += costs[d]
            prices.append(charge)
        best = (0, 0)
        replacement = None
        consumed = 1
        finish = blank + stride[directions[start]]
        for shape, steps in zip(shapes, stops):
            if steps < 6:
                continue
            h, w = shape
            used = [coords[cell] for cell in cells[:steps + 1]]
            first_r = min(min(r for r, _ in used), rows - h)
            first_c = min(min(c for _, c in used), cols - w)
            locations = [4 * ((r - first_r) * w + c - first_c) for r, c in used]
            key = h, w, locations[0] // 4
            table = tables.get(key)
            if table is None:
                table = tables[key] = _rectangle_paths(*key, costs)
            state, paths = table
            empty = locations[0]
            for new in locations[1:]:
                tile = (state >> new) & 15
                state ^= (tile << empty) ^ (tile << new)
                empty = new
            cost, route = paths[state]
            saving = (prices[steps] - cost, steps - len(route))
            if saving > best:
                best, replacement, consumed, finish = saving, route, steps, cells[steps]
        if replacement is None:
            improved.append(directions[start])
        else:
            improved.extend(replacement)
            changed = True
        start += consumed
        blank = finish
    if not changed:
        return order
    improved.extend(directions[start:])
    board = list(puzzle.board)
    blank = board.index(0)
    moves = tuple(tuple((tile, d) for d in range(4)) for tile in range(len(board)))
    result = []
    for d in improved:
        source = blank + stride[d]
        tile = board[source]
        result.append(moves[tile][d])
        board[blank], board[source] = tile, 0
        blank = source
    return tuple(result)
