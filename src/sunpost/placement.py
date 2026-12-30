"""Exact finite-domain scheduling, with pair constraints and deletion diagnostics.

A domain is a bit set of choices ordered by increasing absolute time change.
A domain of None means that the frame was removed in a smaller test problem.
A zero domain is a contradiction. No heuristic beam width is used.
"""

from collections import deque
from dataclasses import dataclass

from .envelope import LIGHTS, coverage, profiles, readout, union


class Limit(ValueError):
    """No feasibility or optimality claim can be made after a limit."""


@dataclass
class Work:
    nodes: int = 0
    comparisons: int = 0
    masks: int = 0

    def visit(self):
        self.nodes += 1
        if self.nodes > 300000:
            raise Limit(
                "Search unresolved after 300000 nodes. Increase the time step, lock some times or use rigid tracks"
            )


def indices(domain):
    while domain:
        b = domain & -domain
        yield b.bit_length() - 1
        domain ^= b


def first(domain):
    return (domain & -domain).bit_length() - 1


def available(job):
    return tuple(
        p
        for p in profiles(job["family"])
        if p.z // 1000 in job["stock_mm"]
        and all(u <= 1000 * x for u, x in zip(p.size_um(job["size"]), job["max_mm"]))
    )


def illumination(job):
    v = job["light"]
    return tuple(v) if isinstance(v, list) else LIGHTS[v]


class Graph:
    """One choice per frame. No overlap for different independently writable words."""

    def __init__(self, job, frames, p, work, *, fixed=False):
        self.p = p
        self.frames = frames
        self.work = work
        self.hold = job["hold"]
        self.share = job["share"]
        self.step = job["step"]
        self.minimum = p.threshold(illumination(job))
        self.rows = {}
        self.pairs = {}
        self.options = [
            tuple(
                o
                for o in f.options
                if o.bundle.cosine >= self.minimum and (not fixed or o.shift == 0)
            )
            for f in frames
        ]
        if job["fins"]:
            from .appointments import parse_time
            from .fins import height, margins

            depth = height(p, 720 - parse_time(job["guard"][0]))
            self.options = [
                tuple(o for o in values if min(margins(p, o, depth)) >= 0)
                for values in self.options
            ]
        if job["guard"]:
            guards = {f.track: f.sweep for f in frames}
            if any(g.cosine < p.floor for g in guards.values()):
                self.options = [() for _ in frames]
            elif any(self.options):
                blocked = {i: 0 for i in guards}
                for i, g in guards.items():
                    mask = union(p, g)
                    for j in guards:
                        if i != j:
                            blocked[j] |= mask
                self.options = [
                    tuple(o for o in opts if not (self._mask(o) & blocked[f.track]))
                    for f, opts in zip(frames, self.options)
                ]
        self.cost = [[abs(o.shift) for o in group] for group in self.options]
        self.domains = [(1 << len(g)) - 1 for g in self.options]

    def mask(self, i, x):
        return self._mask(self.options[i][x])

    def _mask(self, opt):
        key = id(opt.bundle)
        if key not in self.rows:
            self.work.masks += 1
            self.rows[key] = coverage(self.p, opt.bundle)[0]
        return self.rows[key]

    def supports(self, i, x, j):
        key = i, x, j
        if key in self.pairs:
            return self.pairs[key]
        fi, fj = self.frames[i], self.frames[j]
        a = self.options[i][x]
        both = fi.track == fj.track
        direction = 1 if fi.index < fj.index else -1
        lock = both and fi.rigid
        share = self.share and fi.word == fj.word
        choices = self.options[j]
        self.work.comparisons += len(choices)
        if self.work.comparisons > 40000000:
            raise Limit(
                "Search unresolved after 40 million candidate comparisons. Increase the time step or reduce flexibility"
            )
        allowed = 0
        m = 0 if share else self.mask(i, x)
        for y, b in enumerate(choices):
            if both and (
                direction * (b.at - a.at) <= 2 * self.hold or (lock and a.shift != b.shift)
            ):
                continue
            if not share and m & self.mask(j, y):
                continue
            allowed |= 1 << y
        self.pairs[key] = allowed
        return allowed

    def revise(self, d, queue):
        """Enforce arc consistency. A removed choice has no possible partner."""
        todo = deque(queue)
        dirty = set(todo)
        while todo:
            i = todo.popleft()
            dirty.discard(i)
            x = d[i]
            if not x:
                return False
            for j, y in enumerate(d):
                if i == j or y is None:
                    continue
                supported = 0
                for a in indices(x):
                    supported |= self.supports(i, a, j)
                    if supported & y == y:
                        break
                new = supported & y
                if not new:
                    return False
                if new != y:
                    d[j] = new
                    if j not in dirty:
                        dirty.add(j)
                        todo.append(j)
        return True

    def solve(self, radius, *, subset=None, improve=False, ceiling=None):
        """Find one solution or minimize total absolute motion below a strict ceiling."""
        groups = list(range(len(self.frames))) if subset is None else sorted(subset)
        start = [None] * len(self.frames)
        for i in groups:
            # Each option table remains sorted after filtering by incidence.
            start[i] = (1 << sum(c <= radius for c in self.cost[i])) - 1
            if not start[i]:
                return None
        best = None
        bound = ceiling if ceiling is not None else 1 + radius * len(groups)

        def visit(d, queue):
            nonlocal best, bound
            self.work.visit()
            while True:
                if not self.revise(d, queue):
                    return False
                least = [(i, self.cost[i][first(d[i])]) for i in groups]
                lower = sum(c for i, c in least)
                if lower >= bound:
                    return False
                queue = []
                # Stop any choice that would breach the incumbent even if
                # all other frames had their cheapest remaining assignment.
                for i, c in least:
                    q = d[i]
                    while self.cost[i][q.bit_length() - 1] - c + lower >= bound:
                        q ^= 1 << (q.bit_length() - 1)
                    if q != d[i]:
                        d[i] = q
                        queue.append(i)
                if not queue:
                    break
            if self.p.pad:
                used = 0
                for i in groups:
                    if d[i].bit_count() == 1:
                        used |= self.mask(i, first(d[i]))
                if readout(self.p, used) is None:
                    return False
            branches = [i for i in groups if d[i].bit_count() > 1]
            if not branches:
                best = tuple(
                    self.options[i][first(q)] if q is not None else None for i, q in enumerate(d)
                )
                bound = lower
                return True
            k = min(branches, key=lambda i: d[i].bit_count())
            found = False
            baseline = lower - self.cost[k][first(d[k])]
            for a in indices(d[k]):
                if baseline + self.cost[k][a] >= bound:
                    break
                child = d.copy()
                child[k] = 1 << a
                if visit(child, [k]):
                    found = True
                    if not improve:
                        break
            return found

        visit(start, groups)
        visit = None  # break the recursive closure before allocating another graph
        return best


def objective(values, p):
    cost = [abs(v.shift) for v in values]
    return max(cost), sum(cost), p.priority


def _size(values):
    return max((abs(v.shift) for v in values if v is not None), default=0)


def optimum(graph, max_move, best):
    """Search the monotone radius subproblems, then optimize the sum at the limit."""
    step = graph.step
    # Test zero in the separate exact pass. Move in expanding intervals.
    limit = min(max_move, best[0]) if best is not None else max_move
    k = limit // step
    if not k or any(not x for x in graph.domains):
        return None
    lo, hi = 0, 1
    sol = None
    while True:
        test = graph.solve(hi * step)
        if test is not None:
            sol = test
            hi = _size(test) // step
            break
        if hi >= k:
            return None
        lo, hi = hi, min(k, 2 * hi)
    while hi > lo + 1:
        mid = (hi + lo) // 2
        test = graph.solve(mid * step)
        if test is None:
            lo = mid
        else:
            sol, hi = test, _size(test) // step
    radius = hi * step
    cap = objective(sol, graph.p)[1]
    if best is not None and radius == best[0]:
        cap = min(cap, best[1] + int(graph.p.priority < best[2]))
    if cap > radius:
        cheaper = graph.solve(radius, improve=True, ceiling=cap)
        if cheaper is not None:
            sol = cheaper
    return sol


@dataclass
class Result:
    profile: object
    choices: tuple
    objective: tuple
    work: Work
    profiles: int
    core: tuple = ()
    witnesses: tuple = ()
    season: int = 0
    tried: tuple = ()
    calendar_limits: tuple = ()


def max_shift(job):
    return max(tr["move"] // job["step"] * job["step"] for tr in job["tracks"])


def irreducible(job, frames, profiles, radius, work):
    """A subset-minimal obstruction across all included geometries.

    Deletion witnesses are independently replayable feasible assignments.
    The set is not necessarily the smallest-cardinality obstruction.
    """
    core = list(range(len(frames)))
    graphs = [Graph(job, frames, p, work) for p in profiles]
    witnesses = {}
    for drop in reversed(range(len(frames))):
        smaller = [i for i in core if i != drop]
        for g in graphs:
            sol = g.solve(radius, subset=smaller)
            if sol is not None:
                witnesses[drop] = (g.p, sol)
                break
        else:
            core = smaller
    out = []
    for drop in core:
        p, sol = witnesses[drop]
        out.append(
            dict(
                omit=drop + 1,
                profile=p.priority,
                shifts_min={str(i + 1): sol[i].shift for i in core if i != drop},
            )
        )
    return tuple(core), tuple(out)


def choose(job, frames, *, diagnose=True, work=None):
    profiles = available(job)
    if work is None:
        work = Work()
    best, plan = None, None
    # At zero motion all times are fixed. First successful geometry in
    # descending flux order is optimal. No losing option may change the film.
    for p in profiles:
        sol = Graph(job, frames, p, work, fixed=True).solve(0)
        if sol is not None:
            return Result(p, sol, objective(sol, p), work, len(profiles))
    limit = max_shift(job)
    if limit:
        # Small pupils tend to find low radii quickly. Priority is a separate
        # final tie-break, so the traversal order does not pick the geometry.
        for p in sorted(profiles, key=lambda p: (p.half / p.z, p.priority)):
            sol = optimum(Graph(job, frames, p, work), limit, best)
            if sol is not None and (best is None or objective(sol, p) < best):
                best = objective(sol, p)
                plan = Result(p, sol, best, work, len(profiles))
    if plan is not None:
        return plan
    core, witnesses = (), ()
    if diagnose and profiles:
        core, witnesses = irreducible(job, frames, profiles, limit, work)
    return Result(None, (), (), work, len(profiles), core, witnesses)


def season_plan(job, *, diagnose=True):
    """Maximize symmetric seasonal radius first. All target times stay fixed across dates."""
    from .appointments import appointments
    from .daylight import NoTransit

    work = Work()
    profiles = available(job)
    lo, hi = job["season"], job["extend"]
    tried = []
    limits = []

    def fits(k):
        try:
            frames = appointments(job, k)
        except NoTransit as exc:
            # A required missing date cannot be skipped inside a continuous
            # season. A smaller radius can still be valid.
            if k == job["season"]:
                raise
            limits.append(str(exc))
            tried.append((k, False))
            return False
        d = max_shift(job)
        for p in profiles:
            if Graph(job, frames, p, work).solve(d) is not None:
                tried.append((k, True))
                return True
        tried.append((k, False))
        return False

    # A fixed angular subdivision ensures masks only grow while the
    # incidence lower bound can only decrease as days are added.
    if lo < hi and profiles and fits(lo):
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if fits(mid):
                lo = mid
            else:
                hi = mid - 1
    frames = appointments(job, lo)
    result = choose(job, frames, diagnose=diagnose, work=work)
    result.season = lo
    result.tried = tuple(tried)
    result.calendar_limits = tuple(dict.fromkeys(limits))
    return frames, result
