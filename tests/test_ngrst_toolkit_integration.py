"""Install the pinned NGRST toolkit and run the documented demo_scene path.

The pin is NGRST-Discovery-Toolkit main at the time this test was added:
commit ac045ff83b64f5ed60aa577caabc37180485c63d. That commit records the
ecosystem audit and does not change the NPZ writer. The package version on
that commit is 0.2.0. There is no git tag for 0.2.0.

The scene is the default of ``ngrst.demo.main`` (``python src/make_demo.py``):
``demo_scene.npz`` and ``demo_scene_truth.csv``. The Recover command is the
one in the RomanRecoverer README, with no extra detection flags.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from romanrecoverer.cli import main
from romanrecoverer.image_io import DATASET_KIND_SYNTHETIC_NGRST, LAYOUT_NGRST_NPZ

NGRST_PIN = "ac045ff83b64f5ed60aa577caabc37180485c63d"
NGRST_URL = f"git+https://github.com/Plygonality/NGRST-Discovery-Toolkit.git@{NGRST_PIN}"

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 12),
    reason=f"ngrst 0.2.0 requires Python >= 3.12 (this interpreter is {sys.version.split()[0]}).",
)


def _install_environment(venv: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, env=env)
    pip = venv / "bin" / "pip"
    completed = subprocess.run(
        [str(pip), "install", NGRST_URL],
        capture_output=True,
        text=True,
        env=env,
        timeout=900,
    )
    if completed.returncode != 0:
        tail = ((completed.stderr or "") + "\n" + (completed.stdout or ""))[-2000:]
        lowered = tail.lower()
        fetch_failure = (
            "authentication failed",
            "terminal prompts disabled",
            "could not read from remote",
            "repository not found",
            "403",
            "401",
            "permission denied",
        )
        if any(marker in lowered for marker in fetch_failure):
            pytest.skip(f"ngrst pin {NGRST_PIN} is not fetchable from this environment.\n{tail}")
        pytest.fail(f"pip install of ngrst pin {NGRST_PIN} failed.\n{tail}")
    return env


def test_documented_run_on_toolkit_demo_scene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = _install_environment(tmp_path / "venv")
    py = tmp_path / "venv" / "bin" / "python"
    scene = tmp_path / "demo_scene.npz"
    generated = subprocess.run(
        [
            str(py),
            "-c",
            "import sys; from ngrst.demo import main; main(['--output', sys.argv[1]])",
            str(scene),
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    assert generated.returncode == 0, generated.stderr
    truth = tmp_path / "demo_scene_truth.csv"
    assert scene.is_file()
    assert truth.is_file()
    monkeypatch.setenv("PATH", f"{tmp_path / 'venv' / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}")
    out = tmp_path / "reports" / "pipeline"
    status = main(
        [
            "run",
            "--image",
            str(scene),
            "--truth",
            str(truth),
            "--detector",
            "ngrst-discover",
            "--out",
            str(out),
        ]
    )
    stderr_path = out / "detector" / "stderr.txt"
    stderr = stderr_path.read_text(encoding="utf-8") if stderr_path.is_file() else ""
    assert status == 0, stderr
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["schema_name"] == "romanrecoverer.metrics"
    assert metrics["mode"] == "synthetic_demonstration"
    assert metrics["calibration_status"] == "uncalibrated_amplitude"
    assert metrics["run"]["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
    assert metrics["run"]["image_layout"] == LAYOUT_NGRST_NPZ
    assert metrics["run"]["science_key"] == "data"
    assert metrics["run"]["detector"]["exit_code"] == 0
    assert metrics["run"]["detector"]["input_modified"] is False
    assert "toolkit synthetic NPZ" in metrics["mode_note"]
    assert metrics["photometry"]["status"] == "NOT_APPLICABLE"
    assert metrics["counts"]["n_injected"] > 0
    assert isinstance(metrics["completeness"], float)
    assert 0.0 <= metrics["completeness"] <= 1.0
    assert metrics["eligibility"]["image_shape"] == [1024, 1024]
    command = (out / "detector" / "command.txt").read_text(encoding="utf-8")
    assert str(scene) in command
    assert command.index(str(scene)) < command.index("--processed-dir")
    assert "--threshold-sigma" not in command
    assert (out / "detector" / "processed" / "demo_scene_catalog.csv").is_file()
    assert (out / "detector" / "processed" / "demo_scene_run.json").is_file()
    assert (out / "plots" / "associations.png").is_file()
    assert (out / "report.html").is_file()
