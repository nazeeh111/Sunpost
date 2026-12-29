import numpy as np

from sunpost.atlas import invert, matches
from sunpost.solar import Site, solar


def test_inverse():
    rng = np.random.default_rng(52)
    n = 0
    for i in range(180):
        site = Site(
            "field", rng.uniform(-89, 89), rng.uniform(-180, 180), pressure=rng.uniform(700, 1020)
        )
        when = f"2027-{1 + i % 12:02}-21T{i % 24:02}:42Z"
        original = solar(site, when)
        if original.el < 4:
            continue
        solutions = invert(original.vector, when, site)
        assert 1 <= len(solutions) <= 2
        assert min(abs(x.lat - site.lat) + abs(x.lon - site.lon) for x in solutions) < 1e-6
        n += 1
    assert n > 40


def test_grid_repeats(small):
    d = small
    p = d.plate
    for i, e in enumerate(d.job.events):
        matches_at = matches(d, i)
        assert matches_at[0]["same_site"] and matches_at[0]["tv"] < 1e-6
        for point in matches_at:
            s = Site("where", point["lat"], point["lon"])
            a, _ = p.mount.project(solar(s, e.utc).vector)
            b, _ = p.mount.project(e.sun.vector)
            assert np.allclose((a - b) * p.gap / p.pitch, point["periods"], atol=1.0e-6)
            assert point["max_direct_change"] <= point["tv"] + 1e-10
