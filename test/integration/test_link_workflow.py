"""Integration tests for the photo links in the output folder."""

import json
from pathlib import Path

import pytest

from normpic.manager.photo_manager import organize_photos

A_LINK = "test-20240101T100001-r5a-0.jpg"
B_LINK = "test-20240101T100001-r5a-1.jpg"
C_LINK = "test-20240101T100002-r5a.jpg"


def _names(folder: Path, filename: str = "manifest.json") -> dict[str, str]:
    """Return {hash: relative_path} from a manifest in a folder."""
    records = json.loads((folder / filename).read_text())["pic"]
    return {r["hash"]: r["relative_path"] for r in records}


def _links(folder: Path) -> dict[str, Path]:
    """Return {name: target as written} for every link in a folder."""
    return {p.name: p.readlink() for p in folder.iterdir() if p.is_symlink()}


@pytest.fixture
def save_photo(create_photo_with_exif):
    """Return a function that writes a photo taken at a given second.

    Photos with different subseconds have different content.
    """

    def _save(path: Path, second: int, subsecond: int = 0) -> Path:
        return create_photo_with_exif(
            path,
            DateTimeOriginal=f"2024:01:01 10:00:{second:02}",
            SubSecTimeOriginal=f"{subsecond:03}",
            Make="Canon",
            Model="EOS R5",
        )

    return _save


@pytest.fixture
def folders(tmp_path: Path, save_photo) -> tuple[Path, Path]:
    """Return a photo folder and an output folder after a first run.

    a.jpg and b.jpg share a second and camera, and c.jpg stands alone.
    """
    source_dir = tmp_path / "source"
    dest_dir = tmp_path / "dest"
    source_dir.mkdir()
    dest_dir.mkdir()
    save_photo(source_dir / "a.jpg", 1, 100)
    save_photo(source_dir / "b.jpg", 1, 200)
    save_photo(source_dir / "c.jpg", 2)
    organize_photos(source_dir, dest_dir, "test")
    return source_dir, dest_dir


class TestMissingLinks:
    """A missing link is created again and changes nothing else."""

    def test_missing_burst_link_is_restored_under_its_name(self, folders):
        """A photo keeps its counter when only its own link is missing."""
        source_dir, dest_dir = folders
        names = _names(dest_dir)
        links = _links(dest_dir)
        assert set(links) == {A_LINK, B_LINK, C_LINK}
        (dest_dir / B_LINK).unlink()

        organize_photos(source_dir, dest_dir, "test")

        assert _names(dest_dir) == names
        assert _links(dest_dir) == links
