"""Shade optics and cut-file failure cases."""

import json
from math import pi
from pathlib import Path

import numpy as np
import pytest
from hood_check import decode, dxf, polygon, port_view, simulate
from paired_trials import transition

from hood import Assumptions, geometry, leakage

ROOT = Path(__file__).resolve().parents[1]


def test_read_drawings_and_light():
    r = json.loads((ROOT / "studies/hood.json").read_bytes())
    dims = decode(ROOT / "hood")
    x = geometry(
        {**r["screen"], "film": np.array(r["screen"]["film"])},
        Assumptions(),
        np.array(r["arcs"]),
        dims["width"],
        dims["height"],
        dims["depth"],
        dims["port_y"],
    )
    assert x == r["selected"]
    check = simulate(dims, r, 12, 6, 65)
    assert check["closure"] < 1.0e-11
    assert 3.5 < check["scenarios"]["sky"]["maximum"] < 3.8
    drawing = (ROOT / "hood/panels.dxf").read_text()
    with pytest.raises(ValueError):
        dxf(drawing.replace("$INSUNITS\n70\n4", "$INSUNITS\n70\n1"))
    with pytest.raises(ValueError):
        dxf(drawing.replace("CIRCLE", "LINE"))


def test_sphere_projection_and_diffuse_return():
    # Face on axis of a circular patch has F = r²/(r²+d²).
    x = port_view(
        np.array([[0.0, 0.0, -1]]),
        np.array([[0.0, 0.0, 1.0]]),
        dict(width=2, height=2, depth=2, port_y=0.0, radius=0.5),
        12,
    )
    assert x[0] == pytest.approx(0.25 / 4.25, abs=1.0e-12)
    square = np.array([[[-1.0, -1.0, 1.0], [1.0, -1.0, 1.0], [1.0, 1.0, 1.0], [-1.0, 1.0, 1.0]]])
    f = polygon(np.zeros((1, 3)), np.array([0, 0, 1]), square)
    axis, w = np.polynomial.legendre.leggauss(40)
    ref = np.outer(w, w) / (pi * (1 + axis[:, None] ** 2 + axis[None, :] ** 2) ** 2)
    assert f[0, 0] == pytest.approx(ref.sum(), abs=1.0e-12)
    assert leakage(530, 70, 5, 0, 40000, 0.3, 1.1, 200)["ceiling"] == pytest.approx(
        40000 * (5 / 530) ** 2
    )
    with pytest.raises(ValueError):
        leakage(530, 70, 5, 0.8, 40000, 0.3, 1.1, 200)


def test_intervention_counts():
    r = transition([1, 0, 0, 1, 0], [1, 1, 0, 0, 1])
    assert r == dict(before=2, after=3, both=1, failed_both=1, gained=2, lost=1)
    with pytest.raises(ValueError):
        transition([1], [0, 1])
