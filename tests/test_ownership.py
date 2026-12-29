from dataclasses import replace

import numpy as np
import pytest

from sunpost.bundle import save, verify
from sunpost.cloud import cloud
from sunpost.decisions import program
from sunpost.design import Incompatible
from sunpost.motion import smooth
from sunpost.ownership import assign, encode_assigned, partition


def test_universal_assignment(small, tmp_path):
    s = assign(small.job, small)
    o = s.stats["assignment"]["owners"]
    assert s.stats["capacity"]["lower"] == len(s.job.events)
    assert s.stats["nominal_capacity"]["certified_owner_min_hit"] >= 1 - s.job.search.error
    assert np.array_equal(s.mask.patterns[s.mask.index.ravel()], s.job.y.T[:, o])
    data, expected, r = program(s.job, s.plate, s.train, s.mask, owners=o)
    kind, a, b, c = np.frombuffer(data, dtype="<u4").reshape(-1, 4).astype(np.int64).T
    assert np.array_equal(expected, np.where(kind == 0, a > b + c, (a <= b) & (b <= a + c)))
    assert r["partition_passes"] == len(s.job.events)
    assert r["response_passes"] == r["response_tests"]
    assert verify(save(s, tmp_path / "plate"))["questions"]["optimization"] == "ownership"
    with pytest.raises(Incompatible):
        assign(small.job, small, [0] * len(o))
    with pytest.raises(ValueError):
        partition(small.job, s.train, [-1] * len(o))
    with pytest.raises(ValueError):
        partition(small.job, s.train, o[:3])
    with pytest.raises(ValueError):
        cloud(s, s.job.targets[0])
    with pytest.raises(ValueError):
        smooth(s, [30])


def test_changed_artwork_keeps_one_assignment(small):
    a = assign(small.job, small)
    owners = a.stats["assignment"]["owners"]
    rng = np.random.default_rng(7261)
    art = rng.integers(0, 2, a.job.targets.shape).astype(float)
    j = replace(a.job, targets=art)
    m = encode_assigned(j, a.H, a.train, owners)
    for h in (a.H, a.train):
        out = m.pixels(h @ m.patterns.T)
        assert abs(out - j.targets).max() <= j.search.error
    # The source files and original masks remain intact.
    assert not np.array_equal(a.mask.raster(), m.raster())
