"""Check the finite-channel theorems with AnTT, optionally both standalone kernels."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--antt", type=Path, required=True)
    p.add_argument("--lib", type=Path, required=True)
    p.add_argument("--core", type=Path)
    p.add_argument("--runner", type=Path, help="Optional Linux runner forwarding ANTT_CACHE_DIR")
    p.add_argument("--work", type=Path, required=True, help="A fresh project-local directory")
    p.add_argument("--report", type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--annual", action="store_true", help="check the annual channel and witness-strip counts"
    )
    group.add_argument(
        "--paired", action="store_true", help="check the complementary group theorems"
    )
    a = p.parse_args()
    src = Path(__file__).parents[1] / (
        "theory/annual" if a.annual else "theory/paired" if a.paired else "theory/src"
    )
    base = a.work.resolve()
    lib = a.lib.resolve()
    base.mkdir(exist_ok=False)
    shutil.copytree(src, base / "src")
    opts = dict(name="SolarFilm", mounts=dict(std=str(lib), native=str(lib / "native")))
    opts["native-extensions"] = ["nat"]
    (base / "antt-project.json").write_text(json.dumps(opts))
    cache = base / "cache"
    cache.mkdir()
    env = dict(os.environ, ANTT_CACHE_DIR=str(cache))
    exe = a.antt.resolve()
    runner = [str(a.runner.resolve())] if a.runner else []
    args = [*runner, exe, "check", "-j", "1", "--arena-nodes", "4194304"]
    subprocess.run([*args, "--no-cache", "src"], cwd=base, check=True, env=env)

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    report = dict(
        source_sha256=sha(src / "Lib.antt"),
        checker=sha(exe),
        mode="no-cache",
        extension="nat",
        axioms=[],
        holes=False,
    )
    if a.core:
        subprocess.run([*args, "src"], cwd=base, check=True, env=env)
        tool = a.core.resolve()
        claims = ["overlap", "impossible", "arbitrary", "pointwise-optimal", "quota-optimal"]
        if a.paired:
            claims = ["minimum", "attained", "complement", "both-errors", "constant-area"]
        if a.annual:
            claims = [
                "no-three",
                "count",
                "cap",
                "ceiling",
                "required-length",
                "triangle",
                "decode-three",
                "uncertainty",
                "forecast",
            ]
        flags = [arg for name in claims for arg in ["--show", "SolarFilm." + name]]
        checked = subprocess.run(
            [*runner, tool, "--kernel", "both", "--allow-native-ext", "nat", *flags, cache],
            cwd=base,
            check=False,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(checked.stdout.decode())
        checked.check_returncode()
        if not any(cache.iterdir()):
            raise ValueError("No elaborated modules for the independent kernels")
        report.update(standalone=sha(tool), kernels="both", claims=claims)
    assert report["source_sha256"] == sha(base / "src/Lib.antt")
    if a.report:
        a.report.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
