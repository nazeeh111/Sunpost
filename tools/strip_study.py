"""Check the instrumented receiver, including noise, faults and a held-out image."""

import argparse
import subprocess
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

import numpy as np
from PIL import Image

from sunpost.annual_print import audit, read
from sunpost.annual_print import decode as read_polygons
from sunpost.bundle import digest
from sunpost.daily import simulate
from sunpost.daylight import exposure, transit
from sunpost.project import json_text
from sunpost.slab import SUNNY
from sunpost.solar import Site
from sunpost.witness import PARITY, decode, invariants, read_image


def integer_replay(frame, command):
    # Reconstruct signs from the printed row instead of taking PROBES.
    signed = 2 * frame[:, -1, 1:17].astype(np.int64).T - 1
    A = np.column_stack((np.ones(16, dtype=np.int64), signed))
    if np.any(frame[:, -1, 0]) or not np.all(frame[:, -1, -1]):
        raise ValueError("Dark or full reference differs")
    tables = []
    expected = []
    names = {}

    def check(name, L, R, limit=0, want=True):
        a, b, c = np.broadcast_arrays(L, R, limit)
        mat = np.column_stack((np.ones(a.size, dtype=np.int64), a.ravel(), b.ravel(), c.ravel()))
        if not np.issubdtype(mat.dtype, np.integer) or mat.min() < 0 or mat.max() >= 2**32:
            raise ValueError("Not a 32-bit nonnegative question")
        tables.append(mat)
        expected.extend([int(want)] * len(mat))
        names[name] = names.get(name, 0) + len(mat)

    check("balance", frame[:, -1, 1:17].sum(1, dtype=np.int64), 8)
    check(
        "pair_distance",
        [np.count_nonzero(signed[:, i] != signed[:, j]) for i, j in combinations(range(10), 2)],
        8,
    )
    check("parity", PARITY.T @ A + 16, 16)
    choices = np.array(list(product((-1, 1), repeat=10)), dtype=np.int64)
    Z = np.column_stack((np.ones(1024, dtype=np.int64), choices))
    indices = list(range(16)) + [None]
    for i in indices:
        # Construct the exact inverse from a second calculation. The normal
        # equations for the reduced table are small. Round only the candidate.
        keep = np.arange(16) != (-1 if i is None else i)
        B = A[keep]
        M = np.rint(80 * np.linalg.solve(B.T @ B, B.T)).astype(np.int64)
        check("identity", M @ B + 256, 80 * np.eye(11, dtype=np.int64) + 256)
        check("row_norm", abs(M).sum(1), 80)
        limit = 230 if i is None else 400
        rows = abs(Z @ M).sum(1)
        check("history_upper", rows, limit, limit)
        check("attained", rows.max(), limit)
    check("six_rejections", [0, 1, 79, 81, 231, 401], [1, 0, 80, 80, 230, 400], 0, False)
    table = np.vstack(tables).astype("<u4").tobytes()
    answer = np.array(expected, dtype="<u8").tobytes()
    output = subprocess.run(
        command, input=table, timeout=900, check=True, capture_output=True
    ).stdout
    if output != answer:
        raise ValueError("The checker disagreed with a calibration comparison")
    return dict(
        checker_sha256=digest(Path(command[-1])),
        records=len(expected),
        groups=names,
        input_sha256=sha256(table).hexdigest(),
        expected_sha256=sha256(answer).hexdigest(),
        output_sha256=sha256(output).hexdigest(),
    )


def hard(bits):
    """Every possible choice of at most three changed hard decisions."""
    codes = bits[:, -1, 1:-1].astype(np.int64)
    masks = []
    for n in range(4):
        for indices in combinations(range(16), n):
            errors = np.zeros(16, np.int64)
            errors[list(indices)] = 1
            masks.append(errors)
    trials = np.stack(masks)
    for i, word in enumerate(codes):
        cost = np.count_nonzero((trials ^ word)[:, None, :] != codes[None, :, :], axis=2)
        assert np.all(np.argmin(cost, axis=1) == i)
        assert cost[:, i].max() == 3 and np.delete(cost, i, axis=1).min() == 5
    half = codes[0].copy()
    change = np.flatnonzero(codes[0] != codes[1])[:4]
    half[change] ^= 1
    distances = np.count_nonzero(codes != half, axis=1)
    assert distances[0] == distances[1] == distances.min() == 4
    return dict(total=10 * len(masks), wrong=0, four_flip_tie=distances)


def noise(d):
    """The response coefficients are unknown to the inverse. Include outliers
    in both controls, compare all gain intervals and check every slot label.
    """
    rng = np.random.default_rng(134579)
    bits = d.frames
    clean = d.frames[:, :-1]
    truth = np.linspace(0.02, 0.075, 10)
    checks = 0
    near = 0
    max_res = 0.0
    min_gap = np.inf
    for j in range(10):
        g = truth.copy()
        g[j] = 2.7
        screen = 0.18 + np.einsum("k,kij->ij", g, bits)
        for erase in range(18):
            for bias in (0.014, 0.4, 3.0, -2.0):
                eps = 0.01
                data = screen + rng.uniform(-eps, eps, size=screen.shape)
                data[-1, erase] += bias
                out = decode(data[-1], eps, clean, observed=data[:-1])
                assert out["slot"] == j + 1 and out["status"] == "separated"
                assert erase + 1 in out["possible_omissions"]
                assert np.all(out["gain_min"] <= g) and np.all(out["gain_max"] >= g)
                assert out["contrast_floor"] <= (0.18 + g[j]) / (0.18 + g.sum() - g[j]) + 1e-10
                assert out["held_out"]["min_inconsistent_pixels"] == 0
                min_gap = min(min_gap, out["minimum_gap"])
                max_res = max(max_res, out["held_out"]["max_abs_residual"])
                checks += 1
        # Equal responses from two distinct slots cannot name a dominant one.
        g[(j + 2) % 10] = g[j]
        s = 0.18 + g @ bits[:, -1, :]
        out = decode(s, eps, clean)
        assert out["slot"] is None
        near += 1
    return dict(
        seed=134579,
        trials=checks,
        per_cell_error=0.01,
        wrong=0,
        distance_from_tie_min=min_gap,
        max_prediction_difference=max_res,
        equal_channels_refused=near,
    )


def exposure_study(d):
    rows = []
    for s in [
        Site("Amman", 31.95, 35.93, "Asia/Amman"),
        Site("Sydney", -33.8688, 151.2093, "Australia/Sydney"),
    ]:
        for date in ("2027-03-20", "2027-06-21", "2027-12-21"):
            dt = transit(s, date)
            floors = []
            for t in d.cfg.minutes:
                report = simulate(d, s, exposure(s, dt, t), SUNNY)
                r = report["reference"]
                assert (
                    r["slot"] == report["scheduled_slot"]
                    and r["held_out"]["min_inconsistent_pixels"] == 0
                )
                floors.append(r["contrast_floor"])
            rows.append(dict(site=s.name, day=date, contrasts=floors))
    return rows


def photographs(d, folder):
    from dataclasses import replace

    site = Site("Amman", 31.95, 35.93, "Asia/Amman")
    stamp = "2027-06-21T12:38:00+03:00"
    active = simulate(d, site, stamp)
    h, w = active["luminance_cd_m2"].shape

    def transform(corners):
        r = []
        for (u, v), (x, y) in zip([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]], corners):
            r.extend(([x, y, 1, 0, 0, 0, -x * u, -y * u], [0, 0, 0, x, y, 1, -x * v, -y * v]))
        return np.append(
            np.linalg.solve(r, np.array([[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]]).ravel()), 1
        ).reshape(3, 3)

    corners = [[44, 40], [951, 67], [908, 665], [69, 610]]
    fy, fx = np.indices((708, 999))
    matrix = transform(corners)
    coords = matrix @ np.array([fx.ravel() + 0.5, fy.ravel() + 0.5, np.ones(fx.size)])
    y, x = np.floor(coords[1::-1] / coords[2]).astype(int)
    inside = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    results = {}
    for name in ["intact", "one_bad_cell", "held_out_mismatch", "no_sun", "clipped"]:
        values = active["luminance_cd_m2"].copy() / 32
        if name == "one_bad_cell":
            values[-1, 9] = 0.94
        if name == "held_out_mismatch":
            values[1:4, 2:5] = 0.93
        if name == "clipped":
            values[1:4, 2:5] = 1.0
        if name == "no_sun":
            values = (
                simulate(d, site, stamp, replace(SUNNY, direct_lux=0.0))["luminance_cd_m2"] / 32
            )
        pixels = np.full(fx.size, 0.025)
        pixels[inside] = values[y[inside], x[inside]]
        # Unmixed square cell averages in perspective. No optics or lens PSF is
        # claimed for this numerical camera-readback exercise.
        raw = np.rint(
            np.where(pixels <= 0.0031308, pixels * 12.92, 1.055 * pixels ** (1 / 2.4) - 0.055) * 255
        )
        img = Image.fromarray(raw.reshape(fx.shape).astype(np.uint8))
        fn = folder / (name + ".png")
        img.save(fn)
        reading = read_image(d, fn, 0.020, corners)
        results[name] = dict(
            slot=reading["slot"],
            status=reading["status"],
            held_out=reading["held_out"],
            contrast_floor=reading.get("contrast_floor"),
            sha256=digest(fn),
        )
    assert results["intact"]["slot"] == results["one_bad_cell"]["slot"] == 3
    assert results["held_out_mismatch"]["status"] == "spatial mismatch"
    assert results["clipped"]["status"] == "clipping risk"
    assert results["no_sun"]["slot"] is None
    return dict(
        simulated=True,
        site=site.name,
        timestamp=stamp,
        white_point_cd_m2=32.0,
        corners=corners,
        epsilon=0.020,
        tests=results,
    )


def main(args):
    folder = args.plate
    d = read(folder)
    if not d.instrumented:
        raise ValueError("Use the receiver with the reference row")
    command = ([str(args.runner.resolve())] if args.runner else []) + [str(args.rattle.resolve())]
    audit(folder, command)
    bits = read_polygons(d, (folder / "code.svg").read_bytes())
    args.out.mkdir()
    result = dict(
        invariants=invariants(),
        proof=integer_replay(bits, command),
        hard=hard(bits),
        faults=noise(d),
        inversion=exposure_study(d),
        camera=photographs(d, args.out),
    )
    (args.out / "readback.json").write_text(json_text(result), encoding="utf-8")
    print(result["proof"], result["faults"], result["camera"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plate", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rattle", type=Path, required=True)
    p.add_argument("--runner", type=Path)
    main(p.parse_args())
