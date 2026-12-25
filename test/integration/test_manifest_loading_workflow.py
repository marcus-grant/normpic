"""Integration tests for manifest loading and validation workflow."""

import json

from normpic.manager.photo_manager import organize_photos
from normpic.manager.manifest_manager import (
    load_existing_manifest,
    load_source_manifest,
)
from normpic.util.hash import content_id


class TestManifestLoadingWorkflow:
    """Integration tests for end-to-end manifest loading and reuse."""

    def test_load_existing_manifest_complete_workflow(
        self, create_photo_with_exif, tmp_path
    ):
        """Test: Existing manifest → load → validate → reuse for processing decisions."""

        # Arrange: Create source photos and existing manifest
        source_dir = tmp_path / "source"
        dest_dir = tmp_path / "dest"
        source_dir.mkdir()
        dest_dir.mkdir()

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
            source_dir=source_dir, dest_dir=dest_dir, collection_name="wedding"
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

        # Write a valid manifest up front with the real hash so hash-keyed
        # reconciliation in organize_photos can resolve the source pic.
        real_hash = content_id((source_dir / "IMG_001.jpg").read_bytes())
        existing = {
            "version": "0.1.0",
            "collection_name": "test",
            "generated_at": "2024-01-01T00:00:00Z",
            "collection_root": ".",
            "pic": [
                {
                    "source_path": str(source_dir / "IMG_001.jpg"),
                    "dest_path": str(source_dir / "IMG_001.jpg"),
                    "hash": real_hash,
                    "size_bytes": (source_dir / "IMG_001.jpg").stat().st_size,
                    "mtime": "2024-01-01T00:00:00Z",
                    "timestamp": None,
                    "timestamp_source": None,
                    "camera": None,
                    "gps": None,
                    "errors": [],
                    "relative_path": "IMG_001.jpg",
                }
            ],
        }
        manifest_path = source_dir / "manifest.json"
        manifest_path.write_text(json.dumps(existing), encoding="utf-8")
        mtime_before = manifest_path.stat().st_mtime

        organize_photos(
            source_dir=source_dir, dest_dir=dest_dir, collection_name="test"
        )

        mtime_after = manifest_path.stat().st_mtime
        assert mtime_after == mtime_before, "source manifest.json must not be rewritten"


class TestCopyManifestFields:
    """Guards on the metadata every copy manifest record carries."""

    def test_copy_manifest_records_exif_fields(self, create_photo_with_exif, tmp_path):
        """Every record of photos with EXIF has time, time source and camera."""
        source_dir = tmp_path / "source"
        dest_dir = tmp_path / "dest"
        source_dir.mkdir()
        dest_dir.mkdir()
        for second in range(3):
            create_photo_with_exif(
                source_dir / f"IMG_00{second}.jpg",
                DateTimeOriginal=f"2024:01:01 10:00:0{second}",
                Make="Canon",
                Model="EOS R5",
            )

        organize_photos(
            source_dir=source_dir, dest_dir=dest_dir, collection_name="test"
        )

        records = json.loads((dest_dir / "manifest.json").read_text())["pic"]
        assert [r.get("timestamp") for r in records] == [
            "2024-01-01T10:00:00.000000Z",
            "2024-01-01T10:00:01.000000Z",
            "2024-01-01T10:00:02.000000Z",
        ]
        assert [r.get("timestamp_source") for r in records] == ["exif"] * 3
        assert [r.get("camera") for r in records] == ["EOS R5"] * 3
