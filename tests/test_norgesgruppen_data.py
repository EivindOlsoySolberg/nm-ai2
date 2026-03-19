"""Unit tests for NorgesGruppen Data competition pipeline utilities."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from build_submission_zip import validate_zip
from ngd.utils import (
    clip_box_to_image,
    image_id_from_path,
    list_image_paths,
    sliding_starts,
    tile_windows,
    xyxy_to_coco,
)

# ---------------------------------------------------------------------------
# sliding_starts
# ---------------------------------------------------------------------------

class TestSlidingStarts:
    def test_smaller_than_tile_returns_zero(self) -> None:
        assert sliding_starts(800, 1280, 0.2) == [0]

    def test_equal_to_tile_returns_zero(self) -> None:
        assert sliding_starts(1280, 1280, 0.2) == [0]

    def test_last_start_always_included(self) -> None:
        starts = sliding_starts(2000, 1280, 0.2)
        last_start = 2000 - 1280
        assert starts[-1] == last_start

    def test_starts_are_sorted_and_unique(self) -> None:
        starts = sliding_starts(3000, 1280, 0.2)
        assert starts == sorted(set(starts))

    def test_starts_are_non_negative(self) -> None:
        for length in [1, 500, 1280, 1281, 2000, 5000]:
            for tile_size in [640, 1280]:
                for overlap in [0.0, 0.2, 0.5]:
                    starts = sliding_starts(length, tile_size, overlap)
                    assert all(s >= 0 for s in starts), f"Negative start for length={length}"

    def test_full_coverage(self) -> None:
        length = 2000
        tile_size = 1280
        overlap = 0.2
        starts = sliding_starts(length, tile_size, overlap)
        # First tile covers [0, tile_size), last tile covers [last_start, length)
        assert starts[0] == 0
        assert starts[-1] + tile_size >= length


# ---------------------------------------------------------------------------
# tile_windows
# ---------------------------------------------------------------------------

class TestTileWindows:
    def test_small_image_returns_one_window(self) -> None:
        windows = tile_windows(800, 600, 1280, 0.2)
        assert windows == [(0, 0, 800, 600)]

    def test_windows_cover_full_image(self) -> None:
        width, height, tile_size = 2000, 1500, 1280
        windows = tile_windows(width, height, tile_size, 0.2)
        # Every pixel must be covered by at least one window
        max_right_edge = max(x2 for _, _, x2, _ in windows)
        max_bottom_edge = max(y2 for _, _, _, y2 in windows)
        assert max_right_edge == width
        assert max_bottom_edge == height

    def test_window_coordinates_in_bounds(self) -> None:
        width, height, tile_size = 2000, 1500, 1280
        windows = tile_windows(width, height, tile_size, 0.2)
        for x0, y0, x1, y1 in windows:
            assert 0 <= x0 < x1 <= width
            assert 0 <= y0 < y1 <= height

    def test_window_count_reasonable(self) -> None:
        windows = tile_windows(2000, 1500, 1280, 0.2)
        assert 1 <= len(windows) <= 20


# ---------------------------------------------------------------------------
# xyxy_to_coco
# ---------------------------------------------------------------------------

class TestXyxyToCoco:
    def test_basic_conversion(self) -> None:
        result = xyxy_to_coco([10.0, 20.0, 110.0, 220.0])
        assert result == [10.0, 20.0, 100.0, 200.0]

    def test_zero_origin(self) -> None:
        result = xyxy_to_coco([0.0, 0.0, 50.0, 80.0])
        assert result == [0.0, 0.0, 50.0, 80.0]

    def test_fractional_values(self) -> None:
        result = xyxy_to_coco([1.5, 2.5, 11.5, 12.5])
        assert result == pytest.approx([1.5, 2.5, 10.0, 10.0])


# ---------------------------------------------------------------------------
# clip_box_to_image
# ---------------------------------------------------------------------------

class TestClipBoxToImage:
    def test_in_bounds_unchanged(self) -> None:
        box = clip_box_to_image([10.0, 20.0, 100.0, 200.0], 500, 400)
        assert box == [10.0, 20.0, 100.0, 200.0]

    def test_clip_to_image_bounds(self) -> None:
        box = clip_box_to_image([-10.0, -5.0, 600.0, 500.0], 500, 400)
        assert box == [0.0, 0.0, 500.0, 400.0]

    def test_zero_area_returns_none(self) -> None:
        assert clip_box_to_image([100.0, 100.0, 100.0, 200.0], 500, 400) is None
        assert clip_box_to_image([100.0, 100.0, 200.0, 100.0], 500, 400) is None

    def test_fully_outside_returns_none(self) -> None:
        assert clip_box_to_image([600.0, 0.0, 700.0, 100.0], 500, 400) is None

    def test_partial_overlap_clipped(self) -> None:
        box = clip_box_to_image([400.0, 300.0, 600.0, 500.0], 500, 400)
        assert box == [400.0, 300.0, 500.0, 400.0]


# ---------------------------------------------------------------------------
# image_id_from_path
# ---------------------------------------------------------------------------

class TestImageIdFromPath:
    def test_standard_format(self) -> None:
        assert image_id_from_path(Path("img_00042.jpg")) == 42

    def test_leading_zeros_stripped(self) -> None:
        assert image_id_from_path(Path("img_00001.jpg")) == 1

    def test_large_id(self) -> None:
        assert image_id_from_path(Path("img_12345.jpg")) == 12345


# ---------------------------------------------------------------------------
# list_image_paths
# ---------------------------------------------------------------------------

class TestListImagePaths:
    def test_filters_non_images(self, tmp_path: Path) -> None:
        (tmp_path / "img_00001.jpg").touch()
        (tmp_path / "img_00002.png").touch()
        (tmp_path / "annotations.json").touch()
        (tmp_path / "readme.txt").touch()
        paths = list_image_paths(tmp_path)
        names = {p.name for p in paths}
        assert names == {"img_00001.jpg", "img_00002.png"}

    def test_returns_sorted(self, tmp_path: Path) -> None:
        for name in ["img_00003.jpg", "img_00001.jpg", "img_00002.jpg"]:
            (tmp_path / name).touch()
        paths = list_image_paths(tmp_path)
        assert [p.name for p in paths] == ["img_00001.jpg", "img_00002.jpg", "img_00003.jpg"]


# ---------------------------------------------------------------------------
# build_submission_zip validation
# ---------------------------------------------------------------------------

class TestBuildSubmissionZipValidation:
    def _make_zip(self, tmp_path: Path, files: dict[str, bytes]) -> Path:
        zip_path = tmp_path / "submission.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data)
        return zip_path

    def test_valid_zip_passes(self, tmp_path: Path) -> None:
        zip_path = self._make_zip(
            tmp_path,
            {
                "run.py": b"# entrypoint",
                "config.json": b"{}",
                "ngd/__init__.py": b"",
                "ngd/submission.py": b"",
                "model.pt": b"\x00" * 100,
            },
        )
        validate_zip(zip_path)  # should not raise

    def test_missing_run_py_fails(self, tmp_path: Path) -> None:
        zip_path = self._make_zip(tmp_path, {"model.pt": b"\x00" * 100})
        with pytest.raises(ValueError, match="run.py not found"):
            validate_zip(zip_path)

    def test_disallowed_file_type_fails(self, tmp_path: Path) -> None:
        zip_path = self._make_zip(
            tmp_path,
            {"run.py": b"", "bad_file.bin": b"\x00" * 10},
        )
        with pytest.raises(ValueError, match="Disallowed file type"):
            validate_zip(zip_path)

    def test_too_many_weight_files_fails(self, tmp_path: Path) -> None:
        zip_path = self._make_zip(
            tmp_path,
            {
                "run.py": b"",
                "model1.pt": b"\x00",
                "model2.pt": b"\x00",
                "model3.pt": b"\x00",
                "model4.pt": b"\x00",
            },
        )
        with pytest.raises(ValueError, match="Weight file count"):
            validate_zip(zip_path)
