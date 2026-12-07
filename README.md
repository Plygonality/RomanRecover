# RomanRecoverer

Injection-and-recovery benchmarks for Nancy Grace Roman Space Telescope Wide Field Instrument source catalogues.

Given injected sources and a detector catalogue, RomanRecoverer reports which injections were recovered, the positional offsets, and the completeness of that recovery. It does not claim that anomalous sources are discoveries, it does not replace [Roman I-Sim](https://romanisim.readthedocs.io/en/latest/romanisim/image.html), and it does not implement a source detector.

The GitHub repository that holds this code is [Plygonality/RomanRecover](https://github.com/Plygonality/RomanRecover).

## Five-minute demo

The catalogue benchmark and the synthetic scene need no Roman installation and no network once the dependencies are installed.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

romanrecoverer doctor

romanrecoverer evaluate \
  --truth examples/points_truth.csv \
  --detections examples/points_catalog.csv \
  --radius-px 2.0 \
  --out reports/points

romanrecoverer synth \
  --config examples/controlled_scene.toml \
  --out build/synthetic
```

`reports/points/metrics.json` is the machine-readable result. `reports/points/report.html` is the summary. On the committed demonstration tables the result is:

* 8 injected, 8 eligible, 7 recovered, 1 unmatched injection (`t08`), 2 unmatched detections (`d08`, `d09`)
* completeness `7/8 = 0.875`
* Wilson 95% interval `0.529` to `0.978`; Clopper–Pearson 95% `0.473` to `0.997`; bootstrap percentile interval `0.625` to `1.0` (2000 resamples, seed 12345). The bootstrap collapses toward the high side because 7 of 8 trials succeeded. Quote the Wilson interval.
* precision `NOT_APPLICABLE` — the two unmatched detections are not called false positives
* photometry `NOT_APPLICABLE` — `amplitude` is a dimensionless Gaussian peak, and `snr` is not that quantity
* median residual `dx = 0.20` px, `dy = 0.10` px; RMS separation `0.340` px

The same run is stored in [examples/outputs/points](examples/outputs/points): `metrics.json`, `matches.csv`, `strata.csv`, `report.html`, and the four figures. Those tables are a software demonstration, not a Roman observation and not an NGRST-Discovery-Toolkit product.

`build/synthetic/` contains `image.npz`, `truth.csv`, and a metadata sidecar. The image is a dimensionless demonstration. Peak amplitude is not an AB magnitude.

To push that synthetic scene through an external program:

```bash
romanrecoverer run \
  --image build/synthetic/image.npz \
  --truth build/synthetic/truth.csv \
  --detector command \
  --detector-cmd "python examples/detectors/offset_catalogue.py --truth {truth} --output {detections} --min-amplitude 0" \
  --radius-px 2.0 \
  --out reports/pipeline
```

`examples/detectors/offset_catalogue.py` is a test double, not a detector and not `ngrst-discover`. The report records the exact command, the exit status, and stdout/stderr.

The NGRST integration command is:

```bash
romanrecoverer run \
  --image demo_scene.npz \
  --truth demo_scene_truth.csv \
  --detector ngrst-discover \
  --out reports/pipeline
```

`demo_scene.npz` and `demo_scene_truth.csv` are the files written by the toolkit scene generator (`python src/make_demo.py` in NGRST-Discovery-Toolkit). The NPZ science array is named `data`. The same file may also contain `dq` and `err`, each the same shape as `data`, and the truth arrays `truth_x`, `truth_y`, `truth_amplitude`, `truth_sigma`, and `truth_class` as one group. RomanRecoverer reads `data` for the association figure and for the image shape. `--truth` is the companion CSV. The truth arrays inside the NPZ are a copy of that table, and they are not used as a second catalogue. `dq` is the toolkit data-quality plane. The Recover mask is the separate `mask` array on a Recover NPZ.

The metrics for that file are labelled `synthetic_demonstration`. `dataset_kind` is `SYNTHETIC_NGRST`, taken from the toolkit loader contract (`ngrst.io.load_demo_file`), because the NPZ has no `dataset_kind` field of its own. The scene is a synthetic Gaussian image. Photometry stays `NOT_APPLICABLE`: truth `amplitude` is an uncalibrated peak, and detections store `segment_flux`.

`romanrecoverer synth` writes a different NPZ. Its array is named `image`, with an optional `mask`. That file is the input for `--detector command`. It is a different layout from the toolkit NPZ.

An NPZ that matches neither layout is an error (exit 2). The message lists the arrays in the file and the two layouts above. A file that contains both `image` and `data` is an error as well: the names belong to different layouts, and this package does not pick one. Roman `.asdf` files are not opened by RomanRecoverer.

When `ngrst-discover` is on `PATH`, RomanRecoverer reads `--help` and builds a command only if that text shows a positional `input` plus `--processed-dir` and `--candidate-dir`:

```text
ngrst-discover demo_scene.npz \
  --processed-dir reports/pipeline/detector/processed \
  --candidate-dir reports/pipeline/detector/candidates
```

The catalogue is then `reports/pipeline/detector/processed/demo_scene_catalog.csv`, beside `demo_scene_run.json`. Candidate PNGs are under `reports/pipeline/detector/candidates/demo_scene/`. Other toolkit flags stay at their defaults. `--scene` is not forwarded; that flag belongs to the toolkit's `make_demo.py`.

Without `ngrst-discover` on `PATH`, or when `--help` does not show this interface, the command exits `4`. Pass `--detector-cmd` to supply the command yourself. There is no hidden download.

```bash
romanrecoverer doctor --require romanisim   # exit 4 until romanisim 0.15.0 is installed
```

## Install

Python 3.11 or 3.12.

```bash
pip install -e ".[dev]"          # catalogue benchmark, synthetic scenes, tests
pip install -e ".[science]"      # optional photutils and pyarrow
pip install -e ".[roman]"        # optional romanisim==0.15.0 and roman_datamodels
```

Core libraries are NumPy, SciPy, Astropy, pandas, and Matplotlib. The catalogue workflow does not import romanisim.

## Commands

| Command | Role |
| --- | --- |
| `evaluate` | Match an existing truth CSV to a detection CSV. |
| `synth` | Write a seeded synthetic image and truth catalogue. |
| `run` | Call an external detector, then evaluate. |
| `doctor` | Show versions and skipped adapters. |
| `compare` | Difference of two metrics files. Does not pick a threshold. |

Exit codes: `0` ok, `2` invalid inputs, `3` the detector process failed, `4` a requested science dependency is missing.

## Modes

Every report states one of `catalogue_only`, `synthetic_demonstration`, `romanisim_l2`, or caller-supplied `real_data`. Synthetic output is labelled `dimensionless_synthetic` unless a real calibration was supplied, and this package does not invent one. Roman I-Sim L2 injection is documented in [docs/roman-adapter.md](docs/roman-adapter.md), including the cosmic-ray, nonlinearity, and persistence shortcuts in romanisim 0.15.0. If that library is absent the adapter status is `SKIPPED_DEPENDENCY`. It never falls back to a Gaussian stamp.

## Documentation

* [docs/scientific-assumptions.md](docs/scientific-assumptions.md) — eligibility, intervals, false positives, photometry
* [docs/matching.md](docs/matching.md) — one-to-one assignment and tie breaks
* [docs/roman-adapter.md](docs/roman-adapter.md) — pinned `inject_sources_into_l2` signature and caveats
* [docs/design.md](docs/design.md) — module map
* [CHANGELOG.md](CHANGELOG.md)

## Tests

```bash
pytest
```

Command construction is tested with a mocked CLI. A fixture NPZ with the toolkit array names is tested without installing `ngrst`. `tests/test_ngrst_toolkit_integration.py` installs NGRST-Discovery-Toolkit at commit `ac045ff83b64f5ed60aa577caabc37180485c63d` (the `main` commit when this test was added; the package version is 0.2.0 and that commit is not a git tag) and runs the `demo_scene.npz` command above. The integration test needs Python 3.12 and access to that repository. It skips when the pin cannot be fetched. The Roman tests skip the library call when romanisim is absent. A skip is not a mock of the instrument.

## Licence

MIT. See [LICENSE](LICENSE).
