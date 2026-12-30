"""Calendar-discovery study with unchanged times, movies, stock and light.

Use the Daylight request for all three pairs. Test the interval covers,
not only the selected films. A negative observation is a catalogue limit.
"""

import argparse
from copy import deepcopy
from pathlib import Path

from sunpost.appointments import load
from sunpost.calendar_fit import search, verify_cover
from sunpost.project import json_text

PAIRS = [
    ("daylight", None),
    (
        "chile",
        [
            ("Coquimbo", -29.9533, -71.3436, "America/Santiago"),
            ("Valdivia", -39.8142, -73.2459, "America/Santiago"),
        ],
    ),
    (
        "east",
        [
            ("Fukuoka", 33.5902, 130.4017, "Asia/Tokyo"),
            ("Incheon", 37.4563, 126.7052, "Asia/Seoul"),
        ],
    ),
]


def replay(source):
    original = load(source)
    results = {}
    for key, pair in PAIRS:
        j = deepcopy(original)
        if pair:
            for t, (name, lat, lon, zone) in zip(j["tracks"], pair):
                t.update(name=name, lat=lat, lon=lon, zone=zone)
        r, job = search(j, 2027)
        verify_cover(j, r)
        results[key] = dict(original=j, result=r, selected=job)
        print(key, r["longest_days"], len(r["exclusions"]), flush=True)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    checks = replay(args.job)
    with args.out.open("x", encoding="utf8") as out:
        out.write(json_text(checks))
