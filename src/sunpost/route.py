"""High-level planner. Produce verified films or an actionable refusal to print."""

import json
import zipfile
from copy import deepcopy
from pathlib import Path

from . import fins
from .appointments import clock, date_span, load, normalize, when
from .bundle import fingerprints, new_directory
from .conflicts import describe, lower_bound, shared_rays
from .daylight import calendar_text, csv_text
from .envelope import optics
from .placement import Limit, illumination, season_plan
from .project import json_text
from .route_print import films, instructions, make, replay

CREATED = "2026-12-01T00:00:00Z"  # reproducible publication metadata, not the observation date


def _summary(job, frames, r):
    p = r.profile
    mu = min(o.bundle.cosine for o in r.choices)
    diff = p.headroom(illumination(job), mu)
    return dict(
        max_move_min=r.objective[0],
        sum_move_min=r.objective[1],
        profile=p.priority,
        stock_mm=p.z / 1000,
        aperture_mm=[p.half / 500, p.hy / 500],
        size_mm=[v / 1000 for v in p.size_um(job["size"])],
        season_radius_days=r.season,
        dated_run_days=job.get("run_days", 1 + 2 * r.season)
        if any(t["date"] != "annual" for t in job["tracks"])
        else None,
        direct_error_upper=p.miss / 1e9,
        minimum_cos_ppm=mu,
        viewer_headroom_lux=None if diff is None else round(diff, 6),
        shifts_min=[v.shift for v in r.choices],
        scheduled=[clock(v.at) for v in r.choices],
    )


def _suggestions(job, code):
    """Changing a requirement creates a separate proposal. Never print it here."""
    if code == "sheet":
        j = deepcopy(job)
        j["max_mm"] = [min(2500, s * 33 + 20) for s in j["size"]]
        yield "Allow a larger sheet", j
    if code == "light" and job["light"] not in ("hood", "optics"):
        j = deepcopy(job)
        j["light"] = "hood"
        yield "Use the hood conditions with at least 85000 direct normal lux", j
    if (code == "elevation" or (code == "common ray" and job["guard"])) and any(
        t["date"] == "annual" for t in job["tracks"]
    ):
        j = deepcopy(job)
        for t in j["tracks"]:
            if t["date"] == "annual":
                t["date"] = j["sample_date"]
        yield "Limit annual tracks to the sample date", j
    if job["season"] > 0:
        j = deepcopy(job)
        j["extend"] = j["season"] - 1
        j["season"] = 0
        yield "Search shorter continuous seasons around the same dates", j
    if not job["share"] and len({w for t in job["tracks"] for w in t["frames"]}) < sum(
        len(t["frames"]) for t in job["tracks"]
    ):
        j = deepcopy(job)
        j["share"] = True
        yield "Allow identical images to share tiles", j
    if job["fins"]:
        j = deepcopy(job)
        j["fins"] = False
        yield "Protect only the stated hours without an all-day stop", j
    if code != "sheet" and any(t["move"] < min(120, 60 * job["step"]) for t in job["tracks"]):
        j = deepcopy(job)
        for t in j["tracks"]:
            t["move"] = max(t["move"], min(120, 60 * j["step"]))
        yield "Retain the movies and allow more time flexibility", j


def _repair(job, reason):
    attempts = []
    for label, proposal in _suggestions(job, reason):
        try:
            variant = normalize(proposal)
            frames, r = season_plan(variant, diagnose=False)
        except Limit:
            attempts.append(dict(change=label, status="unresolved"))
            continue
        except ValueError as exc:
            attempts.append(dict(change=label, status="unavailable", reason=str(exc)))
            continue
        if r.profile:
            # Confirm the geometrical layout in memory. The proposal still needs
            # an explicit compile request to write any fabrication files.
            make(variant, frames, r)
            attempts.append(dict(change=label, status="fits", **_summary(variant, frames, r)))
            return attempts, variant
        attempts.append(dict(change=label, status="blocked"))
    return attempts, None


def plan(job, *, suggest=True):
    frames, r = season_plan(job)
    shared = shared_rays(job, frames)
    report = dict(
        format="sunpost-route-report/1",
        title=job["title"],
        appointments=len(frames),
        profiles_in_size=r.profiles,
        clock_step_min=job["step"],
        light_budget=illumination(job),
        light_limits=None
        if illumination(job) is None
        else dict(
            zip(
                (
                    "minimum_direct_normal_lux",
                    "maximum_diffuse_horizontal_lux",
                    "maximum_viewer_lux",
                    "minimum_ratio",
                ),
                illumination(job),
            )
        ),
        calendar_limits=r.calendar_limits,
        annual_equal_directions=shared,
        annual_uniform_disk_lower_bound=lower_bound(job, frames),
        search="complete in the specified finite catalogue",
        family=job["family"],
        season_tests=[dict(radius_days=k, feasible=v) for k, v in r.tried],
    )
    if r.profile is None:
        code, reason = describe(job, frames, r, shared)
        report.update(
            status="blocked",
            code=code,
            explanation=reason,
            irreducible_slots=[v + 1 for v in r.core],
            deletions=r.witnesses,
            slot_index=[
                dict(track=f.track + 1, frame=f.index + 1, requested=clock(f.target))
                for f in frames
            ],
        )
        proposal = None
        if suggest:
            report["alternatives"], proposal = _repair(job, code)
        return report, None, proposal
    d = make(job, frames, r)
    report.update(
        status="retimed" if r.objective[0] else "as requested",
        solution=_summary(job, frames, r),
        apron_clearance_um=d.p.isolation - max(map(abs, d.p.origin)),
        optical_bound={
            **optics(d.p.z, d.p.half, d.p.hy, d.p.floor),
            "arbitrary_binary_frames": None if job["share"] else len(frames),
        },
        schedule=[when(job, f, o) for f, o in zip(frames, r.choices)],
    )
    if job["guard"]:
        sweeps = {f.track: f.sweep for f in frames}
        report["protection"] = dict(
            guard_solar=job["guard"],
            foreign_code_geometric_overlap=0,
            minimum_cos_ppm=min(x.cosine for x in sweeps.values()),
            boxes=sum(len(x.boxes) for x in sweeps.values()),
            phase_offset_um=d.p.phase,
            apron_cells=d.p.pad,
        )
    if job["fins"]:
        report["stop"] = fins.certificate(d)
    if r.season or job.get("run_days"):
        report["date_ranges"] = [
            None
            if t["date"] == "annual"
            else [date_span(t["date"], r.season, job.get("run_days"))[i] for i in (0, -1)]
            for t in job["tracks"]
        ]
    return report, d, None


def _files(job, command, suggest):
    report, d, variant = plan(job, suggest=suggest)
    docs = {"request.json": job, "report.json": report}
    contents = {}
    if variant is not None:
        docs["proposal.json"] = variant
    if d is not None:
        contents.update(films(d))
        docs["layout.json"] = d.layout()
        docs["decisions.json"] = replay(d, contents["code.svg"], command)
        contents.update(fins.templates(d))
        contents["BUILD.md"] = (instructions(d) + fins.note(d)).encode()
        rows = []
        for f, o in zip(d.frames, d.choices):
            day = job["tracks"][f.track]["date"]
            for date in (
                date_span(day, d.season, job.get("run_days")) if day != "annual" else [None]
            ):
                rows.append(when(job, f, o, date))
        rows.sort(key=lambda r: (r["track"], r["date"], r["frame"]))
        contents["schedule.csv"] = csv_text(rows).encode()
        contents["screenings.ics"] = calendar_text(rows, CREATED).encode()
    for name, value in docs.items():
        contents[name] = json_text(value).encode()
    return report, contents


def from_kit(path):
    """Read only a bounded portable request and the selected geometry. Never extract a ZIP."""
    names = {
        "request.json",
        "BUILD.txt",
        "entrance.svg",
        "code.svg",
        "wrap-north-south.svg",
        "wrap-east-west.svg",
        "solution.json",
        "schedule.csv",
        "screenings.ics",
    }
    extra = {"rib.svg", "cap.svg", "wall-guide.svg"}
    try:
        with zipfile.ZipFile(path) as z:
            items = z.infolist()
            found = set(z.namelist())
            if (
                len(found) != len(items)
                or found not in (names, names | extra)
                or any(
                    v.flag_bits & 1
                    or v.compress_type != zipfile.ZIP_STORED
                    or v.file_size > 128 * 1024**2
                    for v in items
                )
                or z.getinfo("request.json").file_size > 3000000
                or z.getinfo("solution.json").file_size > 100000
            ):
                raise ValueError(
                    "Use an original Fieldbook print ZIP, or supply its request.json separately"
                )
            d = normalize(json.loads(z.read("request.json")))
            if bool(found & extra) != d["fins"]:
                raise ValueError("The stop templates differ from the request")
            spec = json.loads(z.read("solution.json"))
            art = {n: z.read(n) for n in found if n.endswith(".svg")}
            return d, (spec, art)
    except zipfile.BadZipFile as exc:
        raise ValueError("Damaged print ZIP") from exc


def save(job, out, command=None, *, suggest=True, kit=None):
    report, contents = _files(job, command, suggest)
    if kit is not None:
        spec, art = kit
        solution = report.get("solution", {})
        if report["status"] == "blocked" or spec != dict(
            format="sunpost-offline/1",
            profile=solution.get("profile"),
            days=solution.get("season_radius_days"),
            moves=solution.get("shifts_min"),
            scope="simulated",
            executed_rattle=False,
        ):
            raise ValueError("Portable assignment differs from the Python solution")
        if art != {n: b for n, b in contents.items() if n.endswith(".svg")}:
            raise ValueError("Portable print geometry differs from the Python solution")
    with new_directory(out) as root:
        for name, raw in contents.items():
            (root / name).write_bytes(raw)
        (root / "sha256.json").write_text(json_text(fingerprints(root)), encoding="utf8")
    answer = {
        k: report[k]
        for k in ("status", "code", "explanation", "irreducible_slots", "alternatives", "solution")
        if k in report
    }
    if "decisions.json" in contents:
        v = json.loads(contents["decisions.json"])
        answer.update(rattle_executed=v["executed"], records=v["records"])
    if kit is not None:
        answer.update(portable_svgs_matched=len(kit[1]), calendar_regenerated=True)
    if "proposal.json" in contents:
        answer.update(proposal="proposal.json", printed=False)
    return answer


def verify(root, command=None, source=None):
    """Regenerate schedule, finite optimum, decoded masks and optical bounds."""
    root = Path(root)
    if root.is_symlink() or any(p.is_symlink() or not p.is_file() for p in root.iterdir()):
        raise ValueError("Use a plain directory of regular print files")
    hashes = json.loads((root / "sha256.json").read_bytes())
    if hashes != fingerprints(root):
        raise ValueError("A project file differs from its checksum")
    job = normalize(json.loads((root / "request.json").read_bytes()))
    if source is not None and job != load(source):
        raise ValueError("The input movie or specification changed")
    saved = json.loads((root / "report.json").read_bytes())
    report, expected = _files(job, command, "alternatives" in saved)
    if set(hashes) != set(expected):
        raise ValueError("The file list differs from the reconstructed plan")
    for name, value in expected.items():
        if name == "decisions.json":
            continue
        if value != (root / name).read_bytes():
            raise ValueError(f"Rebuilding the job changed {name}")
    result = dict(
        status=report["status"],
        input_match=source is not None,
        finite_replay=True,
        files=len(expected),
    )
    if "decisions.json" in expected:
        original = json.loads((root / "decisions.json").read_bytes())
        now = json.loads(expected["decisions.json"])
        ran = original.get("executed")
        if type(ran) is not bool or any(
            (k in original) != ran for k in ("checker_sha256", "output_sha256")
        ):
            raise ValueError("Inconsistent Rattle receipt")
        if ran and (
            original["output_sha256"] != original["expected_sha256"]
            or (command and now["checker_sha256"] != original["checker_sha256"])
        ):
            raise ValueError("Rattle receipt or selected checker changed")

        def strip(v):
            return {
                k: q
                for k, q in v.items()
                if k not in ("output_sha256", "checker_sha256", "executed")
            }

        if strip(original) != strip(now):
            raise ValueError("Integer comparison stream changed")
        result.update(pdf_match=True, recorded_checker=ran, decisions=now)
    return result


def arguments(sub, checker_args):
    p = sub.add_parser(
        "best-season", help="choose the longest common run in a year at the requested solar times"
    )
    p.add_argument(
        "job",
        type=Path,
        help="reuse locations, films, sheet and solar times. Replaces dates and locks movement",
    )
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--from-date", help="first candidate date YYYY-MM-DD")
    p.add_argument("--through", help="last candidate date YYYY-MM-DD inclusive")
    p.add_argument("-o", "--out", type=Path, required=True)
    checker_args(p)
    p = sub.add_parser(
        "plan", help="fit movies to dates or full years and minimize the required time changes"
    )
    p.add_argument(
        "job", type=Path, help="movie request, portable request.json or Fieldbook film ZIP"
    )
    p.add_argument("-o", "--out", type=Path, required=True)
    p.add_argument("--no-suggestions", action="store_true", help="skip tested proposals on failure")
    checker_args(p)
    p = sub.add_parser(
        "find-dates",
        help="locate every supported screening date at a new site on a fixed Route plate",
    )
    p.add_argument("folder", type=Path)
    p.add_argument("--site", type=float, nargs=2, metavar=("LAT", "LON"), required=True)
    p.add_argument("--zone", default="UTC", help="IANA time zone")
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--hold", type=int, help="optional shorter half-duration in solar minutes")
    p.add_argument("--radius", type=float, default=0, help="latitude range on each side, degrees")
    p.add_argument("-o", "--out", type=Path, required=True)
    p = sub.add_parser(
        "scan-plan",
        help="find scheduled and extra showings by simulating the printed masks at any site",
    )
    p.add_argument("folder", type=Path)
    station = p.add_mutually_exclusive_group(required=True)
    station.add_argument("--track", type=int, help="one-based location number in the request")
    station.add_argument("--site", type=float, nargs=2, metavar=("LAT", "LON"))
    p.add_argument("--zone", help="IANA time zone for a custom site")
    p.add_argument("--date", required=True, help="local date of transit, YYYY-MM-DD")
    p.add_argument("--step", type=int, default=1, help="sample spacing in apparent solar minutes")
    p.add_argument("--lux", type=float, nargs=3, metavar=("DIRECT", "DIFFUSE", "VIEWER"))
    p.add_argument("--contrast", type=float)
    p.add_argument("-o", "--out", type=Path, required=True)
    p = sub.add_parser(
        "check-plan", help="rebuild a route from its portable request and read back its films"
    )
    p.add_argument("folder", type=Path)
    p.add_argument("--job", type=Path)
    checker_args(p)


def run(a, command):
    if a.action == "best-season":
        from .calendar_fit import run as calendar_run

        return calendar_run(a, command)
    if a.action == "find-dates":
        from .season_scan import run

        return run(a)
    if a.action == "scan-plan":
        from .route_scan import run_scan

        return run_scan(a)
    if a.action == "plan":
        job, kit = from_kit(a.job) if a.job.suffix.lower() == ".zip" else (load(a.job), None)
        return save(job, a.out, command, suggest=not a.no_suggestions, kit=kit)
    return verify(a.folder, command, a.job)
