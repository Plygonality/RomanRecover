"""Toolkit NPZ layout: explicit keys from ngrst.io.load_demo_file and ngrst.demo.write_scene."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pytest

from romanrecoverer.cli import main
from romanrecoverer.errors import DataError
from romanrecoverer.image_io import (
    DATASET_KIND_SYNTHETIC_NGRST,
    LAYOUT_NGRST_NPZ,
    LAYOUT_RECOVER_NPZ,
    read_image,
)
from test_ngrst_adapter import MOCK_NGRST


def _write_toolkit_npz(path: Path, *, shape: tuple[int, int] = (32, 32), **extra: np.ndarray) -> None:
    """Fixture in the writer layout: data, dq, and the five truth arrays."""

    height, width = shape
    data = np.full(shape, 1000.0, dtype=np.float64)
    data[0, 0] = np.nan
    data[4, 3] = 1400.0
    dq = np.zeros(shape, dtype=np.uint32)
    dq[1, 1] = np.uint32(1)
    payload: dict[str, np.ndarray] = {
        "data": data,
        "dq": dq,
        "truth_x": np.array([3.5, 20.0], dtype=np.float64),
        "truth_y": np.array([4.5, 20.0], dtype=np.float64),
        "truth_amplitude": np.array([400.0, 220.0], dtype=np.float64),
        "truth_sigma": np.array([1.0, 0.9], dtype=np.float64),
        "truth_class": np.array(["star", "star"], dtype="U16"),
    }
    payload.update(extra)
    np.savez_compressed(path, **payload)


def _truth_csv(path: Path) -> None:
    path.write_text(
        "x,y,amplitude,sigma,class\n"
        "3.5,4.5,400,1.0,star\n"
        "20,20,220,0.9,star\n",
        encoding="utf-8",
    )


def _install_mock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "ngrst-discover"
    script.write_text(MOCK_NGRST, encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.setenv("COLUMNS", "160")


def test_writer_layout_reads_data_and_labels_synthetic(tmp_path: Path) -> None:
    path = tmp_path / "point_scene.npz"
    _write_toolkit_npz(path)
    image, mask, metadata = read_image(path)
    assert image.shape == (32, 32)
    assert image.dtype == np.float64
    assert np.isnan(image[0, 0])
    assert image[4, 3] == pytest.approx(1400.0)
    assert mask is None
    assert metadata["layout"] == LAYOUT_NGRST_NPZ
    assert metadata["science_key"] == "data"
    assert metadata["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
    assert metadata["dataset_kind_source"] == "ngrst.io.load_demo_file"
    assert metadata["mode"] == "synthetic_demonstration"
    assert metadata["dq_present"] is True
    assert metadata["err_present"] is False
    assert metadata["image_shape"] == [32, 32]


def test_reader_accepts_data_alone_and_optional_err(tmp_path: Path) -> None:
    data_only = tmp_path / "data_only.npz"
    np.savez_compressed(data_only, data=np.ones((4, 5), dtype=np.float32))
    image, mask, metadata = read_image(data_only)
    assert image.shape == (4, 5)
    assert image.dtype == np.float64
    assert mask is None
    assert metadata["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
    assert metadata["err_present"] is False

    with_err = tmp_path / "with_err.npz"
    np.savez_compressed(
        with_err,
        data=np.ones((4, 5)),
        err=np.full((4, 5), 0.5),
    )
    _, _, err_meta = read_image(with_err)
    assert err_meta["err_present"] is True
    assert err_meta["dq_present"] is False


def test_image_sidecar_cannot_relabel_a_toolkit_npz(tmp_path: Path) -> None:
    path = tmp_path / "scene.npz"
    _write_toolkit_npz(path)
    path.with_name("scene.meta.json").write_text(
        json.dumps({"mode": "real_data", "dataset_kind": "ROMAN_OBSERVATION"}),
        encoding="utf-8",
    )
    _, _, metadata = read_image(path)
    assert metadata["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
    assert metadata["mode"] == "synthetic_demonstration"
    assert metadata["layout"] == LAYOUT_NGRST_NPZ


def test_recover_npz_is_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "image.npz"
    np.savez_compressed(path, image=np.arange(12, dtype=np.float64).reshape(3, 4), mask=np.zeros((3, 4), dtype=np.uint8))
    image, mask, metadata = read_image(path)
    assert image.shape == (3, 4)
    assert mask is not None and mask.shape == (3, 4)
    assert metadata["layout"] == LAYOUT_RECOVER_NPZ
    assert metadata["science_key"] == "image"
    assert "dataset_kind" not in metadata


def test_unsupported_layouts_name_the_arrays(tmp_path: Path) -> None:
    missing = tmp_path / "pixels.npz"
    np.savez_compressed(missing, pixels=np.ones((2, 2)))
    with pytest.raises(DataError, match="not a supported NPZ layout") as caught:
        read_image(missing)
    message = str(caught.value)
    assert "pixels" in message
    assert "'image'" in message
    assert "'data'" in message
    assert "has no 'image' array" not in message

    both = tmp_path / "both.npz"
    np.savez_compressed(both, image=np.ones((2, 2)), data=np.ones((2, 2)))
    with pytest.raises(DataError, match="does not choose") as caught:
        read_image(both)
    assert "image" in str(caught.value) and "data" in str(caught.value)

    aliased = tmp_path / "error_key.npz"
    np.savez_compressed(aliased, data=np.ones((2, 2)), error=np.ones((2, 2)))
    with pytest.raises(DataError, match="unsupported arrays: error") as caught:
        read_image(aliased)
    assert "does not ignore" in str(caught.value)

    partial = tmp_path / "partial_truth.npz"
    np.savez_compressed(partial, data=np.ones((2, 2)), truth_x=np.array([1.0]))
    with pytest.raises(DataError, match="all be present or all be absent") as caught:
        read_image(partial)
    assert "truth_x" in str(caught.value)

    bad_dq = tmp_path / "bad_dq.npz"
    np.savez_compressed(bad_dq, data=np.ones((2, 2)), dq=np.zeros((3, 3), dtype=np.uint32))
    with pytest.raises(DataError, match="dq") as caught:
        read_image(bad_dq)
    assert "does not match data shape" in str(caught.value)

    flat = tmp_path / "flat.npz"
    np.savez_compressed(flat, data=np.ones((4,)))
    with pytest.raises(DataError, match="must be 2-D"):
        read_image(flat)

    empty = tmp_path / "empty_science.npz"
    np.savez_compressed(empty, data=np.full((2, 2), np.nan))
    with pytest.raises(DataError, match="no finite pixels"):
        read_image(empty)

    bad_err = tmp_path / "bad_err.npz"
    np.savez_compressed(bad_err, data=np.ones((2, 2)), err=np.ones((2, 3)))
    with pytest.raises(DataError, match="'err'") as caught:
        read_image(bad_err)
    assert "does not match data shape" in str(caught.value)


def test_run_emits_synthetic_metrics_for_fixture_npz(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_mock(tmp_path, monkeypatch)
    image = tmp_path / "point_scene.npz"
    truth = tmp_path / "point_scene_truth.csv"
    _write_toolkit_npz(image)
    _truth_csv(truth)
    out = tmp_path / "reports"
    status = main(
        [
            "run",
            "--image",
            str(image),
            "--truth",
            str(truth),
            "--detector",
            "ngrst-discover",
            "--out",
            str(out),
            "--radius-px",
            "2",
        ]
    )
    assert status == 0
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["mode"] == "synthetic_demonstration"
    assert metrics["calibration_status"] == "uncalibrated_amplitude"
    assert metrics["run"]["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
    assert metrics["run"]["dataset_kind_source"] == "ngrst.io.load_demo_file"
    assert metrics["run"]["image_layout"] == LAYOUT_NGRST_NPZ
    assert metrics["run"]["science_key"] == "data"
    assert metrics["run"]["detector"]["exit_code"] == 0
    assert metrics["run"]["detector"]["input_modified"] is False
    assert "toolkit synthetic NPZ" in metrics["mode_note"]
    assert "SYNTHETIC_NGRST" in metrics["mode_note"]
    assert metrics["counts"]["n_injected"] == 2
    assert metrics["counts"]["n_eligible"] == 2
    assert metrics["counts"]["n_recovered"] == 1
    assert metrics["completeness"] == pytest.approx(0.5)
    assert metrics["eligibility"]["image_shape"] == [32, 32]
    assert metrics["photometry"]["status"] == "NOT_APPLICABLE"
    assert metrics["adapters"]["truth"] == "ngrst_truth"
    assert metrics["adapters"]["detection"] == "ngrst_detection"
    assert (out / "plots" / "associations.png").is_file()
    assert (out / "detector" / "processed" / "point_scene_catalog.csv").is_file()
    command = (out / "detector" / "command.txt").read_text(encoding="utf-8")
    assert command.index(str(image)) < command.index("--processed-dir")


def test_run_rejects_unsupported_npz_after_detector_exit_0(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _install_mock(tmp_path, monkeypatch)
    image = tmp_path / "scene.npz"
    np.savez_compressed(image, science=np.ones((8, 8)))
    truth = tmp_path / "truth.csv"
    _truth_csv(truth)
    out = tmp_path / "reports"
    status = main(
        [
            "run",
            "--image",
            str(image),
            "--truth",
            str(truth),
            "--detector",
            "ngrst-discover",
            "--out",
            str(out),
        ]
    )
    assert status == 2
    error = capsys.readouterr().err
    assert "not a supported NPZ layout" in error
    assert "science" in error
    assert "has no 'image' array" not in error
    assert (out / "detector" / "processed" / "scene_catalog.csv").is_file()
    assert not (out / "metrics.json").exists()


def test_evaluate_labels_toolkit_npz_synthetic(tmp_path: Path) -> None:
    image = tmp_path / "scene.npz"
    truth = tmp_path / "truth.csv"
    detections = tmp_path / "detections.csv"
    _write_toolkit_npz(image)
    _truth_csv(truth)
    detections.write_text(
        "label,x_centroid,y_centroid,snr,anomaly_score\n4,3.5,4.5,9,\n",
        encoding="utf-8",
    )
    out = tmp_path / "eval"
    assert (
        main(
            [
                "evaluate",
                "--truth",
                str(truth),
                "--detections",
                str(detections),
                "--image",
                str(image),
                "--radius-px",
                "2",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["mode"] == "synthetic_demonstration"
    assert metrics["run"]["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
    assert metrics["completeness"] == pytest.approx(0.5)


def test_caller_mode_is_kept_when_set(tmp_path: Path) -> None:
    image = tmp_path / "scene.npz"
    truth = tmp_path / "truth.csv"
    detections = tmp_path / "detections.csv"
    _write_toolkit_npz(image)
    _truth_csv(truth)
    detections.write_text("label,x_centroid,y_centroid\n1,3.5,4.5\n", encoding="utf-8")
    out = tmp_path / "eval"
    assert (
        main(
            [
                "evaluate",
                "--truth",
                str(truth),
                "--detections",
                str(detections),
                "--image",
                str(image),
                "--radius-px",
                "2",
                "--mode",
                "catalogue_only",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    metrics = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["mode"] == "catalogue_only"
    assert metrics["run"]["dataset_kind"] == DATASET_KIND_SYNTHETIC_NGRST
