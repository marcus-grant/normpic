"""Integration tests for the photo links in the output folder."""

import json
from pathlib import Path
import shutil

import pytest

from normpic.manager.photo_manager import organize_photos
from normpic.util.hash import content_id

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


class TestWrongLinks:
    """A link that points somewhere else is replaced."""

    def test_moved_photo_folder(self, folders):
        """Links follow a photo folder that moved."""
        source_dir, dest_dir = folders
        names = _names(dest_dir)
        moved = source_dir.rename(source_dir.with_name("moved"))

        organize_photos(moved, dest_dir, "test")

        assert _names(dest_dir) == names
        assert _links(dest_dir) == {
            A_LINK: moved / "a.jpg",
            B_LINK: moved / "b.jpg",
            C_LINK: moved / "c.jpg",
        }

    def test_copied_photo_folder(self, folders, save_photo):
        """Links leave the old folder, also for a photo edited in the copy."""
        source_dir, dest_dir = folders
        copy = source_dir.with_name("copy")
        shutil.copytree(source_dir, copy)
        save_photo(copy / "c.jpg", 2, 500)

        organize_photos(copy, dest_dir, "test")

        assert _links(dest_dir) == {
            A_LINK: copy / "a.jpg",
            B_LINK: copy / "b.jpg",
            C_LINK: copy / "c.jpg",
        }
        for photo_hash, name in _names(dest_dir).items():
            assert content_id((dest_dir / name).read_bytes()) == photo_hash

    def test_photo_file_renamed(self, folders):
        """A link follows a file renamed inside the photo folder."""
        source_dir, dest_dir = folders
        names = _names(dest_dir)
        (source_dir / "a.jpg").rename(source_dir / "z.jpg")

        organize_photos(source_dir, dest_dir, "test")

        assert _names(dest_dir) == names
        assert _links(dest_dir)[A_LINK] == source_dir / "z.jpg"

    def test_link_to_itself_is_replaced(self, folders):
        """A link that points at itself does not stop the run."""
        source_dir, dest_dir = folders
        links = _links(dest_dir)
        (dest_dir / A_LINK).unlink()
        (dest_dir / A_LINK).symlink_to(dest_dir / A_LINK)

        organize_photos(source_dir, dest_dir, "test")

        assert _links(dest_dir) == links

    def test_right_link_is_left_untouched(self, folders):
        """A second run does not make a right link again."""
        source_dir, dest_dir = folders

        def identity() -> dict[str, tuple[int, int]]:
            stats = {name: (dest_dir / name).lstat() for name in _links(dest_dir)}
            return {name: (s.st_ino, s.st_mtime_ns) for name, s in stats.items()}

        before = identity()

        organize_photos(source_dir, dest_dir, "test")

        assert identity() == before


class TestFilenameTaken:
    """Only a link may be replaced; anything else stops the run."""

    @pytest.mark.parametrize("dry_run", [False, True])
    @pytest.mark.parametrize("kind", ["file", "folder"])
    def test_file_in_the_way_stops_the_run(self, folders, kind, dry_run):
        """The error names the entry, and the output folder is unchanged."""
        source_dir, dest_dir = folders
        taken = dest_dir / C_LINK
        taken.unlink()
        if kind == "file":
            taken.write_bytes(b"not a link")
        else:
            taken.mkdir()
        # A link the run would restore if it did not stop first
        (dest_dir / A_LINK).unlink()
        links = _links(dest_dir)
        entries = sorted(p.name for p in dest_dir.iterdir())
        manifest = (dest_dir / "manifest.json").read_bytes()

        with pytest.raises(RuntimeError, match=C_LINK):
            organize_photos(source_dir, dest_dir, "test", dry_run=dry_run)

        assert _links(dest_dir) == links
        assert sorted(p.name for p in dest_dir.iterdir()) == entries
        assert (dest_dir / "manifest.json").read_bytes() == manifest
        if kind == "file":
            assert taken.read_bytes() == b"not a link"


class TestDryRunNames:
    """A dry run shows the filenames that a normal run would keep."""

    def test_dry_run_keeps_published_filenames(self, folders):
        """A photo keeps its counter after its neighbor is deleted."""
        source_dir, dest_dir = folders
        (source_dir / "a.jpg").unlink()

        organize_photos(source_dir, dest_dir, "test", dry_run=True)
        planned = _names(dest_dir, "manifest.dryrun.json")
        organize_photos(source_dir, dest_dir, "test")

        assert planned == _names(dest_dir)
        assert set(planned.values()) == {B_LINK, C_LINK}
