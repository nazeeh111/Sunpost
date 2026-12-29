import sys
from pathlib import Path

import pytest

from sunpost.design import design
from sunpost.project import load

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


@pytest.fixture(scope="session")
def small():
    from dataclasses import replace

    job = load(ROOT / "examples/postcard.json")
    job.search = replace(
        job.search, pitches=[4], gaps=[15], apertures=[0.8], rolls=[45], shortlist=1
    )
    return design(job)
