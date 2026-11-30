"""A small grid router for the LED nets: two layers, back preferred.

Grid of PITCH mm cells on F (layer 0) and B (layer 1). Each routed net owns the cells
its tracks pass through, the two corner cells of every diagonal step (a different
net there would sit 0.35 mm from the track's centre line, too close at 0.2 mm
tracks) and a 3 x 3 block on both layers round every via. Fixed copper (pads,
tracks drawn by hand) blocks every cell closer than FIXED_R to it for other nets:
FIXED_R covers half a track, the clearance and the worst case between grid points.

Nets are routed one terminal at a time onto the growing tree (Prim), by Dijkstra.
Conflicts are settled the PathFinder way: cells used by several nets get dearer
each round (present and history cost) until no cell is shared.

The result is checked by KiCad's DRC afterwards; this module only aims to be right
by construction.
"""
import heapq
import math

PITCH = 0.5
FIXED_R = 0.66          # 0.1 half track + 0.2 clearance + 0.36 grid worst case
EDGE_R = 0.95           # copper 0.5 from the edge, plus the same allowance
VIA_PAD_R = 0.5         # via centre to any SMD pad copper
COST_F = 15.0           # front is for crossings only
COST_B = 1.0
COST_VIA = 4.0
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


class Grid:
    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0 = x0, y0
        self.nx = int((x1 - x0) / PITCH) + 1
        self.ny = int((y1 - y0) / PITCH) + 1
        n = self.nx * self.ny
        # per layer: None = free, -1 = blocked for all, set() of nets allowed
        self.allow = [[None] * n, [None] * n]
        self.novia = [False] * n

    def xy(self, c):
        return (self.x0 + (c % self.nx) * PITCH, self.y0 + (c // self.nx) * PITCH)

    def cell(self, x, y):
        i = round((x - self.x0) / PITCH)
        j = round((y - self.y0) / PITCH)
        return j * self.nx + i

    def cells_near(self, geom, r):
        """Cells whose centre is within r of a shapely geometry."""
        from shapely.geometry import Point
        bx0, by0, bx1, by1 = geom.bounds
        i0 = max(0, int((bx0 - r - self.x0) / PITCH) - 1)
        i1 = min(self.nx - 1, int((bx1 + r - self.x0) / PITCH) + 1)
        j0 = max(0, int((by0 - r - self.y0) / PITCH) - 1)
        j1 = min(self.ny - 1, int((by1 + r - self.y0) / PITCH) + 1)
        out = []
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                x, y = self.x0 + i * PITCH, self.y0 + j * PITCH
                if geom.distance(Point(x, y)) < r:
                    out.append(j * self.nx + i)
        return out

    def block(self, layer, cells):
        for c in cells:
            self.allow[layer][c] = -1

    def reserve(self, layer, cells, net):
        """Copper of `net`: other nets may not use these cells."""
        a = self.allow[layer]
        for c in cells:
            if a[c] == -1:
                continue
            if a[c] is None:
                a[c] = {net}
            elif net not in a[c]:
                a[c] = -1  # near two different nets: nobody

    def ok(self, layer, c, net):
        a = self.allow[layer][c]
        return a is None or (a != -1 and net in a)


def route(grid, nets, iterations=40, log=print):
    """nets: {name: [terminal cells on layer 0]}. Returns {name: [paths]}, a path
    being a list of (layer, cell)."""
    n = grid.nx * grid.ny
    nx = grid.nx
    hist = [[0.0] * n, [0.0] * n]
    result = {}
    usage = {}
    pres = 0.5
    for it in range(iterations):
        occ = [[0] * n, [0] * n]
        used_by = {}
        for name in usage:
            for (l, c) in usage[name]:
                occ[l][c] += 1
        for name, terms in nets.items():
            # rip up this net
            for (l, c) in usage.get(name, ()):
                occ[l][c] -= 1
            paths, used = _route_net(grid, name, terms, occ, hist, pres)
            result[name] = paths
            usage[name] = used
            for (l, c) in used:
                occ[l][c] += 1
        shared = [(l, c) for l in (0, 1) for c in range(n) if occ[l][c] > 1]
        log(f"  route pass {it + 1}: {len(shared)} shared cells")
        if it == iterations - 1 or (it % 10 == 9):
            pts = sorted({(round(grid.xy(c)[0]), round(grid.xy(c)[1]), l) for l, c in shared})
            log(f"    where (x, y, layer): {pts[:30]}")
        if not shared:
            return result
        for (l, c) in shared:
            hist[l][c] += 1.0
        pres *= 1.6
    raise RuntimeError("router did not converge")


def _route_net(grid, net, terms, occ, hist, pres):
    nx, ny = grid.nx, grid.ny
    tree = {(0, terms[0])}
    used = {(0, terms[0])}
    paths = []
    left = list(terms[1:])
    while left:
        targets = {(0, t) for t in left}
        path = _dijkstra(grid, net, tree, targets, occ, hist, pres)
        if path is None:
            raise RuntimeError(f"no path for {net}")
        paths.append(path)
        end = path[-1][1]
        left.remove(end)
        for k, (l, c) in enumerate(path):
            tree.add((l, c))
            used.add((l, c))
            if k:
                pl, pc = path[k - 1]
                if pl != l:  # via: 3 x 3 on both layers
                    for dj in (-1, 0, 1):
                        for di in (-1, 0, 1):
                            q = c + dj * nx + di
                            used.add((0, q)); used.add((1, q))
                else:
                    di, dj = c % nx - pc % nx, c // nx - pc // nx
                    if di and dj:  # diagonal: the two corners
                        used.add((l, pc + di)); used.add((l, pc + dj * nx))
    return paths, used


def _dijkstra(grid, net, sources, targets, occ, hist, pres):
    nx, ny = grid.nx, grid.ny
    INF = float("inf")
    dist = {}
    prev = {}
    h = []
    for s in sources:
        dist[s] = 0.0
        h.append((0.0, s))
    heapq.heapify(h)
    allow0, allow1 = grid.allow

    def cost_of(l, c):
        base = COST_F if l == 0 else COST_B
        return base * (1 + hist[l][c]) * (1 + pres * occ[l][c])

    def cong(l, c):
        # congestion only, for cells a move claims besides the one it lands on
        return 2.0 * (hist[l][c] + pres * occ[l][c])

    def passable(l, c):
        a = (allow0, allow1)[l][c]
        return a is None or (a != -1 and net in a)

    while h:
        d, (l, c) = heapq.heappop(h)
        if d > dist.get((l, c), INF):
            continue
        if (l, c) in targets:
            path = [(l, c)]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        i, j = c % nx, c // nx
        for di, dj in DIRS:
            ii, jj = i + di, j + dj
            if not (0 <= ii < nx and 0 <= jj < ny):
                continue
            q = jj * nx + ii
            if not passable(l, q):
                continue
            step = 1.0
            if di and dj:
                if not (passable(l, c + di) and passable(l, c + dj * nx)):
                    continue
                step = 1.4142
                cst = step * cost_of(l, q) + cong(l, c + di) + cong(l, c + dj * nx)
            else:
                cst = step * cost_of(l, q)
            nd = d + cst
            if nd < dist.get((l, q), INF):
                dist[(l, q)] = nd
                prev[(l, q)] = (l, c)
                heapq.heappush(h, (nd, (l, q)))
        # via
        if not grid.novia[c]:
            o = 1 - l
            okv = True
            extra = 0.0
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    q = c + dj * nx + di
                    if not (passable(0, q) and passable(1, q)):
                        okv = False
                        break
                    extra += cong(0, q) + cong(1, q)
                if not okv:
                    break
            if okv:
                nd = d + COST_VIA * (1 + hist[o][c]) + extra
                if nd < dist.get((o, c), INF):
                    dist[(o, c)] = nd
                    prev[(o, c)] = (l, c)
                    heapq.heappush(h, (nd, (o, c)))
    return None


def to_geometry(grid, path, owner_of, keep=frozenset()):
    """A cell path as (layer, [points]) runs and via points. 90 degree corners are cut
    to 45 when the inner corner cell is free of other nets (owner_of(layer, cell)
    returns the number of other nets using it). Cells in `keep` (where another path
    of the net joins) are never cut away."""
    nx = grid.nx
    runs, vias = [], []
    cur_l, cur = path[0][0], [path[0][1]]
    for (l, c) in path[1:]:
        if l != cur_l:
            vias.append(c)
            runs.append((cur_l, cur))
            cur_l, cur = l, [c]
        else:
            cur.append(c)
    runs.append((cur_l, cur))
    out = []
    for l, cells in runs:
        pts = [grid.xy(c) for c in cells]
        # cut right angles
        k = 1
        res = [pts[0]]
        while k < len(pts) - 1:
            a, p, b = pts[k - 1], pts[k], pts[k + 1]
            d1 = (p[0] - a[0], p[1] - a[1])
            d2 = (b[0] - p[0], b[1] - p[1])
            if abs(d1[0] * d2[0] + d1[1] * d2[1]) < 1e-9 and (l, grid.cell(*p)) not in keep:
                inner = grid.cell(a[0] + d2[0], a[1] + d2[1])
                if owner_of(l, inner) == 0:
                    res.append(a if res[-1] != a else res[-1])
                    res.append(b)
                    k += 2
                    continue
            res.append(p)
            k += 1
        if k == len(pts) - 1:
            res.append(pts[-1])
        # merge collinear points
        m = [res[0]]
        for q in res[1:]:
            if q == m[-1]:
                continue
            if len(m) >= 2:
                a, b = m[-2], m[-1]
                if abs((b[0] - a[0]) * (q[1] - b[1]) - (b[1] - a[1]) * (q[0] - b[0])) < 1e-9:
                    m[-1] = q
                    continue
            m.append(q)
        out.append((l, m))
    return out, [grid.xy(c) for c in vias]
