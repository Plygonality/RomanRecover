# RomanRecoverer

Injection-and-recovery benchmarks for Nancy Grace Roman Space Telescope Wide Field Instrument source catalogues.

Given injected sources and a detector catalogue, RomanRecoverer reports which injections were recovered, the positional offsets, and the completeness of that recovery. It does not claim that anomalous sources are discoveries, it does not replace [Roman I-Sim](https://romanisim.readthedocs.io/en/latest/romanisim/image.html), and it does not implement a source detector.

The GitHub repository that holds this code is [Plygonality/RomanRecover](https://github.com/Plygonality/RomanRecover).

The click-by-click steps for the first public Roman files are in [Analysing the first Roman data](#analysing-the-first-roman-data).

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

On this branch that command still does not write `metrics.json` for a toolkit `.npz`. After `ngrst-discover` exits 0, reading the image fails because the array is named `data` rather than `image`, and the process exits 2. The transcript and the command that does finish are in [Analysing the first Roman data](#analysing-the-first-roman-data).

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

* [Analysing the first Roman data](#analysing-the-first-roman-data), in this file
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

## Analysing the first Roman data

This section is the whole procedure. It does not send you to another README for the steps. It was checked against the `main` branch of this repository on 7 Dec 2026. Commands were run on Linux with CPython 3.12.3. The PowerShell forms were not typed on Windows 11. The arguments are the same.

### What is trustworthy today

RomanRecoverer measures whether positions in a truth table were recovered in a detection table. It does not detect sources, it does not open a Roman ASDF, and it does not decide that a source is new.

Trustworthy on the files this branch actually runs, which are the committed demonstration tables and the dimensionless scene from `romanrecoverer synth`:

* The match counts, the completeness fraction, the Wilson interval, and the pixel residuals, for catalogues the program can read, on a shared pixel grid.
* The refusal to call an unmatched detection a false positive unless you set `--assumption truth_complete_synthetic` or pass a baseline catalogue.
* The refusal to report a photometric bias when the numbers are uncalibrated peak amplitudes.
* `romanrecoverer doctor` reporting `SKIPPED_DEPENDENCY` for `romanisim` and `ngrst-discover` when those programs are absent.

Not a result on real Roman data, and not trustworthy as one, until the fixes named below are on `main` and have been re-run:

* Any completeness from `romanrecoverer run --detector ngrst-discover`. On a toolkit `.npz` the detector can exit 0 and this program then exits 2 with no `metrics.json` (audit finding B-01). The specified repair is B2 in `docs/ECOSYSTEM_ARCHITECTURE.md` of [Plygonality/NGRST-Discovery-Toolkit](https://github.com/Plygonality/NGRST-Discovery-Toolkit). It is not on this branch.
* A catalogue produced by current `ngrst-discover` on a Roman `.asdf`, used as if it were a calibrated measurement. The 7 Dec 2026 audit of that package records four defects: a failed `roman_datamodels.open` falls through to a generic ASDF reader (A-03, specified fix A1); a missing DQ plane is replaced with zeros (A-04, specified fix A1); every nonzero DQ bit is masked (A-07, specified fix A2); the Roman `err` array is loaded and then ignored (A-06, specified fix A3). The run record also omits the input hash, product level, filter, and detector (A-05, specified fix A1).
* An `anomaly_score` from that toolkit. It is a within-image rank. It is not a probability that a source is new.
* A `REVIEW_RECOMMENDED` packet from current RomanArtifactLens that was triggered by diagnostic `RAL-MORPH-010` because a segment is one pixel. The audit (C-03) notes that an F062 point source has a published FWHM near half a pixel, so undersampled stars are flagged. The specified change is D1 in that same architecture document. It is not merged.
* A completeness number from the four-Gaussian point scene in the audit (1.0 inside 2 pixels). That scene is not a Roman exposure.
* The press images released on 7 Dec 2026. They are not the archive products.
* An end-to-end `romanisim` injection. This repository has never run one. `docs/roman-adapter.md` says so, and this guide did not install `romanisim`.

`--mode real_data` does not check the archive. A run of the demonstration tables with that flag still prints `completeness=0.875 recovered=7/8`, and `metrics.json` records:

```text
mode real_data
mode_note The caller labelled this run as real data. RomanRecoverer did not verify that the files are Roman observations, and unmatched detections are not discoveries.
calibration_status uncalibrated_amplitude
```

### Use a separate virtual environment for each repository

Install each of the three repositories into its own virtual environment. A joint install of `ngrst` 0.2.0 and `romanartifactlens[roman]` 0.1.0 does not resolve: `ngrst` pins `roman-datamodels==1.1.0` (`pyproject.toml` on toolkit `main`) and the ArtifactLens `roman` extra requires `roman_datamodels>=1.2.0,<1.3`. The 7 Dec 2026 audit recorded pip's `ResolutionImpossible` for that pair (finding D-01). This guide did not repeat the joint install. The pins were re-read.

This repository's default install does not include `roman_datamodels`. The optional extra is `romanisim==0.15.0` and `roman_datamodels>=0.29`. That extra was not installed here. The current release on PyPI, checked 7 Dec 2026, is `roman-datamodels` 1.2.0 (uploaded 15 Oct 2026). The Read the Docs "latest" manual was `roman_datamodels` 1.3.0.dev9, which is not the PyPI release. The 1.2.0 tag exports `open` from `roman_datamodels`. This program's command line does not call it.

Do not install the toolkit and the ArtifactLens Roman extra into the environment you create below.

### What the first files are

Checked on 7 Dec 2026 against the STScI announcements page [Announcements](https://outerspace.stsci.edu/spaces/romaninfo/pages/246974426/Announcements) ("This Week in Roman 20261204", posted 4 Dec 2026) and the Roman User Documentation.

NASA's first-image livestream is 3:30 p.m. EST (12:30 p.m. PST) on Monday 7 Dec 2026, from the AGU meeting. That clock time is 21:30 in Brussels. The announcement says the images post on the NASA site at the same time. Those are press images. They are not the calibrated archive products, and this program cannot turn them into a completeness measurement.

The same announcement says the Roman data archive opens on 8 Dec 2026, with all commissioning data collected to date. A later paragraph on that page says the archive opens at noon EST on 8 Dec. From then on, newly collected data are available once processed. The observatory is still in commissioning. One sentence says science operations will start by 1 January. The community-forum notice on the same page says the formal start of science operations is 1 Jan 2027.

Commissioning exposures were taken to configure and calibrate the observatory. The announcement says some were taken before the observatory was focused, or without fine guiding, or before attitude-control optimisation, so the pointing stability can be poor. The recommended use is familiarisation and pipeline tests. STScI said it will publish a curated list of datasets, with the state of the observatory during each one. Observations that are not on that list are not recommended. The announcements page did not give the URL of that list. Start from the list once it is posted. Do not take the first row a search form returns.

File names and levels are from [WFI Data Levels and Products](https://roman-docs.stsci.edu/data-handbook/wfi-data-levels-and-products) (latest update on that page: 18 Nov 2026). The page says the technical details can still change in early operations.

| Level | Suffix | What it is |
| --- | --- | --- |
| L1 | `_uncal.asdf` (also `_wcs.asdf`, `_gw.asdf`, `_face.asdf`) | Uncalibrated ramps. Science array is 3-D, uint16, in DN, including reference pixels. |
| L2 | `_cal.asdf` | Calibrated rate image. Science array is 4088 by 4088, float32, in DN/sec, one detector per file. |
| L3 | `_coadd.asdf` (association `_asn.json`) | Mosaic in MJy/sr. Non-microlensing skycells are 5000 by 5000. |
| L4 | `_cat.parquet`, `_segm.asdf` | Catalogues and segmentation maps. Imaging catalogue fluxes are in nJy. Not used for Galactic Bulge Time-Domain Survey or spectroscopic-mode catalogues of the same form. |

An L1 or L2 name has the shape `r` + visit id + `_` + exposure id + `_wfiNN` + `_` + filter in lower case + suffix. The handbook's worked example, which is an illustration and not a flight file, is `r0012301008002013005_0005_wfi06_f184_cal.asdf`. `NN` runs from 01 to 18. An L3 example on that page is `r00186_p_v01004007001012_10m6x2y50_f184_coadd.asdf`.

This program reads a `.npz` that contains an array named `image`, or a 2-D FITS image in the primary HDU. It does not read `.asdf`. An official L2 file is ASDF.

### Windows 11, PowerShell

Run these in order. Each command is one line. Run them in the folder the step names.

1. In a browser, open `https://www.python.org/downloads/windows/` and download the Python 3.12 Windows installer. Python 3.11 also satisfies this package (`requires-python` is `>=3.11`). The toolkit needs 3.12, so use 3.12 if you will install that package later on the same machine.
2. Run the installer. On the first screen, tick "Add python.exe to PATH", then choose "Install Now".
3. Open Windows PowerShell from the Start menu. Use a window that does not already have another virtual environment active.
4. Check the launcher.

```powershell
py -3.12 --version
```

Expect a line that starts with `Python 3.12`.

5. If `git` is not available, install Git for Windows from `https://git-scm.com/download/win`, then open a new PowerShell window.
6. Go to the folder where you want the clone. Example: `cd $HOME\src` after `mkdir $HOME\src` if you need the folder.
7. Clone this repository and enter it. `romanrecoverer` commands later in this section are run in this folder, the folder that contains `pyproject.toml`. The MAST script and the ASDF download are run outside the clone. The toolkit and ArtifactLens clones are separate folders.

```powershell
git clone https://github.com/Plygonality/RomanRecover.git
cd RomanRecover
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell refuses to run the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` in that window, then run the activate line again. The prompt shows `(.venv)` after it succeeds.

```powershell
python -m pip install -U pip
python -m pip install -e ".[dev]"
romanrecoverer doctor
```

`python` here is the virtual environment's interpreter, which the activate script put on `PATH`. On this Linux machine the same binary is a symlink to `python3`. Without the environment activated, a bare `python` was not found and `romanrecoverer run` exited 3 with `Could not start detector 'python'`.

### macOS and Linux

In a terminal, from the folder where you want the clone:

```bash
git clone https://github.com/Plygonality/RomanRecover.git
cd RomanRecover
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"
romanrecoverer doctor
```

The rest of the commands below are written for that activated environment. On PowerShell the line is the same; only the activate command differs.

### What `doctor` prints on a fresh install

This is the output from the Linux install above, including `python -m pip install -e ".[dev]"`. Versions other than `romanrecoverer 0.1.0` are whatever pip resolved that day. They are not pins. The two `SKIPPED_DEPENDENCY` lines are the expected result when those packages are not installed.

```text
romanrecoverer 0.1.0
python 3.12.3
  numpy: 2.5.5
  scipy: 1.18.1
  pandas: 3.1.2
  astropy: 8.0.3
  matplotlib: 3.11.2
  photutils: None
romanisim: SKIPPED_DEPENDENCY version=None
  romanisim is not installed (No module named 'romanisim').
ngrst-discover: SKIPPED_DEPENDENCY executable=None
  ngrst-discover is not on PATH and the ngrst package is not installed.
Catalogue-only and synthetic demonstration modes do not need those packages.
```

Exit code 0. Asking for the missing simulator returns exit code 4. The report is on standard output. The last line below is on standard error.

```powershell
romanrecoverer doctor --require romanisim
```

```text
required dependencies missing: romanisim
```

`romanrecoverer doctor --require ngrst` is the same shape, with `required dependencies missing: ngrst`, and the same exit code 4.

### The report this program can write today

The committed tables `examples/points_truth.csv` and `examples/points_catalog.csv` are a software demonstration. They are not a Roman observation and they are not an `ngrst-discover` catalogue. Run this from the repository root, with the virtual environment active:

```powershell
romanrecoverer evaluate --truth examples/points_truth.csv --detections examples/points_catalog.csv --radius-px 2.0 --out reports/points
```

Printed on 7 Dec 2026, exit code 0:

```text
completeness=0.875 recovered=7/8 precision_status=NOT_APPLICABLE photometry_status=NOT_APPLICABLE
wrote reports/points
```

`reports/` is listed in `.gitignore`. The files land under `reports/points/`:

| File | Role |
| --- | --- |
| `metrics.json` | Counts, completeness, intervals, precision status, photometry status, residuals. |
| `matches.csv` | One row per injected source, then one row per unmatched detection. |
| `strata.csv` | Completeness in brightness and crowding bins. Brightness here is the peak amplitude, not a magnitude. |
| `report.html` | The same summary, for a browser. |
| `provenance.json` | Hashes of the input files and the package versions. |
| `manifest.json` | Inputs and outputs of this run. |
| `plots/associations.png` | Which injections matched which detections. |
| `plots/completeness_brightness.png` | Completeness against the amplitude proxy. |
| `plots/completeness_crowding.png` | Completeness against neighbour count. |
| `plots/position_residuals.png` | Pixel offsets of the matches. |

From `metrics.json` on that run: 8 injected, 8 eligible, 7 recovered, 1 unmatched injection, 2 unmatched detections. Completeness `0.875`. Wilson 95% interval `0.5291118177871464` to `0.9775825085499433`. Clopper-Pearson 95% `0.47349032912479344` to `0.9968402764687481`. Bootstrap percentile interval `0.625` to `1.0` (2000 resamples, seed 12345). Median residual `dx = 0.1999999999999993` px, `dy = 0.09999999999999964` px. RMS separation `0.34016802570830357` px. Precision status `NOT_APPLICABLE`. Photometry status `NOT_APPLICABLE`, because `calibration_status` is `uncalibrated_amplitude`. Mode `catalogue_only`. Quote the Wilson interval. The bootstrap sits high because 7 of 8 trials succeeded.

`matches.csv` names the unmatched injection `t08` and the unmatched detections `d08` and `d09`. `x` is the column and `y` is the row, 0-based.

The synthetic scene, still from the repository root:

```powershell
romanrecoverer synth --config examples/controlled_scene.toml --out build/synthetic
```

Printed on 7 Dec 2026, exit code 0:

```text
wrote build/synthetic/image.npz and build/synthetic/truth.csv n_sources=12 seed=7 calibration_status=dimensionless_synthetic
```

`build/` is gitignored. The directory also contains `image.meta.json`, `truth.meta.json`, `scene_config.toml`, and `manifest.json`. The image is 48 by 48. Peak amplitude is dimensionless. It is not an AB magnitude. The array inside the `.npz` is named `image`. `ngrst-discover` will not accept that file: it looks for an array named `data`.

Push that scene through the test double that ships with this repository. The test double is not a detector and not `ngrst-discover`.

```powershell
romanrecoverer run --image build/synthetic/image.npz --truth build/synthetic/truth.csv --detector command --detector-cmd "python examples/detectors/offset_catalogue.py --truth {truth} --output {detections} --min-amplitude 0" --radius-px 2.0 --out reports/pipeline
```

Printed on 7 Dec 2026, exit code 0:

```text
completeness=1.0 recovered=12/12 precision_status=ESTIMATED_UNDER_TRUTH_COMPLETE_ASSUMPTION photometry_status=NOT_APPLICABLE
wrote reports/pipeline
```

`reports/pipeline/detector/command.txt` contains:

```text
python examples/detectors/offset_catalogue.py --truth build/synthetic/truth.csv --output reports/pipeline/detector/detections.csv --min-amplitude 0
```

`reports/pipeline/detector/exit_code.txt` is `0`. `stdout.txt` and `stderr.txt` are empty. `metrics.json` records mode `synthetic_demonstration`, calibration `dimensionless_synthetic`, 12 injected and 12 recovered, precision `ESTIMATED_UNDER_TRUTH_COMPLETE_ASSUMPTION` with value `1.0`, photometry `NOT_APPLICABLE`. The median residual is `dx = 0.04999999999999982` px and `dy = 0.05000000000000071` px. The RMS separation is `0.07071067811865435` px. The test double adds 0.05 px on each axis. The counts also include `n_ambiguous_truth` 4 and `n_blended_rows` 4. Those flags are about this toy scene. They are not a Roman blend measurement. The assumption `truth_complete_synthetic` is true for this generator and is the wrong assumption for a commissioning field.

A second match radius on the demonstration tables, then a comparison. Run from the repository root:

```powershell
romanrecoverer evaluate --truth examples/points_truth.csv --detections examples/points_catalog.csv --radius-px 0.3 --out reports/points-r03
romanrecoverer compare --a reports/points/metrics.json --b reports/points-r03/metrics.json --out reports/compare-radius.json
```

The radius 0.3 run prints `completeness=0.5 recovered=4/8 precision_status=NOT_APPLICABLE photometry_status=NOT_APPLICABLE` and `wrote reports/points-r03`. Four of the seven matches at radius 2.0 have a separation above 0.3 px, which is why the count falls from 7 to 4. `compare` prints:

```text
{
  "completeness_a": 0.875,
  "completeness_b": 0.5,
  "same_seed": false,
  "controlled_comparison": false
}
```

Exit code 0. The file `reports/compare-radius.json` also says seeds are absent, and: "Do not attribute the completeness difference to the detector alone." The difference here is the radius you passed. The tool does not choose a threshold.

### Find a dataset on MAST

Do this after you have read the curated list. On 7 Dec 2026 that list had no URL on the announcements page, and the search API rejected queries. The steps below are the documented form and the script that was actually run.

The Roman archive overview is [The Roman Archive in MAST](https://roman-docs.stsci.edu/data-handbook/accessing-wfi-data/the-roman-archive-in-mast) (latest update on that page: 18 Nov 2026). It names the MAST Mission Search form, `astroquery.mast`, and the MAST REST API. It says the web form can download a zip or a curl script, and that the form caps how much you can take at once.

#### Portal

1. Open `https://mast.stsci.edu/search/ui/#/roman`. That is the address of the "Roman WFI Search" link on the Roman Archive Manual page [Web Search Forms](https://outerspace.stsci.edu/spaces/Roman/pages/428055999/Web+Search+Forms), retrieved 7 Dec 2026.
2. The form fields documented on [Roman WFI Search Components](https://outerspace.stsci.edu/spaces/MASTDOCS/pages/421464543/Roman+WFI+Search+Components) (updated 4 Dec 2026) include Dataset ID, Dataset Category, Data Release, Exposure Time, Exposure Type, Observed Date, Optical Element, Principal Investigator, Program Category, and Program ID. The figure on the Roman archive page also shows Object Name, and buttons labelled "clear form", "search", and "show API query".
3. Paste the dataset identifier from the curated list into Dataset ID. Prefer that over a broad program search. This guide did not retrieve a live `fileSetName`, because search returned HTTP 401, so it does not state that the portal's Dataset ID equals a substring of the filename. The handbook's L1/L2 root name, which it also calls the observation identifier, is the visit id and the exposure id with an `r` prefix. In the handbook's worked example that root is `r0012301008002013005_0005`, and the file continues `_wfi06_f184_cal.asdf`. Use the identifier the curated list prints.
4. Restrict Optical Element and Exposure Type only if the curated list tells you to. Exposure type `WFI_IMAGE` is one of the values in the live column description retrieved below. It was not confirmed by a search that returned rows.
5. Press the search button. This guide did not click it. On 7 Dec 2026 the matching API returned HTTP 401, so the form may ask you to authenticate or may show nothing until the 8 Dec opening.
6. In the results, choose one product whose name ends in `_cal.asdf`. Do not choose `_uncal.asdf` if you wanted a rate image. Download that one file. The browser's save location was not observed here. Write down the full path. A single L2 file is one detector, not the whole focal plane.

The archive manual page of 30 Sep 2026 says some of these forms do not yet contain Roman data, and that pre-launch and commissioning data are access-restricted. That sentence and the 4 Dec announcement (archive opens 8 Dec) were both still on the site on 7 Dec 2026. If the form demands a login, stop. This guide does not create an account and does not store a token.

#### astroquery

`astroquery` is not a dependency of this repository. The stable manual checked on 7 Dec 2026 is astroquery 0.4.12, page `mast_missions.html`. It lists the Roman mission strings as `'roman'`, `'roman_spectra'`, and `'roman_cgi'`. The unreleased "latest" manual (page header `astroquery v0.4.13.dev36`) lists `'roman_wfi'` in place of `'roman'`. Use `'roman'` with 0.4.12. Creating `MastMissions(mission='roman_wfi')` on 0.4.12 also returned a column list of 138 names. Searches were attempted only with `'roman'`.

The toolkit pins `astroquery==0.4.11`. That pin was not the interpreter used here. Do not run this script inside the toolkit environment.

From the RomanRecover environment (or any other environment that is not the toolkit's):

```powershell
python -m pip install "astroquery==0.4.12"
```

Save the following as `fetch_one_l2.py` outside the repository, or anywhere you will not commit it. Then run `python fetch_one_l2.py` with that environment active.

```python
"""List Roman MAST columns and try one L2 search. Does not download.

Checked on 7 Dec 2026 with astroquery 0.4.12. Search returned HTTP 401.
No MAST token is read or written.
"""

import os
import sys

from astroquery.mast import MastMissions


def main() -> int:
    missions = MastMissions(mission="roman")
    print(f"mission={missions.mission}")
    print(f"dataset_kwd={missions.get_dataset_kwd()}")
    columns = missions.get_column_list()
    print(f"n_columns={len(columns)}")
    wanted = (
        "fileSetName",
        "productLevel",
        "dataset_category",
        "optical_element",
        "exposure_type",
        "program_category",
    )
    names = {str(row["name"]) for row in columns}
    missing = [name for name in wanted if name not in names]
    if missing:
        print("missing columns:", ", ".join(missing))
        return 2
    dataset_id = os.environ.get("ROMAN_DATASET_ID", "").strip()
    if not dataset_id:
        print("ROMAN_DATASET_ID is unset. Not querying a named dataset and not downloading.")
    try:
        table = missions.query_criteria(
            productLevel="2",
            exposure_type="WFI_IMAGE",
            dataset_category="detector",
            limit=5,
            select_cols=[
                "fileSetName",
                "productLevel",
                "optical_element",
                "exposure_type",
                "program_category",
                "dataset_category",
            ],
        )
    except Exception as exc:
        print(f"query_criteria failed: {type(exc).__name__}: {exc}")
        print("No product list was requested and nothing was downloaded.")
        return 1
    print(f"n_rows={len(table)}")
    if len(table) == 0:
        print("The query returned no rows. Nothing was downloaded.")
        return 0
    table.pprint(max_width=-1)
    print("Rows are not a curated list. Nothing was downloaded.")
    if not dataset_id:
        return 0
    print(f"ROMAN_DATASET_ID is set ({dataset_id}). This copy does not call download_products.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

`productLevel` value `"2"`, `exposure_type` value `"WFI_IMAGE"`, and `dataset_category` value `"detector"` are the words in the column descriptions returned by `get_column_list()` on 7 Dec 2026. The description of `productLevel` says `2` means a calibrated detector rate image. No search returned rows, so those filters are not confirmed.

Output of `python fetch_one_l2.py` on 7 Dec 2026, exit code 1:

```text
mission=roman
dataset_kwd=fileSetName
n_columns=138
ROMAN_DATASET_ID is unset. Not querying a named dataset and not downloading.
query_criteria failed: HTTPError: 401 Client Error: Unauthorized for url: https://mast.stsci.edu/search/roman/api/v0.1/search
No product list was requested and nothing was downloaded.
```

`download_products` was not called. The astroquery 0.4.12 manual shows HST files landing at `mastDownload/hst/<dataset>/<filename>`. The Roman subdirectory was not observed. After the archive accepts a query, take a `fileSetName` from the curated list, print the product rows, and only then call `download_products` on that id. Do not download the five-row sample the script would print.

The manual also says `pass_id` is the alias for the Roman `pass` column, because `pass` is a Python keyword. This script does not filter on it.

### Download one L2-shaped file and run this program on it

A commissioning `_cal.asdf` was not available on 7 Dec 2026. The public file that was available is a Roman Research Nexus simulation, not an observatory exposure and not a commissioning product. The audit opened it as an `ImageModel` with detector `WFI01`, filter `F106`, and origin `STSCI/SOC`. This guide downloaded it and did not open it with `roman_datamodels`.

URL:

```text
https://stpubdata.s3.amazonaws.com/roman/nexus/soc_simulations/tutorial_data/roman-2026.2/r0003201001001001004_0001_wfi01_f106_cal.asdf
```

On Linux, from a directory that is not the git clone (the file is about 205 MB):

```bash
curl -fsSL -o r0003201001001001004_0001_wfi01_f106_cal.asdf "https://stpubdata.s3.amazonaws.com/roman/nexus/soc_simulations/tutorial_data/roman-2026.2/r0003201001001001004_0001_wfi01_f106_cal.asdf"
```

That command returned HTTP 200. The file is 204,787,760 bytes. SHA-256 `c59d9c060e40dc20933b6e863e48e8b72edc88b94cc0f59e9163dd36f4fb77fa`. The same size and hash are recorded in the 7 Dec 2026 audit. The Windows equivalent is `Invoke-WebRequest` with that URI and `-OutFile` set to the same filename. `Invoke-WebRequest` was not run here.

`*.asdf` is gitignored. Do not commit the file.

Run, from the repository root, with the path to the file you downloaded. The truth and detection tables are the demonstration CSVs. They have no relation to this image. The command fails before it writes a report, which is the point of the run: the L2 file is not an input this program can score.

```powershell
romanrecoverer evaluate --truth examples/points_truth.csv --detections examples/points_catalog.csv --image C:\path\to\r0003201001001001004_0001_wfi01_f106_cal.asdf --radius-px 2.0 --out reports/tutorial-eval
```

Printed on 7 Dec 2026, exit code 2. Standard error:

```text
romanrecoverer: Unsupported image type .asdf. Use .npz or a 2-D FITS image.
```

`reports/tutorial-eval` was not created. There is no `metrics.json`.

The same suffix check is what a commissioning `_cal.asdf` will hit. The handbook example name was not downloaded. A zero-byte file with that name produces the same sentence. The tutorial file is the one that was hashed.

`romanrecoverer run` on that ASDF, with the test-double `--detector-cmd`, also exits 2 with the same sentence. In that case `reports/<out>/detector/` can already contain `detections.csv` and `exit_code.txt`, because the detector is started before the image is read for plotting. `metrics.json` is still absent. That order is why a successful `ngrst-discover` followed by this program can leave detector files and no completeness. This guide did not install `ngrst-discover`, so that full sequence was not repeated. What was repeated is the read that causes the exit. A `.npz` that contains `data` and not `image` produces, on standard error, exit code 2:

```text
romanrecoverer: <path> has no 'image' array.
```

No output directory is created when the failure happens inside `evaluate` before `write_products`.

There is no command on this branch that injects sources into an L2 file. The romanisim adapter is a library call, pinned to romanisim 0.15.0, and it is not wired to `evaluate`, `synth`, `run`, `doctor`, or `compare`. `doctor --require romanisim` exits 4 until that extra is installed. Installing it would not, by itself, analyse the file you downloaded.

### How the three programs fit together

Three separate installs. Three separate questions.

| Program | Command | Question it answers | It does not |
| --- | --- | --- | --- |
| NGRST-Discovery-Toolkit (`ngrst` 0.2.0) | `ngrst-discover` | Which segments are in this one image, and how unusual each one is inside that image | Completeness. Whether a source is new. |
| RomanRecover (`romanrecoverer` 0.1.0) | `romanrecoverer` | Which injected positions were recovered | Detection. Opening an ASDF. |
| RomanArtifactLens (`romanartifactlens` 0.1.0) | `romanartifactlens` | What DQ, morphology, and uncertainty evidence sits on one candidate | A probability that the candidate is an artefact. A completeness. |

Clone the other two only into their own environments. Toolkit, Python 3.12:

```powershell
git clone https://github.com/Plygonality/NGRST-Discovery-Toolkit.git
cd NGRST-Discovery-Toolkit
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

ArtifactLens, a different folder and a different `.venv`. The `roman` extra is what reads an ASDF. Do not activate the toolkit environment first.

```powershell
git clone https://github.com/Plygonality/RomanArtifactLens.git
cd RomanArtifactLens
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pip install -e ".[roman]"
```

On macOS or Linux, use `python3 -m venv .venv` and `source .venv/bin/activate` in each clone. The install lines do not change.

Handoff that works today, once `ngrst-discover` is on `PATH` and you already have a truth table on the same pixel grid. Commissioning data do not include that truth table. The command is the one this repository's adapter builds when `--help` shows a positional `input`, `--processed-dir`, and `--candidate-dir`. Those three are the flags in `ngrst` 0.2.0 `src/ngrst/cli.py` on `main`. This guide did not execute `ngrst-discover`.

```powershell
ngrst-discover C:\data\scene.npz --processed-dir C:\data\out\processed --candidate-dir C:\data\out\candidates
```

For an `.asdf` the positional argument is the `.asdf` path. The same defects A-03, A-04, A-06, and A-07 apply. The process writes:

* `C:\data\out\processed\<stem>_catalog.csv`
* `C:\data\out\processed\<stem>_run.json`
* candidate PNGs under `C:\data\out\candidates\<stem>\`

`<stem>` is the filename without the extension. Then, in the RomanRecover environment, omit `--image`:

```powershell
romanrecoverer evaluate --truth C:\data\truth.csv --detections C:\data\out\processed\scene_catalog.csv --radius-px 2.0 --image-shape 128 128 --assumption truth_complete_synthetic --out reports\from-toolkit
```

`--assumption truth_complete_synthetic` is valid only when the truth table really is the complete set of sources. For a commissioning exposure use `--assumption populated_background`, or leave the assumption unset. Unmatched detections are then not called false positives. `--image-shape` is `NY NX` (rows, then columns). Omit it if you do not know the shape. Do not pass the `.asdf` or the toolkit `.npz` as `--image`.

The 7 Dec 2026 audit ran that evaluate handoff, without `--image`, on the toolkit point scene (128 by 128, four bright Gaussians, `--radius-px 2`, `--assumption truth_complete_synthetic`). It recorded 4 recovered out of 4, completeness 1.0, RMS separation 0.041 px, precision `ESTIMATED_UNDER_TRUTH_COMPLETE_ASSUMPTION`, photometry `NOT_APPLICABLE`. This guide did not repeat that run. The number is not a Roman completeness.

Handoff that fails today. In the RomanRecover environment, with `ngrst-discover` installed and on `PATH`:

```powershell
romanrecoverer run --image C:\data\scene.npz --truth C:\data\truth.csv --detector ngrst-discover --radius-px 2.0 --out reports\ngrst-run
```

Audit finding B-01: `ngrst-discover` exits 0 and writes the catalogue, the run record, and the candidate directory under `reports\ngrst-run\detector\`. This program then raises `DataError` because the `.npz` has no `image` array, exits 2, and does not write `metrics.json`. The matching result is discarded. Without `ngrst-discover` on `PATH` the same command exits 4 before any detector runs. That second case was run here, on `build/synthetic/image.npz`:

```text
romanrecoverer: ngrst-discover is not on PATH and the ngrst package is not installed.
```

Exit code 4.

`romanrecoverer synth` output is the wrong file to give `ngrst-discover`. The toolkit's own scene is the wrong file to give `romanartifactlens inspect`. The audit ran `romanartifactlens inspect` on the toolkit `point_scene.npz` and got exit code 2, `Synthetic NPZ is missing 'declaration'`. This guide did not install ArtifactLens and did not repeat that command. The reader in `RomanArtifactLens` accepts an NPZ only when `declaration` is `SYNTHETIC_TEST`.

Handoff that is the supported ArtifactLens path, in the ArtifactLens environment, after the `roman` extra is installed. Point it at the Roman ASDF and at a catalogue, not at a toolkit `.npz`. This guide did not run it.

```powershell
romanartifactlens inspect C:\data\r0003201001001001004_0001_wfi01_f106_cal.asdf
romanartifactlens analyze C:\data\r0003201001001001004_0001_wfi01_f106_cal.asdf --catalog C:\data\out\processed\scene_catalog.csv --out C:\data\evidence
```

`inspect` prints a JSON summary and does not print the science array. `analyze` writes `C:\data\evidence\index.html`. On current ArtifactLens, a one-pixel segment sets `RAL-MORPH-010` and the packet status becomes `REVIEW_RECOMMENDED`. Treat that as the known heuristic, not as an artefact classification. The audit's tutorial-file test passed under `roman_datamodels` 1.2.0. This guide did not repeat it.

There is no file that all three programs open. Recover stores `image`. The toolkit stores `data`. ArtifactLens requires `declaration = SYNTHETIC_TEST` on an NPZ, and otherwise wants the ASDF.

### Commands that will change when the specified fixes merge

No open pull request was listed on `Plygonality/RomanRecover`, `Plygonality/NGRST-Discovery-Toolkit`, or `Plygonality/RomanArtifactLens` when those lists were read on 7 Dec 2026. The fix ids below are the ones in toolkit `docs/ECOSYSTEM_ARCHITECTURE.md` section 8. They are a specification, not the code on `main`.

| Id | What changes for the commands above |
| --- | --- |
| A1 | `ngrst-discover` stops falling back to a generic ASDF reader, stops replacing a missing DQ plane with zeros, and records hash, level, filter, and detector. The positional command and `--processed-dir` / `--candidate-dir` stay. Re-read `ngrst-discover --help` after it merges before changing the line this program builds. |
| A2 | A DQ policy flag, default excluding `DO_NOT_USE` only. `romanrecoverer run` does not forward extra flags until B3. Passing the new flag requires `--detector-cmd` until then. |
| A3 | SNR is no longer background RMS presented as the Roman `err` propagation. Photometry in this program stays `NOT_APPLICABLE` until both tables share a calibrated quantity and unit. |
| A4 | No detections write an empty catalogue and exit 0, so this program can report completeness 0 instead of `DETECTOR_FAILED`. |
| B2 | `romanrecoverer run --detector ngrst-discover` writes `metrics.json` even when the image has no `image` array. The exit 2 transcript in this section will be wrong after that merge. `evaluate --image file.asdf` is a different refusal (`read_image`) and is not what B2 specifies. |
| B3 | This program forwards the detection flags `ngrst-discover --help` already lists, and the romanisim imaging names include `F213`. Not on this branch. An optical element `F213` is refused by the pinned 0.15.0 list today. That path was not executed, because romanisim is not installed. |
| D1 | `RAL-MORPH-010` stops forcing review from a one-pixel segment on a Roman datamodel. Until then, do not treat a review list of compact sources as an artefact list. |

The architecture document also proposes later files named `<stem>_candidates.ecsv` and `<stem>_provenance.json`. They are not written by `ngrst` 0.2.0. This program still looks for `<stem>_catalog.csv`.

### Known limitations with commissioning data

* Press images from 7 Dec 2026 are not L2 files and are not inputs to these commands.
* The archive opening and the curated list are the gate. Data taken before focus, without fine guiding, or before attitude control was optimised are in the archive and are not recommended.
* Commissioning continues after 8 Dec 2026. The announcement says detailed help with these data may be limited. Science operations are not the same thing as the archive opening.
* One L2 file is one detector, 4088 by 4088, in DN/sec. Eighteen files make one exposure. This program never sees that structure, because it never opens the ASDF.
* A commissioning exposure has no injection truth. Completeness is undefined until you supply a truth table you actually believe. `--assumption truth_complete_synthetic` on a star field labels real unmatched sources as false positives.
* L2 data-quality bits are not interpreted here. The toolkit's current mask drops every nonzero bit, which the Roman DQ documentation does not recommend. That is A-07, still open.
* Prompt products are not a uniform reprocessing. The data-releases page says prompt products use the calibrations available at the time, and that data-release products come later.
* The demonstration completeness 0.875, the synthetic completeness 1.0, and the audit's point-scene completeness 1.0 are properties of those tables. They are not a forecast of commissioning or of survey performance.
* `romanisim` 0.15.0 L2 injection, if you later install it, does not add cosmic rays, nonlinearity, or persistence. This repository does not run that injection from the command line.
* Pixel positions have to already share a grid. This program refuses sky-frame matching and tells you to convert first. Two exposures are not compared by array index.

### What this guide did not verify

* Windows 11 and PowerShell. The runs were Linux, CPython 3.12.3.
* A click through the MAST form. The form URL and the field names were read from the STScI pages cited above.
* A successful MAST search or a call to `download_products`. The search returned HTTP 401. The `productLevel="2"` filter was not checked against returned rows.
* `astroquery` 0.4.11, the toolkit pin.
* The URL of the curated dataset list. It was not on the announcements page.
* `ngrst-discover` itself. The exit 4 transcript is from this machine. The exit 2 after a successful detector is the audit's B-01, plus the `read_image` error re-run here on a `data`-key `.npz` and on the tutorial ASDF.
* RomanArtifactLens, including `inspect` and `analyze`. The exit 2 on a toolkit NPZ is the audit's C-02.
* `romanisim` 0.15.0 and `roman_datamodels.open` on the tutorial file. The file's size and SHA-256 were checked. The bytes were not opened.
* A joint pip install of the toolkit and ArtifactLens. The conflict is the two pins, which were re-read, and the audit's resolver error.
* Any change in the in-progress fixes. They were not on `main`, and no open pull request for them was listed.

## Licence

MIT. See [LICENSE](LICENSE).
