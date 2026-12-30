"""Folders of the output layout, for tests."""

from pathlib import Path


def output_folders(tmp_path: Path) -> tuple[Path, Path]:
    """Make an output folder and return it with its original/ folder."""
    collection_dir = tmp_path / "dest"
    original_dir = collection_dir / "original"
    original_dir.mkdir(parents=True)
    return collection_dir, original_dir
