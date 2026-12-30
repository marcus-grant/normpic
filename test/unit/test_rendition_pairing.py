"""Unit tests for pairing supplied files with their originals."""

from pathlib import Path

import pytest

from normpic.manager.rendition import PairingError, pair_renditions


@pytest.fixture
def folders(tmp_path: Path) -> tuple[Path, Path]:
    """Return an empty original folder and an empty supplied folder."""
    original_dir = tmp_path / "full"
    supplied_dir = tmp_path / "web"
    original_dir.mkdir()
    supplied_dir.mkdir()
    return original_dir, supplied_dir


def _write(folder: Path, *names: str) -> None:
    """Write a file for each name; pairing reads only the names."""
    for name in names:
        (folder / name).write_bytes(b"photo")


def _problems(folders: tuple[Path, Path]) -> list[str]:
    """Return the problems that pairing the folders reports."""
    with pytest.raises(PairingError) as error:
        pair_renditions(*folders)
    return error.value.problems


def test_files_pair_by_filename_without_extension(folders):
    """Files with one filename pair, whatever their extensions."""
    _write(folders[0], "IMG_1.heic", "IMG_2.jpg")
    _write(folders[1], "IMG_1.jpg", "IMG_2.jpg")

    assert pair_renditions(*folders) == {
        "IMG_1.heic": "IMG_1.jpg",
        "IMG_2.jpg": "IMG_2.jpg",
    }


def test_pairing_is_case_sensitive(folders):
    """A filename in another case belongs to no original."""
    _write(folders[0], "IMG_1.jpg")
    _write(folders[1], "img_1.jpg")

    (problem,) = _problems(folders)

    assert "img_1.jpg" in problem


def test_unsupported_files_are_ignored(folders):
    """Only files with a supported photo extension count."""
    _write(folders[0], "IMG_1.jpg", "IMG_1.cr2")
    _write(folders[1], "IMG_1.JPG", "notes.txt", "manifest.json", "extra.gif")
    (folders[1] / "folder.jpg").mkdir()

    assert pair_renditions(*folders) == {"IMG_1.jpg": "IMG_1.JPG"}


def test_supplied_file_without_original_is_refused(folders):
    """Every supplied file needs an original."""
    _write(folders[0], "IMG_1.jpg")
    _write(folders[1], "IMG_1.jpg", "IMG_2.jpg")

    (problem,) = _problems(folders)

    assert "IMG_2.jpg" in problem


def test_two_supplied_files_with_one_name_are_refused(folders):
    """One original cannot take two supplied files."""
    _write(folders[0], "IMG_1.jpg")
    _write(folders[1], "IMG_1.jpg", "IMG_1.png")

    (problem,) = _problems(folders)

    assert "IMG_1.jpg" in problem
    assert "IMG_1.png" in problem


def test_supplied_file_matching_two_originals_is_refused(folders):
    """A supplied file cannot belong to two originals."""
    _write(folders[0], "IMG_1.jpg", "IMG_1.heic")
    _write(folders[1], "IMG_1.webp")

    (problem,) = _problems(folders)

    for name in ("IMG_1.webp", "IMG_1.jpg", "IMG_1.heic"):
        assert name in problem


def test_error_reports_every_problem(folders):
    """The error names all problem files, not only the first."""
    _write(folders[0], "IMG_1.jpg", "IMG_1.heic")
    _write(folders[1], "IMG_1.jpg", "stray.jpg", "two.jpg", "two.png")

    with pytest.raises(PairingError) as error:
        pair_renditions(*folders)

    for name in ("IMG_1.heic", "stray.jpg", "two.png", str(folders[1])):
        assert name in str(error.value)


def test_more_than_ten_problems_are_counted(folders):
    """The message names ten problems and counts the others."""
    _write(folders[1], *[f"stray_{number:02}.jpg" for number in range(13)])

    with pytest.raises(PairingError) as error:
        pair_renditions(*folders)

    message = str(error.value)
    assert len(error.value.problems) == 13
    assert "stray_09.jpg" in message
    assert "stray_10.jpg" not in message
    assert "3 more" in message


def test_original_without_supplied_file_is_normal(folders):
    """An original may have no supplied file."""
    _write(folders[0], "IMG_1.jpg", "IMG_2.jpg")
    _write(folders[1], "IMG_2.jpg")

    assert pair_renditions(*folders) == {"IMG_2.jpg": "IMG_2.jpg"}


def test_unmatched_twin_originals_are_normal(folders):
    """Originals that differ only by extension are fine without a supplied file."""
    _write(folders[0], "IMG_1.jpg", "IMG_1.heic", "IMG_2.jpg")
    _write(folders[1], "IMG_2.jpg")

    assert pair_renditions(*folders) == {"IMG_2.jpg": "IMG_2.jpg"}
