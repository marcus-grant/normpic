"""Writing the output folders: links, manifests and leftover links."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple

from ..model.manifest import Manifest
from ..serializer.manifest import ManifestSerializer
from ..util.filesystem import PHOTO_EXTENSIONS, replace_symlink

# The folder inside the output folder that holds the originals
ORIGINAL = "original"


@dataclass(frozen=True)
class OutputFolder:
    """One folder of published photos.

    links holds (resolved photo, link path) for every photo in manifest.
    """

    path: Path
    manifest: Manifest
    links: List[Tuple[Path, Path]]


def write_outputs(folders: Sequence[OutputFolder], dry_run: bool) -> List[Path]:
    """Bring every output folder up to date.

    Each step covers every folder before the next step starts.

    Args:
        folders: The folders to write
        dry_run: If True, change no links and write manifest.dryrun.json

    Returns:
        The leftover links removed, or that a normal run would remove

    Raises:
        RuntimeError: If a file or folder is in the way of a link
    """
    # Check every link before changing any; a dry run stops here in the same way
    for folder in folders:
        _refuse_taken_folder(folder.path)
        _refuse_taken_filenames(folder.links)

    # Create missing links and replace those that point somewhere else
    if not dry_run:
        for folder in folders:
            for source_resolved, dest_path in folder.links:
                if not _links_to(dest_path, source_resolved):
                    replace_symlink(source_resolved, dest_path)

    # Save manifests (with .dryrun suffix in dry-run mode)
    manifest_filename = "manifest.dryrun.json" if dry_run else "manifest.json"
    serializer = ManifestSerializer()
    for folder in folders:
        manifest_json = serializer.serialize(folder.manifest, validate=True)
        folder.path.mkdir(parents=True, exist_ok=True)
        (folder.path / manifest_filename).write_text(manifest_json)

    # Only now, so that a run that fails earlier removes nothing
    leftover = [
        link
        for folder in folders
        for link in _find_leftover_links(folder.path, folder.manifest)
    ]
    if not dry_run:
        for link in leftover:
            link.unlink()

    return leftover


def _refuse_taken_folder(path: Path) -> None:
    """Raise RuntimeError if anything but a folder has an output folder's name."""
    if (path.exists() or path.is_symlink()) and not path.is_dir():
        raise RuntimeError(f"a file or folder is in the way: {path}")


def _refuse_taken_filenames(pairs: List[Tuple[Path, Path]]) -> None:
    """Raise RuntimeError if anything but a symlink has a photo's filename."""
    for _, dest_path in pairs:
        if dest_path.exists() and not dest_path.is_symlink():
            raise RuntimeError(f"a file or folder is in the way: {dest_path}")


def _links_to(link: Path, source: Path) -> bool:
    """Return whether link is a symlink that leads to the resolved source.

    os.path.realpath accepts a link that points at itself; on Python 3.12
    Path.resolve raises RuntimeError for one.
    """
    return link.is_symlink() and os.path.realpath(link) == str(source)


def _find_leftover_links(dest_dir: Path, manifest: Manifest) -> List[Path]:
    """Return the photo links in dest_dir that manifest does not name, sorted.

    Files, folders, subfolder contents and links without a photo extension
    are never included.
    """
    named = {pic.relative_path for pic in manifest.pic}
    return sorted(
        entry
        for entry in dest_dir.iterdir()
        if entry.is_symlink()
        and entry.suffix.lower() in PHOTO_EXTENSIONS
        and entry.name not in named
    )
