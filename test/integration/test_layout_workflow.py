"""Integration tests for the layout of the output folder."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from normpic.manager.photo_manager import organize_photos
from normpic.model.manifest import Manifest
from normpic.model.pic import Pic
from normpic.serializer.manifest import ManifestSerializer
from normpic.util.hash import content_id


def _snapshot(folder: Path) -> dict[str, object]:
    """Return every entry below folder with its link target or content."""
    entries: dict[str, object] = {}
    for path in sorted(folder.rglob("*")):
        name = str(path.relative_to(folder))
        if path.is_symlink():
            entries[name] = str(path.readlink())
        elif path.is_file():
            entries[name] = path.read_bytes()
        else:
            entries[name] = None
    return entries


def _fill(folder: Path, create_photo_with_exif) -> list[Path]:
    """Write two photos into folder and return them."""
    folder.mkdir(parents=True)
    return [
        create_photo_with_exif(
            folder / f"{name}.jpg",
            DateTimeOriginal=f"2024:01:01 10:00:0{second}",
            Make="Canon",
            Model="EOS R5",
        )
        for second, name in enumerate(("a", "b"))
    ]


@pytest.fixture
def source_dir(tmp_path: Path, create_photo_with_exif) -> Path:
    """Return a photo folder with two photos."""
    folder = tmp_path / "source"
    _fill(folder, create_photo_with_exif)
    return folder


def test_links_and_manifest_are_in_original(source_dir: Path, tmp_path: Path):
    """The output folder holds original/ and nothing else."""
    collection_dir = tmp_path / "collection"
    collection_dir.mkdir()

    manifest = organize_photos(source_dir, collection_dir, "test")

    assert [p.name for p in collection_dir.iterdir()] == ["original"]
    original_dir = collection_dir / "original"
    names = {pic.relative_path for pic in manifest.pic}
    assert {p.name for p in original_dir.iterdir()} == names | {"manifest.json"}
    assert all((original_dir / name).is_symlink() for name in names)


def test_dry_run_manifest_is_in_original(source_dir: Path, tmp_path: Path):
    """A dry run writes only original/manifest.dryrun.json."""
    collection_dir = tmp_path / "collection"
    collection_dir.mkdir()

    organize_photos(source_dir, collection_dir, "test", dry_run=True)

    assert list(_snapshot(collection_dir)) == [
        "original",
        "original/manifest.dryrun.json",
    ]


def test_existing_original_folder_keeps_names_and_links(
    source_dir: Path, tmp_path: Path
):
    """An original/ folder made earlier is read as the earlier output."""
    collection_dir = tmp_path / "collection"
    original_dir = collection_dir / "original"
    original_dir.mkdir(parents=True)
    pics = []
    for photo in sorted(source_dir.iterdir()):
        stat = photo.stat()
        modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        pics.append(
            Pic(
                hash=content_id(photo.read_bytes()),
                size_bytes=stat.st_size,
                mtime=modified.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                relative_path=f"published-{photo.name}",
            )
        )
        (original_dir / f"published-{photo.name}").symlink_to(photo)
    earlier = Manifest(
        version="0.1.0",
        collection_name="test",
        generated_at=datetime.now(tz=timezone.utc),
        pic=pics,
    )
    (original_dir / "manifest.json").write_text(
        ManifestSerializer().serialize(earlier)
    )

    manifest = organize_photos(source_dir, collection_dir, "test")

    assert {pic.relative_path for pic in manifest.pic} == {
        "published-a.jpg",
        "published-b.jpg",
    }
    for name in ("a.jpg", "b.jpg"):
        assert (original_dir / f"published-{name}").readlink() == source_dir / name


@pytest.mark.parametrize("dry_run", [False, True])
def test_old_layout_is_refused(source_dir: Path, tmp_path: Path, dry_run: bool):
    """A manifest.json directly in the output folder stops the run."""
    collection_dir = tmp_path / "collection"
    collection_dir.mkdir()
    (collection_dir / "manifest.json").write_text("{}")
    (collection_dir / "old.jpg").symlink_to(source_dir / "a.jpg")
    before = _snapshot(tmp_path)

    with pytest.raises(ValueError, match="old layout"):
        organize_photos(source_dir, collection_dir, "test", dry_run=dry_run)

    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize("dry_run", [False, True])
def test_photo_folder_that_is_original_is_refused(
    tmp_path: Path, create_photo_with_exif, dry_run: bool
):
    """The photo folder may not be the folder the links go in."""
    collection_dir = tmp_path / "collection"
    source_dir = collection_dir / "original"
    _fill(source_dir, create_photo_with_exif)
    before = _snapshot(tmp_path)

    with pytest.raises(ValueError, match="same folder"):
        organize_photos(source_dir, collection_dir, "test", dry_run=dry_run)

    assert _snapshot(tmp_path) == before
