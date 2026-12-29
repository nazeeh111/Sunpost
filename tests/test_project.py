import json

import numpy as np
import pytest
from conftest import ROOT
from PIL import Image

from sunpost.bundle import read
from sunpost.cli import main
from sunpost.design import Incompatible, preflight
from sunpost.project import Search, load, read_image
from sunpost.schedule import suggest


def test_collision_diagnosis_and_recovery(tmp_path):
    path = ROOT / "examples/collision.json"
    j = load(path)
    with pytest.raises(Incompatible) as bad:
        preflight(j)
    assert bad.value.failures[0]["error_floor"] == 0.5
    out = tmp_path / "unique"
    assert main(["compile", str(path), "-o", str(out)]) == 3
    assert not out.exists()
    j.search = Search(gaps=[12], pitches=[3], apertures=[0.3], rolls=[5], shortlist=1)
    fresh, shifts = suggest(j, 12, 6)
    assert len(set(shifts)) == 2 and max(map(abs, shifts)) <= 12
    preflight(fresh)
    assert j.events != fresh.events and j.events[0].utc == j.events[1].utc


def test_actual_compile_render_and_verify(tmp_path):
    path = ROOT / "examples/tonal.json"
    out = tmp_path / "edition"
    json.loads(path.read_text())
    assert load(path).events[1].sun.el > 20
    assert main(["compile", str(path), "-o", str(out)]) == 0
    assert main(["verify", str(out)]) == 0
    p = read(out)
    assert p.stats["meets"] and not p.job.binary
    assert main(["compile", str(path), "-o", str(out)]) == 2
    frames = tmp_path / "frames"
    assert main(["simulate", str(out), "-o", str(frames), "--count", "3", "--seconds", "1500"]) == 0
    with Image.open(frames / "time-lapse.gif") as im:
        assert im.n_frames == 3
    assert len((frames / "samples.csv").read_text().splitlines()) == 4


def test_gamma_alpha_and_shape():
    a = Image.new("RGBA", (5, 5), (128, 128, 128, 255))
    assert read_image(a, (5, 5), "gray")[0, 0] == pytest.approx(0.216, abs=0.003)
    a.putpixel((0, 0), (255, 255, 255, 0))
    assert read_image(a, (5, 5), "gray")[0, 0] == 0
    assert read_image(a, (7, 4), "dither").shape == (4, 7)
    with pytest.raises(ValueError):
        read_image(a, (5, 5), "sepia")


def test_animated_image_and_explicit_offsets(tmp_path):
    frames = [Image.new("L", (4, 3), int(t)) for t in [0, 255, 0]]
    frames[0].save(tmp_path / "movie.gif", save_all=True, append_images=frames[1:], duration=120)
    site = dict(name="A", lat=1, lon=2, zone="UTC")
    track = {
        "site": site,
        "frames": "movie.gif",
        "times": ["2027-03-21T11:00Z", "2027-03-21T12:00Z", "2027-03-21T13:00Z"],
    }
    job = {"title": "Blink", "size": [4, 3], "tracks": [track]}
    path = tmp_path / "in.json"

    def readnow():
        path.write_text(json.dumps(job))
        return load(path)

    data = readnow()
    assert len(data.events) == 3
    assert np.allclose(data.targets.mean(axis=(1, 2)), [0, 1, 0])
    track["times"][1] = track["times"][0]
    with pytest.raises(ValueError, match="increasing"):
        readnow()
    track["frames"] = "../outside.png"
    with pytest.raises(ValueError, match="inside"):
        readnow()
    track["frames"] = "movie.gif"
    track["times"][0] = "2027-03-21T00:00Z"
    with pytest.raises(ValueError, match="absent"):
        readnow()


def test_physical_limits():
    with pytest.raises(ValueError):
        Search(apertures=[0])
    with pytest.raises(ValueError):
        Search(cells=1)
    with pytest.raises(ValueError):
        Search(contrast=-1)
    with pytest.raises(ValueError):
        Search(min_elevation_deg=0)
