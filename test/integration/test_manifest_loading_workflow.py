"""Integration tests for manifest loading and validation workflow."""

import json
import struct
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import piexif
import pytest
from PIL import Image

from normpic.manager import manifest_manager
from normpic.manager.photo_manager import organize_photos
from normpic.manager.manifest_manager import (
    load_existing_manifest,
    load_source_manifest,
)
from normpic.util.exif import extract_exif_data
from normpic.util.hash import content_id
from test.helpers.layout import output_folders


class TestManifestLoadingWorkflow:
    """Integration tests for end-to-end manifest loading and reuse."""

    def test_load_existing_manifest_complete_workflow(
        self, create_photo_with_exif, tmp_path
    ):
        """Test: Existing manifest → load → validate → reuse for processing decisions."""

        # Arrange: Create source photos and existing manifest
        source_dir = tmp_path / "source"
        source_dir.mkdir()
        _, dest_dir = output_folders(tmp_path)

        # Create test photos
        create_photo_with_exif(
            source_dir / "IMG_001.jpg",
            DateTimeOriginal="2024:10:05 14:30:45",
            SubSecTimeOriginal="123",
            Make="Canon",
            Model="EOS R5",
        )

        create_photo_with_exif(
            source_dir / "IMG_002.jpg",
            DateTimeOriginal="2024:10:05 14:30:47",
            SubSecTimeOriginal="456",
            Make="Canon",
            Model="EOS R5",
        )

        # Create existing manifest.json in destination
        manifest_path = dest_dir / "manifest.json"
        existing_manifest = {
            "version": "0.1.0",
            "collection_name": "wedding",
            "generated_at": "2024-10-05T14:00:00Z",
            "collection_description": None,
            "config": {"source_dir": str(source_dir), "dest_dir": str(dest_dir)},
            "pic": [
                {
                    "hash": "abc123def456",
                    "size_bytes": 2048000,
                    "mtime": "2024-10-05T14:00:00.000000Z",
                    "timestamp": "2024-10-05T14:30:45.123",
                    "timestamp_source": "exif",
                    "camera": "Canon EOS R5",
                    "gps": None,
                    "relative_path": "wedding-20241005T143045-r5a.jpg",
                }
            ],
        }

        with open(manifest_path, "w") as f:
            json.dump(existing_manifest, f, indent=2)

        # Act: Run photo organization on same source (should load existing manifest)
        result = organize_photos(
            source_dir=source_dir, dest_dir=dest_dir.parent, collection_name="wedding"
        )

        # Assert: Processing completed successfully
        assert result is not None
        assert result.collection_name == "wedding"
        assert len(result.pic) >= 1  # At least photo2 should be processed

        # Verify manifest loading functionality works independently
        loaded_manifest = load_existing_manifest(manifest_path)
        assert loaded_manifest is not None
        assert loaded_manifest.version == "0.1.0"
        assert loaded_manifest.collection_name == "wedding"

        # Note: The organize_photos function currently reprocesses all photos,
        # so the manifest now has both photos. Change detection (Priority 2)
        # will fix this to only reprocess changed photos.
        assert len(loaded_manifest.pic) == 2  # Both photos were processed

    def test_incremental_processing_workflow(self, create_photo_with_exif, tmp_path):
        """Test: Modify source file → verify only changed files reprocessed."""

        # Arrange: Create initial source photos
        source_dir = tmp_path / "source"
        dest_dir = tmp_path / "dest"
        source_dir.mkdir()
        dest_dir.mkdir()

        # Create initial photos
        photo1 = create_photo_with_exif(
            source_dir / "IMG_001.jpg",
            DateTimeOriginal="2024:10:05 14:30:45",
            Make="Canon",
            Model="EOS R5",
        )

        create_photo_with_exif(
            source_dir / "IMG_002.jpg",
            DateTimeOriginal="2024:10:05 14:30:47",
            Make="Canon",
            Model="EOS R5",
        )

        # Act 1: Initial processing - create manifest
        initial_manifest = organize_photos(
            source_dir=source_dir, dest_dir=dest_dir, collection_name="test"
        )

        # Identify each pic by hash (content identity survives incremental reuse)
        hash1 = content_id((source_dir / "IMG_001.jpg").read_bytes())
        hash2 = content_id((source_dir / "IMG_002.jpg").read_bytes())
        initial_pic1_data = next(p for p in initial_manifest.pic if p.hash == hash1)
        initial_pic2_data = next(p for p in initial_manifest.pic if p.hash == hash2)

        # Arrange: Modify only photo1 (change mtime by touching the file)
        import time

        time.sleep(0.1)  # Ensure mtime difference is detectable
        photo1.touch()  # Updates mtime without changing content

        # Act 2: Incremental processing - should only reprocess photo1
        updated_manifest = organize_photos(
            source_dir=source_dir, dest_dir=dest_dir, collection_name="test"
        )

        # Assert: Only photo1 was reprocessed (different mtime), photo2 unchanged
        updated_pic1_data = next(p for p in updated_manifest.pic if p.hash == hash1)
        updated_pic2_data = next(p for p in updated_manifest.pic if p.hash == hash2)

        # Photo1 was reprocessed -- its mtime in the new manifest reflects the touch
        assert updated_pic1_data.mtime != initial_pic1_data.mtime, (
            "Photo1 mtime should be updated after touching the file"
        )

        # Photo2 is unchanged -- mtime, hash, and relative_path are identical
        assert updated_pic2_data.mtime == initial_pic2_data.mtime, (
            "Photo2 mtime should remain unchanged"
        )
        assert updated_pic2_data.hash == initial_pic2_data.hash, (
            "Photo2 hash should remain unchanged"
        )
        assert updated_pic2_data.relative_path == initial_pic2_data.relative_path, (
            "Photo2 relative_path should be identical (pic reused from prior manifest)"
        )

        # Both photos are still in the manifest
        assert len(updated_manifest.pic) == 2


class TestSourceManifestWorkflow:
    """Integration tests for source collection manifest read/create."""

    def test_source_manifest_created_when_absent(
        self, create_photo_with_exif, tmp_path
    ):
        source_dir = tmp_path / "source"
        dest_dir = tmp_path / "dest"
        source_dir.mkdir()
        dest_dir.mkdir()

        create_photo_with_exif(
            source_dir / "IMG_001.jpg",
            DateTimeOriginal="2024:01:01 10:00:00",
            Make="Canon",
            Model="EOS R5",
        )

        assert not (source_dir / "manifest.json").exists()

        organize_photos(
            source_dir=source_dir, dest_dir=dest_dir, collection_name="test"
        )

        assert (source_dir / "manifest.json").exists()
        loaded = load_source_manifest(source_dir)
        assert loaded is not None
        assert loaded.collection_name == "test"
        assert len(loaded.pic) == 1
        assert loaded.pic[0].mtime.endswith("Z")

    def test_source_manifest_read_when_present(self, create_photo_with_exif, tmp_path):
        source_dir = tmp_path / "source"
        dest_dir = tmp_path / "dest"
        source_dir.mkdir()
        dest_dir.mkdir()

        create_photo_with_exif(
            source_dir / "IMG_001.jpg",
            DateTimeOriginal="2024:01:01 10:00:00",
            Make="Canon",
            Model="EOS R5",
        )

        # The entry matches the real file, so nothing needs an update.
        photo = source_dir / "IMG_001.jpg"
        stat = photo.stat()
        existing = {
            "version": "0.1.0",
            "collection_name": "test",
            "generated_at": "2024-01-01T00:00:00Z",
            "collection_root": ".",
            "pic": [
                {
                    "hash": content_id(photo.read_bytes()),
                    "size_bytes": stat.st_size,
                    "mtime": datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                    "timestamp": "2024-01-01T10:00:00.000000Z",
                    "timestamp_source": "exif",
                    "camera": "EOS R5",
                    "relative_path": "IMG_001.jpg",
                }
            ],
        }
        manifest_path = source_dir / "manifest.json"
        manifest_path.write_text(json.dumps(existing), encoding="utf-8")
        bytes_before = manifest_path.read_bytes()
        mtime_before = manifest_path.stat().st_mtime_ns

        organize_photos(
            source_dir=source_dir, dest_dir=dest_dir, collection_name="test"
        )

        assert manifest_path.read_bytes() == bytes_before
        assert manifest_path.stat().st_mtime_ns == mtime_before, (
            "source manifest.json must not be rewritten"
        )


class TestCopyManifestFields:
    """Guards on the metadata every copy manifest record carries."""

    def test_copy_manifest_records_exif_fields(self, create_photo_with_exif, tmp_path):
        """Every record of photos with EXIF has time, time source and camera."""
        source_dir = tmp_path / "source"
        source_dir.mkdir()
        _, dest_dir = output_folders(tmp_path)
        for second in range(3):
            create_photo_with_exif(
                source_dir / f"IMG_00{second}.jpg",
                DateTimeOriginal=f"2024:01:01 10:00:0{second}",
                Make="Canon",
                Model="EOS R5",
            )

        organize_photos(
            source_dir=source_dir, dest_dir=dest_dir.parent, collection_name="test"
        )

        records = json.loads((dest_dir / "manifest.json").read_text())["pic"]
        assert [r.get("timestamp") for r in records] == [
            "2024-01-01T10:00:00.000000Z",
            "2024-01-01T10:00:01.000000Z",
            "2024-01-01T10:00:02.000000Z",
        ]
        assert [r.get("timestamp_source") for r in records] == ["exif"] * 3
        assert [r.get("camera") for r in records] == ["EOS R5"] * 3


def _save_photo(
    path: Path, second: int | None, color: str = "red", model: str = "EOS R5"
) -> str:
    """Write a photo and return its content id.

    A photo with no second has no EXIF time.
    """
    exif: dict[str, dict[int, bytes]] = {
        "0th": {piexif.ImageIFD.Model: model.encode()},
        "Exif": {},
    }
    if second is not None:
        taken = f"2024:01:01 10:00:{second:02}"
        exif["Exif"][piexif.ExifIFD.DateTimeOriginal] = taken.encode()
    Image.new("RGB", (32, 32), color).save(path, "JPEG", exif=piexif.dump(exif))
    return content_id(path.read_bytes())


def _records(folder: Path) -> dict[str, dict]:
    """Return {hash: record} from the manifest in a folder."""
    records = json.loads((folder / "manifest.json").read_text())["pic"]
    return {r["hash"]: r for r in records}


def _hashes(folder: Path) -> dict[str, str]:
    """Return {relative_path: hash} from the manifest in a folder."""
    records = json.loads((folder / "manifest.json").read_text())["pic"]
    return {r["relative_path"]: r["hash"] for r in records}


class TestSourceManifestUpdate:
    """The source manifest follows the photo folder on every run."""

    @pytest.fixture
    def folders(self, tmp_path: Path) -> tuple[Path, Path]:
        """Return a photo folder and an output folder after a first run."""
        source_dir = tmp_path / "source"
        source_dir.mkdir()
        _, dest_dir = output_folders(tmp_path)
        _save_photo(source_dir / "a.jpg", 1)
        _save_photo(source_dir / "b.jpg", 2)
        organize_photos(source_dir, dest_dir.parent, "test")
        return source_dir, dest_dir

    def test_added_photo(self, folders):
        """A new photo gets an entry, and only that photo is hashed."""
        source_dir, dest_dir = folders
        before = _hashes(source_dir)
        added = _save_photo(source_dir / "c.jpg", 3)

        with patch.object(
            manifest_manager, "content_id", wraps=content_id
        ) as mock_hash:
            organize_photos(source_dir, dest_dir.parent, "test")

        assert mock_hash.call_count == 1
        assert _hashes(source_dir) == {**before, "c.jpg": added}
        assert added in _hashes(dest_dir).values()
        links = {p.resolve().name for p in dest_dir.iterdir() if p.is_symlink()}
        assert links == {"a.jpg", "b.jpg", "c.jpg"}

    def test_edited_photo(self, folders):
        """An edited photo gets its new hash in both manifests."""
        source_dir, dest_dir = folders
        before = _hashes(source_dir)
        edited = _save_photo(source_dir / "a.jpg", 1, "blue")

        organize_photos(source_dir, dest_dir.parent, "test")

        assert edited != before["a.jpg"]
        assert _hashes(source_dir) == {**before, "a.jpg": edited}
        assert set(_hashes(dest_dir).values()) == {edited, before["b.jpg"]}

    def test_removed_photo(self, folders):
        """The entry of a photo whose file is gone is dropped."""
        source_dir, dest_dir = folders
        before = _hashes(source_dir)
        (source_dir / "a.jpg").unlink()

        organize_photos(source_dir, dest_dir.parent, "test")

        assert _hashes(source_dir) == {"b.jpg": before["b.jpg"]}

    def test_unpublished_photo_keeps_its_entry(self, folders):
        """Only the photo folder decides which entries stay."""
        source_dir, dest_dir = folders
        before = _hashes(source_dir)
        copy_path = dest_dir / "manifest.json"
        copy = json.loads(copy_path.read_text())
        copy["pic"] = [r for r in copy["pic"] if r["hash"] != before["a.jpg"]]
        copy_path.write_text(json.dumps(copy))
        added = _save_photo(source_dir / "c.jpg", 3)

        organize_photos(source_dir, dest_dir.parent, "test")

        assert _hashes(source_dir) == {**before, "c.jpg": added}

    def test_unchanged_run_does_not_rewrite(self, folders):
        """A second run without changes leaves the file alone."""
        source_dir, dest_dir = folders
        manifest_path = source_dir / "manifest.json"
        bytes_before = manifest_path.read_bytes()
        mtime_before = manifest_path.stat().st_mtime_ns

        organize_photos(source_dir, dest_dir.parent, "test")

        assert manifest_path.read_bytes() == bytes_before
        assert manifest_path.stat().st_mtime_ns == mtime_before

    @pytest.mark.parametrize("force", [False, True])
    def test_stored_hash_is_kept_unless_forced(self, folders, force):
        """A matching entry keeps its stored hash; --force hashes again."""
        source_dir, dest_dir = folders
        real = _hashes(source_dir)
        wrong = "b3c32:" + "0" * 24
        manifest_path = source_dir / "manifest.json"
        manifest_path.write_text(
            manifest_path.read_text().replace(real["a.jpg"], wrong)
        )

        organize_photos(source_dir, dest_dir.parent, "test", force=force)

        assert _hashes(source_dir)["a.jpg"] == (real["a.jpg"] if force else wrong)

    def test_shared_filename_stops_the_run(self, folders):
        """Two photos with one filename stop the run before it writes."""
        source_dir, dest_dir = folders
        published = (dest_dir / "manifest.json").read_bytes()
        links = sorted(p.name for p in dest_dir.iterdir())
        _save_photo(source_dir / "c.jpg", 1, "blue")

        with pytest.raises(RuntimeError) as error:
            organize_photos(source_dir, dest_dir.parent, "test")

        for name in ("a.jpg", "c.jpg", "test-20240101T100001-eos.jpg"):
            assert name in str(error.value)
        assert (dest_dir / "manifest.json").read_bytes() == published
        assert sorted(p.name for p in dest_dir.iterdir()) == links

    def test_dry_run_creates_no_source_manifest(self, folders):
        """A dry run leaves a photo folder without a manifest as it was."""
        source_dir, dest_dir = folders
        (source_dir / "manifest.json").unlink()

        organize_photos(source_dir, dest_dir.parent, "test", dry_run=True)

        assert sorted(p.name for p in source_dir.iterdir()) == ["a.jpg", "b.jpg"]

    def test_dry_run_leaves_outdated_source_manifest(self, folders):
        """A dry run uses up-to-date entries but does not save them."""
        source_dir, dest_dir = folders
        manifest_path = source_dir / "manifest.json"
        bytes_before = manifest_path.read_bytes()
        kept = _hashes(source_dir)["b.jpg"]
        edited = _save_photo(source_dir / "a.jpg", 1, "blue")
        names_before = sorted(p.name for p in source_dir.iterdir())

        result = organize_photos(source_dir, dest_dir.parent, "test", dry_run=True)

        assert {pic.hash for pic in result.pic} == {edited, kept}
        assert manifest_path.read_bytes() == bytes_before
        assert sorted(p.name for p in source_dir.iterdir()) == names_before

    def test_exif_matches_copy_manifest(self, folders):
        """Both manifests hold the same EXIF values for a photo."""
        source_dir, dest_dir = folders
        fields = ("timestamp", "timestamp_source", "camera")

        source, copy = _records(source_dir), _records(dest_dir)

        assert source.keys() == copy.keys()
        for photo_hash, record in source.items():
            assert [record.get(f) for f in fields] == [
                copy[photo_hash][f] for f in fields
            ]

    def test_photo_without_time(self, folders):
        """A photo without an EXIF time has a camera but no time fields."""
        source_dir, dest_dir = folders
        undated = _save_photo(source_dir / "c.jpg", None)

        organize_photos(source_dir, dest_dir.parent, "test")

        record = _records(source_dir)[undated]
        assert record["camera"] == "EOS R5"
        assert "timestamp" not in record
        assert "timestamp_source" not in record

    def test_photo_without_exif(self, folders):
        """A photo without EXIF has only the required fields."""
        source_dir, dest_dir = folders
        plain = source_dir / "c.png"
        Image.new("RGB", (32, 32)).save(plain)

        organize_photos(source_dir, dest_dir.parent, "test")

        record = _records(source_dir)[content_id(plain.read_bytes())]
        assert record.keys() == {"hash", "relative_path", "size_bytes", "mtime"}

    def test_blank_camera_is_left_out(self, folders):
        """A blank camera tag gives no camera field in either manifest."""
        source_dir, dest_dir = folders
        blank = _save_photo(source_dir / "c.jpg", 3, model="  ")

        organize_photos(source_dir, dest_dir.parent, "test")

        assert "camera" not in _records(source_dir)[blank]
        assert "camera" not in _records(dest_dir)[blank]

    def test_older_source_manifest_is_filled_in(self, folders):
        """Entries without EXIF fields gain them, and nothing is hashed."""
        source_dir, dest_dir = folders
        manifest_path = source_dir / "manifest.json"
        older = json.loads(manifest_path.read_text())
        for record in older["pic"]:
            for field in ("timestamp", "timestamp_source", "camera"):
                record.pop(field, None)
        manifest_path.write_text(json.dumps(older))

        with patch.object(
            manifest_manager, "content_id", wraps=content_id
        ) as mock_hash:
            organize_photos(source_dir, dest_dir.parent, "test")

        assert mock_hash.call_count == 0
        for record in _records(source_dir).values():
            assert record["timestamp"].startswith("2024-01-01T10:00:0")
            assert record["timestamp_source"] == "exif"
            assert record["camera"] == "EOS R5"

    def test_exif_is_not_read_again(self, folders):
        """Unchanged photos with a time source are not opened for EXIF."""
        source_dir, dest_dir = folders

        with patch("piexif.load", wraps=piexif.load) as mock_load:
            organize_photos(source_dir, dest_dir.parent, "test")

        assert mock_load.call_count == 0

    def test_unreadable_exif_keeps_the_entry(self, folders):
        """A photo whose EXIF cannot be read has an entry without EXIF."""
        source_dir, _ = folders
        broken = source_dir / "c.jpg"
        broken.write_bytes((source_dir / "a.jpg").read_bytes()[:60])
        with pytest.raises(struct.error):
            extract_exif_data(broken)

        manifest_manager.update_source_manifest(source_dir, "test")

        records = _records(source_dir)
        assert "camera" not in records.pop(content_id(broken.read_bytes()))
        assert [r.get("camera") for r in records.values()] == ["EOS R5"] * 2
