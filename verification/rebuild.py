# Copyright 2026 WireWitness contributors and Sunpost contributors.
# SPDX-License-Identifier: Apache-2.0
# Modified for offline Sunpost theorem and verdict builds. See NOTICE.
"""Build Sunpost from local, trusted, version-pinned Rattle inputs.

This verifies our crate, trusting the separately supplied checked dependencies.
The archive reader and Linux table follow the WireWitness build scripts.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tarfile
import time
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile


HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / "toolchain.lock.json").read_text())
LIBS = {
    "core": (),
    "os": ("core",),
    "access": ("core", "os"),
    "global": ("core",),
    "heap": ("core", "access", "os"),
    "alloc": ("core", "global"),
    "std": ("core", "access", "alloc", "global", "heap", "os"),
}
CACHE = LOCK["checked"]
CHUNK = 1048576


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_once(path, data, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise SystemExit(f"Refusing to follow {path}")
    if path.exists():
        if path.read_bytes() != data:
            raise SystemExit(f"Different file already present at {path}. Use a clean checkout")
    else:
        with path.open("xb") as f:
            f.write(data)
    if path.read_bytes() != data:
        raise SystemExit(f"Failed to verify {path}")
    if executable:
        path.chmod(0o755)


def check_archive(source):
    if (
        source.is_symlink()
        or source.stat().st_size != CACHE["bytes"]
        or digest(source) != CACHE["sha256"]
    ):
        raise SystemExit("Checked library archive does not match the pinned release")


def restore(source, root):
    """Stream only the permitted regular files. Never extract an archive path."""
    check_archive(source)
    library = {
        f"library/{name}/{name}.{suffix}"
        for name in LIBS
        for suffix in (
            "contracts",
            "contracts.layouts",
            "contracts.below",
            "contracts.records",
            "theorem",
            "typing",
        )
    }
    files = {}
    with tarfile.open(source, "r|gz", bufsize=CHUNK) as outer:
        for bundle in outer:
            if bundle.isdir():
                continue
            if not (bundle.isreg() and re.fullmatch(r"checked/[0-9a-f]{64}\.tar", bundle.name)):
                raise SystemExit("Unexpected member in the upstream cache")
            with tarfile.open(fileobj=outer.extractfile(bundle), mode="r|", bufsize=CHUNK) as inner:
                for member in inner:
                    key = member.name
                    logic = re.fullmatch(
                        r"bazel/checked_linux_logic/(?:[a-zA-Z0-9_.-]+\.oantt|link-records|begun|filed-modules|records/built-in|carried/(?:sum|[a-zA-Z0-9_.-]+\.rests)|libraries)",
                        key,
                    )
                    if key not in library and not logic:
                        continue
                    if not member.isreg() or key in files:
                        raise SystemExit(f"Repeated or non-file cache object {key}")
                    path = root / PurePosixPath(key)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if path.is_symlink() or path.resolve() != root.resolve() / key:
                        raise SystemExit("Link in local proof cache")
                    track = hashlib.sha256()
                    with (
                        NamedTemporaryFile(dir=path.parent) as tmp,
                        inner.extractfile(member) as src,
                    ):
                        for chunk in iter(lambda: src.read(CHUNK), b""):
                            track.update(chunk)
                            tmp.write(chunk)
                        tmp.flush()
                        if not path.exists():
                            os.link(tmp.name, path)
                    files[key] = track.hexdigest()
                    if digest(path) != files[key]:
                        raise SystemExit(f"Damaged or altered cache file {key}")
    if not library.issubset(files) or len(files) - len(library) != CACHE["logic_count"]:
        raise SystemExit("Incomplete or unexpected pinned cache")
    # Do not permit extra .oantt files to extend the pinned set.
    logic = root / "bazel/checked_linux_logic"
    if {
        str(p.relative_to(root)) for p in logic.rglob("*") if p.is_file() or p.is_symlink()
    } != files.keys() - library:
        raise SystemExit("Unexpected extra logic objects")
    print("Validated", len(files), "upstream objects", flush=True)
    return files


def table(source, dest):
    children = {}
    spec = source / "rattle/logic/linux/table/model.lock"
    for line in spec.read_text().splitlines():
        expected, name = line.split()
        if not re.fullmatch(r"[a-zA-Z0-9_/-]+\.antt", name) or name.startswith("/"):
            raise SystemExit("Bad model lock entry")
        raw = (source / "x86-model" / name).read_bytes()
        # Upstream model.bzl computes the lock before the release's header.
        if raw.startswith(b"-- Copyright "):
            lines = raw.splitlines(keepends=True)
            for i, line in enumerate(lines):
                if line.startswith((b"-- SPDX-License-Identifier: ", b"-- Modified by ")):
                    raw = b"".join(lines[i + 1 :])
                    break
                if not line.startswith(b"--"):
                    break
        if sha(raw) != expected:
            raise SystemExit(f"Wrong x86 model source {name}")
        rel = name.split("/", 3)[3]
        content = re.sub(r"(?<!\w)X86(?:User)?\.(?=[A-Z])", "RattleCallTable.", raw.decode())
        write_once(dest / rel, content.encode())
        parent = dest
        for part in rel.removesuffix(".antt").split("/"):
            children.setdefault(parent, {})[part] = None
            parent = parent / part
    for folder, items in children.items():
        if not folder.with_suffix(".antt").exists():
            write_once(folder / "Lib.antt", "".join(f"pub mod {k}\n" for k in items).encode())


def logic(source, cache, out, linux):
    root = source / "rattle"
    mounts = dict(
        re.findall(
            r'name = "(\w+)",\s+folder = "([\w/-]+)"', (root / "antt/BUILD.bazel").read_text()
        )
    )
    entries = re.findall(
        r'"//((?:logic/|antt:)[\w:/-]+)": "(\w+)"', (root / "bazel/BUILD.bazel").read_text()
    )
    data = []
    options = []
    for label, name in entries:
        if name == "RattleLinuxHost" and not linux:
            continue
        folder = (
            root
            / ("antt/" + mounts[label.split(":")[1]] if label.startswith("antt:") else label)
            / "src"
        )
        if name == "RattleCallTable":
            folder = out / "table/src"
        paths = sorted(str(x.relative_to(folder)) for x in folder.rglob("*.antt"))
        if not paths:
            raise SystemExit(f"Cannot determine logic inputs for {name}")
        raw = b"".join((folder / k).read_bytes() + b"\0" for k in paths)
        fingerprint = sha(struct.pack("<Q", len(raw)) + raw)
        data.append(" ".join([name, fingerprint, *paths]))
        options.extend(["--logic", f"{name}={folder}"])
    hashes = ("\n".join(data) + "\n").encode()
    target = out / ("linux.hashes" if linux else "all.hashes")
    if sha(hashes) != CACHE["logic_hash_files"]["verdict" if linux else "theorem"]:
        raise SystemExit("Unexpected upstream logic layout or sources")
    write_once(target, hashes)
    return [
        *options,
        "--logic-hashes",
        target,
        "--checked-logic",
        cache / "bazel/checked_linux_logic",
    ]


def flags(name, values):
    return [item for value in values for item in (name, value)]


def hashes(folder):
    return {str(p.relative_to(folder)): digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def compile_crate(source, compiler, cache, out, *, crate, runner=(), diagnostics=None):
    """Run in a fresh directory. Inputs are a trusted Rattle checkout and crate."""
    if digest(compiler) != LOCK["prebuilt"]["sha256"]["rattle"]:
        raise SystemExit("Compiler digest mismatch")
    out.mkdir(exist_ok=False, parents=True)
    snapshot = out / "crate"
    for name in ("src", "proofs", "specs"):
        shutil.copytree(crate / name, snapshot / name)
    original = hashes(snapshot)
    table(source, out / "table/src")
    common = logic(source, cache, out, False)
    linux = logic(source, cache, out, True)
    steps = []

    def run(action, name, output, *options):
        argv = [
            *runner,
            compiler,
            action,
            "--crate-name",
            name,
            "--output",
            output,
            "--threads",
            "1",
            *options,
        ]
        print(action, name, flush=True)
        start = time.monotonic()
        subprocess.run(argv, check=True, stderr=diagnostics)
        steps.append(
            {
                "action": action,
                "crate": name,
                "seconds": round(time.monotonic() - start, 2),
                "output": digest(output),
            }
        )

    def lib(name, ext):
        return cache / "library" / name / (name + "." + ext)

    def interface(name, ext):
        return out / "interfaces" / (name + "." + ext)

    def imports(deps):
        return flags("--interface", [interface(d, "rti") for d in deps]) + flags(
            "--codegen-interface", [interface(d, "rtc") for d in deps]
        )

    (out / "interfaces").mkdir()
    for name, deps in LIBS.items():
        run(
            "interface",
            name,
            interface(name, "rti"),
            "--library-crates",
            name,
            *imports(deps),
            "--codegen-output",
            interface(name, "rtc"),
            source / "rattle/library" / name / "src/lib.rt",
        )
    args = (
        common
        + imports(["core", "std"])
        + flags("--contracts", [lib(d, "contracts") for d in LIBS])
    )
    for sub, option in (("specs", "--spec"), ("proofs", "--antt")):
        args.extend(
            flags(
                option,
                [
                    f"{p.relative_to(snapshot / sub)}={p}"
                    for p in sorted((snapshot / sub).rglob("*.antt"))
                ],
            )
        )
    proof = out / "sunpost.theorem"
    run("theorem", "sunpost", proof, *args, "--untracked", snapshot / "src/main.rt")
    result = out / "sunpost-check"
    run("verdict", "sunpost", result, *linux, *[lib(d, "theorem") for d in LIBS], proof)
    if original != hashes(snapshot) or any(digest(crate / n) != v for n, v in original.items()):
        raise SystemExit("Crate changed during proof")
    receipt = {
        "sources": original,
        "compiler": digest(compiler),
        "upstream": LOCK["revision"],
        "checked_library": CACHE["sha256"],
        "steps": steps,
    }
    write_once(out / "receipt.json", (json.dumps(receipt, indent=2) + "\n").encode())
    print("Verified local crate. Upstream cache remains trusted.", digest(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Local upstream root containing rattle/ and x86-model/",
    )
    parser.add_argument("--rattle", type=Path, required=True, help="Pinned Rattle compiler")
    parser.add_argument("--archive", type=Path, required=True, help="Pinned checked.tar.gz")
    parser.add_argument("--work", type=Path, required=True, help="Fresh scratch directory")
    parser.add_argument("--runner", type=Path, help="Optional single local launcher")
    args = parser.parse_args()
    compiler = args.rattle.resolve()
    out = args.work.resolve()
    source = args.source.resolve()
    if digest(compiler) != LOCK["prebuilt"]["sha256"]["rattle"]:
        raise SystemExit("Compiler digest mismatch")
    if not (source / "rattle/library/std/src/lib.rt").is_file():
        raise SystemExit("Supply the pinned upstream source root")
    out.mkdir(parents=True, exist_ok=False)
    runner = [str(args.runner.resolve())] if args.runner else []
    restore(args.archive, out / "cache")
    result = compile_crate(
        source, compiler, out / "cache", out / "build", crate=HERE.parent / "proof", runner=runner
    )
    expected = json.loads((HERE.parent / "studies/rattle-build.json").read_text())
    same = digest(result) == expected["phases"][-1]["sha256"]
    print("Exact match to the distributed x86-64 executable", same)
    if not same:
        raise SystemExit("Successful build has different bytes. Inspect before use.")


if __name__ == "__main__":
    main()
