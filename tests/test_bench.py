from xml.etree import ElementTree as ET

import pytest
from bench_control import sample

from sunpost.bench import plan, reduce


def test_calibration_and_rejection(small, tmp_path):
    a = tmp_path / "blank"
    out = plan(small, a)
    assert out["samples"] == small.job.targets.size and out["state"] == "blank"
    with pytest.raises(ValueError, match="Unfilled"):
        reduce(small, a / "observations.csv")
    for name, n in [("black", 0), ("clear", 1)]:
        root = ET.parse(a / (name + "-reference.svg")).getroot()
        assert len(root.find("{*}g[@id='openings']")) == n
    f = tmp_path / "data.csv"
    sample(small, f)
    result = reduce(small, f)
    assert result["wrong_pixels"] == 0 and result["peak_deviation"] < 1e-11
    with pytest.raises(ValueError, match="span"):
        reduce(small, f, reference_min=1e7)
    invalid = tmp_path / "shuffled.csv"
    sample(small, invalid, swap=True)
    assert not reduce(small, invalid)["summary"]["meets"]


@pytest.mark.parametrize("option,error", [("duplicate", "Duplicate"), ("drop_last", "Incomplete")])
def test_partial_data_never_scores(small, tmp_path, option, error):
    f = tmp_path / "data.csv"
    sample(small, f, **{option: True})
    with pytest.raises(ValueError, match=error):
        reduce(small, f)
