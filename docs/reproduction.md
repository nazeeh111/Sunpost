# Release and reproduction

## Three ways to run Sunpost

1. Open [Fieldbook](../Fieldbook.html) locally to design a plate, test a
   date or compare two locations. The [tour](../Tour.html)
   follows the synchronized film, [Studio](../synchronized/Studio.html) edits it,
   and [Sunpost](../Sunpost.html) compares the ten main runs. No service or
   account is required. A Git-hosted HTML source page cannot run the simulator
   inline. Save the raw file locally or extract it from the ZIP.
2. Extract the [complete kit](https://github.com/nazeeh111/Sunpost/archive/refs/tags/v0.2.0.zip).
   It contains source, tests, artwork, fabrication and experiment files,
   the guide, the optional Linux verification program and a pure Python
   wheel inside `downloads`. Start with [the command guide](usage.md).
3. From a Git checkout use the source install below. The dependencies
   need an available package index or a local package store. The optional
   Linux program is never run automatically by the compiler.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ".[test]"
python -m pytest -q
sunpost check examples/postcard.json
sunpost compile examples/postcard.json -o first-card
sunpost verify first-card
sunpost simulate first-card --track 1 --count 49 --seconds 60 -o first-playback
```

All generated directories should be new. The examples include original
programmatically drawn artwork, with scripts in [examples](../examples).
The uploaded historical display, its drawings, the independent solar
library and the Rattle build environment are not bundled.

## Integrity

Choose **Source code (zip)** on the [release page](https://github.com/nazeeh111/Sunpost/releases/tag/v0.2.0).
This is the complete kit. Extract it and open a terminal in the folder
with `README.md`. Check the files before installing or running anything.
On macOS replace `sha256sum` with `shasum -a 256`.

```sh
sha256sum -c FILES.sha256
```

The internal file list covers every other file, including the Python
wheel. [GitHub generates the archive](https://docs.github.com/en/repositories/working-with-files/using-files/downloading-source-code-archives)
and may change its compression. Compare the extracted files. For independent
verification compare the commit ID, then check `FILES.sha256` against the
digest in the release notes. A checksum detects changes relative to its list. Review the [proof guide](proof.md) and the
[notices](../NOTICE.md) before using the optional executable.

## Which test supports which result?

| Question | Reproduction path |
|---|---|
| Can the new films and calendars be reproduced? | [Version 0.2 checks](verification-02.md) include independent PDF decoding, a second optimizer, plate transfer, calendar search, wall clearance, weather and a camera control. |
| Can the historical result be checked? | [SVG capture, union integration and edge waves](original.md) require the separately obtained, digest-matched input. |
| Did the printed rectangles encode the intended signals? | [Film reconstruction and coherent-wave tests](validation.md) cover the ten main editions. [The extra rear print](synchrony.md) has separate evidence. |
| How much can any image carry? | [Capacity](capacity.md), [one-minute theorem](grid-proof.md) and [alternate solar models](solar-shape.md). |
| How much can change between frames? | [Continuous fades](fades.md), [registration square](synchrony.md), [traveling bands](latitude.md) and [individual shifts](alignment.md). |
| Could clouds and room light erase the signal? | [Mixture](weather.md), [hood](hood.md), [detector model](noise.md) and [reflective insert](screen.md). |
| Can a new user draw and export? | [The editor export test](../tools/check_studio.py) decodes two serialized kits and recompiles changed inputs with Python. The [event test](../tools/editor_controls.cjs) exercises controls using mock elements. |
| What is proved? | [Rattle and AnTT](proof.md) identify the checked propositions, upstream sources, independent kernels and trusted steps. |
| What would validate a physical device? | [The bench protocol](../calibration/PROTOCOL.md) requires actual controls and measurements. Synthetic readings are clearly labeled. |

Run numerical checks on trusted local files with assertions enabled. Several
scripts deliberately execute embedded JavaScript or a supplied checker.
The Node engine checks do not exercise CSS, native downloads or file pickers.
A visual browser session was unavailable during testing. The rendered guide,
animation frames and printed drawings were checked separately.

## Tested environment

The recorded experiments used Python 3.12.13 on arm64 macOS, NumPy 2.3.5,
SciPy 1.18.1, Pillow 13.0.0, ReportLab 4.4.10 and Node 24.14.0. Regression
and document tests used pytest 9.2.0, pypdf 6.21.4 and pypdfium2 5.13.0.
The time-zone package available in the test environment was tzdata 2026.6.
The OS time-zone database can take precedence. The replay binary targets
x86-64 Linux. The reference ephemeris comparison pins pvlib 0.13.1.
The optional tour movie renderer used `@napi-rs/canvas` 0.1.100.

Timing, optimizer decisions, numeric arrays, PDF compression and file
digests can vary between platforms. Use the exact archived inputs to
replay integer comparisons. When resimulating, inspect the tolerances,
selected geometry and margins. The guide distinguishes point predictions,
sampled trajectories and conditional bounds.

## Build the distribution

From the repository root use two fresh directories outside the selected
source and experiment directories. The packing recipe reads metadata and
copies resources from `pyproject.toml` and `src/sunpost`. It uses WheelFile
to emit the flat pure-Python wheel, with an integrity RECORD and an entry
point. Standard source installation uses the separate setuptools backend.

```sh
python -m pip install wheel packaging pypdf Pillow
python tools/release.py --work package-work --out package-drop
python tools/validate_release.py package-drop
(cd package-drop && sha256sum -c SHA256SUMS)
```

The distribution validator checks the hashes of the products and every
archive member against its source. It also verifies wheel metadata,
resources and RECORD, links in Markdown, experiment identities, PDF
structure and frame counts. It never publishes or installs the products.
`SHA256SUMS` covers the eight local products in `package-drop`. The local
ZIP contains the same files as the tagged GitHub ZIP in a folder named
`Sunpost`. Use `python tools/validate_release.py package-drop --compare-zip
path/to/tagged.zip` to compare contents across the two container formats.

The release wheel was installed in a fresh environment with the listed
scientific libraries already available and no package downloads. The
standard source build was not confirmed on the development host because
its filesystem denied cleanup of temporary build directories. The
prebuilt wheel avoids that environment-specific step.
