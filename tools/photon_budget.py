"""Sample the conditional information bound over a range of detector gains."""

import argparse
from pathlib import Path

from sunpost.bundle import read
from sunpost.noise import assess
from sunpost.project import json_text


def scan(d):
    rows = []
    for gain in [0.001, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 25.0, 35.0, 50.0]:
        result = assess(d, gain)
        rows.append(
            dict(
                gain=gain,
                all_count_information=result["information_upper_bits"],
                bit_bound=result["independent_bit_upper"],
                sun_error=result["largest_equal_prior_sunny_error"],
                cloud_error=result["sources"][-1]["at_supplied_gain"]["equal_prior_error"],
            )
        )
    return dict(
        gain_unit="mean photoelectrons per cd/m² per pixel exposure",
        dark_electrons=0.0,
        family_failure_budget=0.05,
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    table = scan(read(args.edition))
    with args.out.open("x") as out:
        out.write(json_text(table))
    print(table["rows"][1], table["rows"][-1])
