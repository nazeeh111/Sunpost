"""Differential and deliberate-failure tests of the Rattle-verified process.

Supply a trusted verdict executable. No compilation or downloads take place.
"""

import argparse
import hashlib
import itertools
import json
import subprocess
from pathlib import Path

import numpy as np


def run(executable, runner=None):
    cmd = ([str(runner.resolve())] if runner else []) + [str(executable.resolve())]

    def call(payload):
        return subprocess.run(cmd, input=payload, capture_output=True, timeout=480)

    limits = [0, 1, 2, 16, 1023, 1024, 2**31, 2**32 - 2, 2**32 - 1]
    cases = np.array(
        list(itertools.product([0, 1, 2, 2**32 - 1], limits, limits, limits)), dtype="<u4"
    )
    rng = np.random.default_rng(2027)
    random = rng.integers(0, 2**32, size=(10000, 4), dtype="<u4")
    random[:, 0] %= 2
    stream = np.vstack([cases, random])
    expected = []
    for mode, a, b, c in stream.tolist():  # Python natural numbers, no word-sized wrap
        if mode == 0:
            expected.append(int(a > b + c))
        elif mode == 1:
            expected.append(int(a <= b <= a + c))
        else:
            expected.append(2)
    binary = stream.tobytes()
    answers = np.array(expected, dtype="<u8").tobytes()
    proc = call(binary)
    assert proc.returncode == 0 and proc.stdout == answers
    assert call(b"").returncode == 0
    invalid = []
    for n in range(1, 16):
        result = call(binary[: 2 * 16 + n])
        if result.returncode != 3 or result.stdout:
            raise AssertionError(f"A {n}-byte fragment was not rejected cleanly")
        invalid.append(n)
    source = Path(__file__).parents[1]
    record = json.loads((source / "studies/rattle-build.json").read_text())
    sources = {
        path: hashlib.sha256((source / "proof" / path).read_bytes()).hexdigest()
        for path in record["sources"]
    }
    if sources != record["sources"]:
        raise ValueError("A proof input differs from the build receipt")
    return dict(
        sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        questions=len(stream),
        small_and_boundary=len(cases),
        random=len(random),
        input_sha256=hashlib.sha256(binary).hexdigest(),
        output_sha256=hashlib.sha256(answers).hexdigest(),
        rejected_suffix_lengths=invalid,
        receipt_sources_match=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checker", type=Path)
    p.add_argument("--runner", type=Path)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    s = json.dumps(run(a.checker, a.runner), indent=2) + "\n"
    if a.out:
        a.out.write_text(s)
    print(s)
