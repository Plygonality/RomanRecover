"""Read and write small synthetic image bundles.

Observational FITS, ASDF, and NPZ products are not committed. The synthetic
writer stores a Numpy ``.npz`` plus a JSON metadata sidecar so the array,
mask, and calibration status stay together.

An image array is indexed ``image[y, x]`` = ``image[row, column]``.

Two NPZ layouts are accepted.

* Recover, from ``write_npz_image``: required array ``image``, optional ``mask``.
* Toolkit synthetic scenes, from ``ngrst.demo.write_scene`` and
  ``ngrst.io.load_demo_file`` in NGRST-Discovery-Toolkit 0.2.0
  (main ``ac045ff83b64f5ed60aa577caabc37180485c63d``). Required array ``data``,
  a 2-D real array with at least one finite pixel. Optional ``dq`` and ``err``
  must match that shape when they are present. Optional truth arrays
  ``truth_x``, ``truth_y``, ``truth_amplitude``, ``truth_sigma``, and
  ``truth_class`` are accepted only as that whole group. The loader treats
  this file as a synthetic scene. The NPZ itself has no ``dataset_kind`` field.

Any other combination is an error. Array names are not inferred from shape.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits

from romanrecoverer.errors import DataError
from romanrecoverer.schemas import MODE_SYNTHETIC
from romanrecoverer.wcsutil import wcs_from_header_mapping

LAYOUT_RECOVER_NPZ = "recover_npz"
LAYOUT_NGRST_NPZ = "ngrst_synthetic_npz"
DATASET_KIND_SYNTHETIC_NGRST = "SYNTHETIC_NGRST"
NGRST_SCIENCE_KEY = "data"
NGRST_OPTIONAL_KEYS = frozenset(
    {
        "dq",
        "err",
        "truth_x",
        "truth_y",
        "truth_amplitude",
        "truth_sigma",
        "truth_class",
    }
)
NGRST_TRUTH_KEYS = (
    "truth_x",
    "truth_y",
    "truth_amplitude",
    "truth_sigma",
    "truth_class",
)
NGRST_TRUTH_NUMERIC_KEYS = (
    "truth_x",
    "truth_y",
    "truth_amplitude",
    "truth_sigma",
)


def _metadata_path(path: Path) -> Path:
    return path.with_suffix(".json") if path.suffix == ".npz" else path.with_suffix(path.suffix + ".json")


def write_npz_image(
    path: str | Path,
    image: np.ndarray,
    *,
    mask: np.ndarray | None,
    metadata: dict[str, Any],
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image = np.asarray(image)
    if image.ndim != 2:
        raise DataError(f"Synthetic images must be 2-D, got shape {image.shape}.")
    payload: dict[str, Any] = {"image": image}
    if mask is not None:
        mask_arr = np.asarray(mask)
        if mask_arr.shape != image.shape:
            raise DataError(f"Mask shape {mask_arr.shape} does not match image shape {image.shape}.")
        payload["mask"] = mask_arr.astype(np.uint8)
    np.savez_compressed(path, **payload)
    meta_path = path.with_name(path.stem + ".meta.json")
    meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_image(path: str | Path) -> tuple[np.ndarray, np.ndarray | None, dict[str, Any]]:
    path = Path(path)
    if not path.is_file():
        raise DataError(f"Image not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".npz":
        return _read_npz(path)
    if suffix in {".fits", ".fit", ".fts"}:
        with fits.open(path) as hdul:
            image = np.array(hdul[0].data)
            header = dict(hdul[0].header)
        if image is None or np.asarray(image).ndim != 2:
            raise DataError(f"{path} does not contain a 2-D image in the primary HDU.")
        return (
            np.asarray(image),
            None,
            {
                "layout": "fits_2d",
                "science_key": "PRIMARY",
                "fits_header_cards": {k: _jsonable(v) for k, v in header.items()},
            },
        )
    raise DataError(
        f"Unsupported image type {suffix}. "
        "Use a Recover .npz (array 'image'), a toolkit synthetic .npz (array 'data'), "
        "or a 2-D FITS image."
    )


def _read_npz(path: Path) -> tuple[np.ndarray, np.ndarray | None, dict[str, Any]]:
    with np.load(path) as bundle:
        keys = list(bundle.files)
        keyset = set(keys)
        if "image" in keyset and NGRST_SCIENCE_KEY in keyset:
            raise DataError(
                f"{path} contains both 'image' and 'data'. "
                "Those names belong to different layouts: a Recover NPZ and a toolkit synthetic NPZ. "
                "RomanRecoverer does not choose which array is the science image."
            )
        if "image" in keyset:
            image = np.array(bundle["image"], copy=True)
            mask = np.array(bundle["mask"], copy=True) if "mask" in keyset else None
            toolkit_meta = None
        elif NGRST_SCIENCE_KEY in keyset:
            image, toolkit_meta = _read_ngrst_npz(bundle, path)
            mask = None
        else:
            raise DataError(_unsupported_npz_message(path, keys))
    metadata = _load_image_sidecar(path)
    if toolkit_meta is not None:
        metadata.update(toolkit_meta)
    else:
        metadata.setdefault("layout", LAYOUT_RECOVER_NPZ)
        metadata.setdefault("science_key", "image")
    return image, mask, metadata


def _read_ngrst_npz(bundle: np.lib.npyio.NpzFile, path: Path) -> tuple[np.ndarray, dict[str, Any]]:
    """Read the science array ``data`` using the toolkit loader contract.

    ``dq`` is a toolkit data-quality plane. It is not Recover's ``mask``.
    The truth arrays are not a substitute for the truth CSV.
    """

    keys = set(bundle.files)
    unknown = sorted(keys - {NGRST_SCIENCE_KEY} - NGRST_OPTIONAL_KEYS)
    if unknown:
        supported = ", ".join(["data", *sorted(NGRST_OPTIONAL_KEYS)])
        raise DataError(
            f"{path} has toolkit science array 'data' and unsupported arrays: {', '.join(unknown)}. "
            f"Supported arrays in this layout are: {supported}. "
            "RomanRecoverer does not ignore or reinterpret other names."
        )
    raw = bundle[NGRST_SCIENCE_KEY]
    if not _is_real_numeric(raw.dtype):
        raise DataError(
            f"{path} toolkit science array 'data' must be a real numeric array, got dtype {raw.dtype}."
        )
    data = np.array(raw, dtype=np.float64, copy=True)
    if data.ndim != 2:
        raise DataError(f"{path} toolkit science array 'data' must be 2-D, got shape {data.shape}.")
    if data.size == 0 or not np.isfinite(data).any():
        raise DataError(f"{path} toolkit science array 'data' has no finite pixels.")
    dq_present = "dq" in keys
    if dq_present:
        _require_matching_plane(path, bundle, "dq", data.shape, numeric=True)
    err_present = "err" in keys
    if err_present:
        _require_matching_plane(path, bundle, "err", data.shape, numeric=True)
    _require_truth_group(path, bundle, keys)
    metadata = {
        "layout": LAYOUT_NGRST_NPZ,
        "science_key": NGRST_SCIENCE_KEY,
        "dataset_kind": DATASET_KIND_SYNTHETIC_NGRST,
        "dataset_kind_source": "ngrst.io.load_demo_file",
        "mode": MODE_SYNTHETIC,
        "image_shape": [int(data.shape[0]), int(data.shape[1])],
        "dq_present": dq_present,
        "err_present": err_present,
        "note": (
            "Toolkit synthetic NPZ. The science image is the 'data' array. "
            "dataset_kind SYNTHETIC_NGRST is assigned from ngrst.io.load_demo_file "
            "because this NPZ has no dataset_kind field."
        ),
    }
    return data, metadata


def _require_matching_plane(
    path: Path,
    bundle: np.lib.npyio.NpzFile,
    key: str,
    shape: tuple[int, ...],
    *,
    numeric: bool,
) -> None:
    array = np.asarray(bundle[key])
    if numeric and not (_is_real_numeric(array.dtype) or np.issubdtype(array.dtype, np.bool_)):
        raise DataError(
            f"{path} toolkit array {key!r} must be a real numeric array, got dtype {array.dtype}."
        )
    if array.shape != shape:
        raise DataError(
            f"{path} toolkit array {key!r} has shape {array.shape}, which does not match data shape {shape}."
        )


def _require_truth_group(path: Path, bundle: np.lib.npyio.NpzFile, keys: set[str]) -> None:
    present = [key for key in NGRST_TRUTH_KEYS if key in keys]
    if not present:
        return
    if len(present) != len(NGRST_TRUTH_KEYS):
        raise DataError(
            f"{path} toolkit truth arrays must all be present or all be absent. "
            f"Found {', '.join(present)}. "
            "ngrst.demo.write_scene stores truth_x, truth_y, truth_amplitude, truth_sigma, "
            "and truth_class together."
        )
    lengths: list[int] = []
    for key in NGRST_TRUTH_KEYS:
        array = np.asarray(bundle[key])
        if array.ndim != 1:
            raise DataError(f"{path} toolkit array {key!r} must be 1-D, got shape {array.shape}.")
        if key in NGRST_TRUTH_NUMERIC_KEYS and not _is_real_numeric(array.dtype):
            raise DataError(
                f"{path} toolkit array {key!r} must be a real numeric array, got dtype {array.dtype}."
            )
        lengths.append(int(array.shape[0]))
    if len(set(lengths)) != 1:
        rendered = ", ".join(f"{key}={length}" for key, length in zip(NGRST_TRUTH_KEYS, lengths, strict=True))
        raise DataError(f"{path} toolkit truth arrays have different lengths: {rendered}.")


def _is_real_numeric(dtype: np.dtype) -> bool:
    return bool(np.issubdtype(dtype, np.number) and not np.issubdtype(dtype, np.complexfloating))


def _unsupported_npz_message(path: Path, keys: list[str]) -> str:
    shown = ", ".join(keys) if keys else "(no arrays)"
    return (
        f"{path} is not a supported NPZ layout. Arrays present: {shown}. "
        "Supported layouts are a Recover NPZ with an 'image' array and an optional 'mask', "
        "or a toolkit synthetic NPZ with a 'data' array and optional dq, err, truth_x, truth_y, "
        "truth_amplitude, truth_sigma, and truth_class. "
        "RomanRecoverer does not select a science array by shape or by an unlisted name."
    )


def _load_image_sidecar(path: Path) -> dict[str, Any]:
    meta_path = path.with_name(path.stem + ".meta.json")
    if not meta_path.is_file():
        return {}
    try:
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DataError(f"Image sidecar {meta_path} is not valid JSON: {exc}") from exc
    if not isinstance(metadata, dict):
        raise DataError(f"Image sidecar {meta_path} must contain a JSON object.")
    return metadata


def _jsonable(value: object) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def wcs_from_image_metadata(metadata: dict[str, Any]):
    mapping = metadata.get("wcs")
    if not isinstance(mapping, dict):
        return None
    return wcs_from_header_mapping(mapping)


def annulus_median(
    image: np.ndarray,
    x: float,
    y: float,
    *,
    inner: float,
    outer: float,
) -> float:
    """Median of pixels in an annulus around a center.

    ``x`` is the column and ``y`` is the row, in 0-based pixels. This is a
    catalogue-free background proxy for synthetic images. It is not a
    photutils background model and it is not a Roman sky subtraction.
    """

    if outer <= inner or inner < 0:
        raise DataError("Annulus radii must satisfy 0 <= inner < outer.")
    yy, xx = np.indices(image.shape)
    radius = np.hypot(xx - x, yy - y)
    annulus = (radius >= inner) & (radius <= outer)
    if not np.any(annulus):
        return float("nan")
    return float(np.median(image[annulus]))
