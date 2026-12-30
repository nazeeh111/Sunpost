"""Search all common contiguous date runs with fixed apparent solar times.

A blocked shorter interval excludes every longer run that contains it. The
search records an interval cover of all starts at the first impossible length.
A separate replay verifies this upper bound using the ordinary planner.
"""

from copy import deepcopy
from datetime import date, timedelta

from .appointments import appointments, load, normalize
from .bundle import new_directory
from .daylight import NoTransit
from .placement import Graph, Work, available
from .project import json_text


def dates(year, first=None, last=None):
    if type(year) is not int or not 1902 <= year <= 2098:
        raise ValueError("Choose a calendar year in 1902–2098")
    start = date(year, 1, 1) if first is None else date.fromisoformat(first)
    end = date(year, 12, 31) if last is None else date.fromisoformat(last)
    if start.year != year or end.year != year or start > end:
        raise ValueError("Use increasing start and end dates in the selected year")
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def fixed(job, day, length):
    if any(t["clock"] != "solar" for t in job["tracks"]):
        raise ValueError(
            "Season search keeps apparent solar times. Convert civil tracks explicitly first"
        )
    out = deepcopy(job)
    out.update(season=0, extend=0, move=0, run_days=length)
    for t in out["tracks"]:
        t.update(date=day, move=0)
    return out


def longest(count, feasible):
    """Exact maximum over a hereditary family of calendar intervals.

    feasible(start,stop) uses *inclusive* indices. Prune sets of starts
    only if the common intersection is nonempty and already infeasible.
    """
    cache = {}

    def test(a, b):
        if (a, b) not in cache:
            cache[a, b] = feasible(a, b)
        return cache[a, b]

    def earliest(k, certificate=None):
        def descend(left, right):
            if right < left:
                return None
            # Every k-day interval in this group contains [right,left+k-1].
            if right <= left + k - 1:
                verdict = test(right, left + k - 1)
                if verdict is None:
                    if certificate is not None:
                        certificate.append((left, right))
                    return None
                if left == right:
                    return left, verdict
            m = (left + right) // 2
            hit = descend(left, m)
            return hit if hit is not None else descend(m + 1, right)

        return descend(0, count - k)

    lo, hi = 0, count
    while lo < hi:
        k = (lo + hi + 1) // 2
        if earliest(k) is None:
            hi = k - 1
        else:
            lo = k
    cover = []
    if lo < count and earliest(lo + 1, cover) is not None:
        raise ArithmeticError("Unexpected calendar upper bound")
    chosen = earliest(lo) if lo else None
    return lo, chosen, cover, len(cache)


def search(job, year, first=None, last=None):
    days = dates(year, first, last)
    base = fixed(job, days[0], 1)
    choices = available(base)
    work = Work()

    def feasible(a, b):
        if not choices:
            return None
        trial = fixed(base, days[a], b - a + 1)
        try:
            frames = appointments(trial)
        except NoTransit:
            return None
        if any(not f.options or not f.options[0].bundle.boxes for f in frames):
            return None
        for p in choices:
            # Ascending catalogue index breaks ties only after date and duration.
            if Graph(trial, frames, p, work, fixed=True).solve(0) is not None:
                return p.priority
        return None

    length, chosen, cover, checks = longest(len(days), feasible)
    details = dict(
        format="sunpost-season/1",
        first=days[0],
        last=days[-1],
        year=year,
        interval_tests=checks,
        interval_candidates=len(days) * (len(days) + 1) // 2,
        stock_options=len(choices),
        objective="longest run, earliest start, then catalogue priority",
        longest_days=length,
        first_excluded_length=None if length == len(days) else length + 1,
        exclusions=[
            dict(
                first_start=days[a],
                last_start=days[b],
                blocked_first=days[b],
                blocked_last=days[a + length],
            )
            for a, b in cover
        ],
    )
    if not length:
        details.update(
            status="blocked",
            reason="No common transit date fits the fixed solar hours and design requirements.",
        )
        return details, None
    i, priority = chosen
    details.update(status="found", start=days[i], end=days[i + length - 1], profile=priority)
    return details, normalize(fixed(base, days[i], length))


def verify_cover(job, r):
    """Recheck infeasibility of a complete cover without running longest()."""
    from .placement import choose

    days = dates(r["year"], r["first"], r["last"])
    length = r["longest_days"]
    if length < 0 or length > len(days):
        raise ValueError("Invalid calendar length")
    cursor = 0
    for group in r["exclusions"]:
        i, j = days.index(group["first_start"]), days.index(group["last_start"])
        if not (
            cursor == i <= j <= i + length < len(days)
            and group["blocked_first"] == days[j]
            and group["blocked_last"] == days[i + length]
        ):
            raise ValueError("An interval exclusion has a gap or an invalid common subinterval")
        trial = fixed(job, days[j], i + length - j + 1)
        try:
            frames = appointments(trial)
        except NoTransit:
            pass
        else:
            if choose(trial, frames, diagnose=False).profile:
                raise ValueError("A supposedly blocked subinterval fits")
        cursor = j + 1
    if cursor != len(days) - length:
        raise ValueError("The exclusion cover misses possible starts")
    if length:
        i = days.index(r["start"])
        if i + length > len(days) or r["end"] != days[i + length - 1]:
            raise ValueError("Reported duration does not match the calendar")
        trial = fixed(job, r["start"], length)
        best = choose(trial, appointments(trial), diagnose=False)
        if not best.profile or best.profile.priority != r["profile"]:
            raise ValueError("The reported construction is not feasible")
    return True


def run(args, command):
    from .route import save

    original = load(args.job)
    report, selected = search(original, args.year, args.from_date, args.through)
    with new_directory(args.out) as root:
        (root / "calendar-fit.json").write_text(json_text(report), encoding="utf8")
        (root / "original.json").write_text(json_text(original), encoding="utf8")
        if selected is not None:
            (root / "selected.json").write_text(json_text(selected), encoding="utf8")
            outcome = save(selected, root / "plate", command, suggest=False)
            if outcome.get("solution", {}).get("profile") != report["profile"]:
                raise ArithmeticError("Calendar choice did not replay")
    return {k: v for k, v in report.items() if k != "exclusions"}
