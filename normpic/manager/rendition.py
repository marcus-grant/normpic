"""Supplied files and their originals. Nothing here writes."""

from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Mapping, Set, Tuple

from ..model.manifest import Manifest
from ..model.pic import Pic
from ..util.filesystem import PHOTO_EXTENSIONS
from .output import ORIGINAL

# The classes a supplied file can be published as
RENDITION_CLASSES = ("display", "preview", "thumb")

# How many problems an error message names
MAX_NAMED = 10


class PairingError(ValueError):
    """Supplied files that cannot be paired; problems holds every one."""

    def __init__(self, message: str, problems: List[str]):
        """Keep the message to print and every problem found."""
        super().__init__(message)
        self.problems = problems


def pair_renditions(original_dir: Path, supplied_dir: Path) -> Dict[str, str]:
    """Pair supplied files with originals by filename without the extension.

    Upper and lower case count. Only files with a supported photo extension
    are looked at.

    Args:
        original_dir: Folder of the original photos
        supplied_dir: Folder of supplied files for those photos

    Returns:
        {original filename: supplied filename}, for the originals that have one

    Raises:
        PairingError: If a supplied file has no original or more than one, or
            if two supplied files share a filename
    """
    originals = _photos_by_stem(original_dir)
    pairs: Dict[str, str] = {}
    problems: List[str] = []

    for stem, supplied in sorted(_photos_by_stem(supplied_dir).items()):
        names = " and ".join(supplied)
        matches = originals.get(stem, [])
        if len(supplied) > 1:
            problems.append(f"supplied files with one filename: {names}")
        if not matches:
            problems.append(f"no original for {names}")
        elif len(matches) > 1:
            problems.append(f"{names} matches {' and '.join(matches)}")
        elif len(supplied) == 1:
            pairs[matches[0]] = supplied[0]

    if problems:
        lines = [f"cannot pair the files in {supplied_dir}:"]
        lines += [f"  {problem}" for problem in problems[:MAX_NAMED]]
        if len(problems) > MAX_NAMED:
            lines.append(f"  and {len(problems) - MAX_NAMED} more problems")
        raise PairingError("\n".join(lines), problems)

    return pairs


def check_renditions(
    renditions: Mapping[str, Path], source_dir: Path, dest_dir: Path
) -> None:
    """Refuse classes and supplied folders that a run cannot use.

    Args:
        renditions: {class: folder of supplied files}
        source_dir: Folder of the original photos
        dest_dir: Folder of the collection

    Raises:
        ValueError: If a class is unknown, or its folder does not exist, holds
            no photos, or is also a folder the run already uses
    """
    written = [dest_dir, dest_dir / ORIGINAL]
    written += [dest_dir / name for name in RENDITION_CLASSES]
    output_folders = {folder.resolve() for folder in written}
    taken = {source_dir.resolve(): "photo"}

    for name, folder in renditions.items():
        if name not in RENDITION_CLASSES:
            raise ValueError(
                f"unknown rendition class: {name!r}; "
                f"use one of {', '.join(RENDITION_CLASSES)}"
            )
        if not folder.is_dir():
            raise ValueError(f"the {name} folder does not exist: {folder}")
        resolved = folder.resolve()
        if resolved in taken:
            raise ValueError(
                f"the {name} folder is also the {taken[resolved]} folder: {folder}"
            )
        if resolved in output_folders:
            raise ValueError(f"the {name} folder is also an output folder: {folder}")
        if not _photos_by_stem(folder):
            raise ValueError(f"the {name} folder holds no photos: {folder}")
        taken[resolved] = name


def refuse_forgotten_classes(renditions: Mapping[str, Path], dest_dir: Path) -> None:
    """Refuse a run that would leave a published class behind.

    A class folder without manifest.json is not one that normpic published.

    Args:
        renditions: {class: folder of supplied files} of this run
        dest_dir: Folder of the collection

    Raises:
        ValueError: If a class folder holds manifest.json and the run has no
            supplied folder for that class
    """
    for name in RENDITION_CLASSES:
        folder = dest_dir / name
        if name not in renditions and (folder / "manifest.json").exists():
            raise ValueError(
                f"{folder} holds a manifest.json, so it is published; "
                f"pass --rendition {name}=DIR, or delete that folder"
            )


def pair_every_class(
    source_dir: Path, renditions: Mapping[str, Path]
) -> Dict[str, Dict[str, str]]:
    """Pair every class, so that one error reports the problems of all.

    Returns:
        {class: {original filename: supplied filename}}

    Raises:
        PairingError: If any class cannot be paired
    """
    pairs: Dict[str, Dict[str, str]] = {}
    errors: List[PairingError] = []
    for name, folder in renditions.items():
        try:
            pairs[name] = pair_renditions(source_dir, folder)
        except PairingError as error:
            errors.append(error)

    if errors:
        raise PairingError(
            "\n".join(str(error) for error in errors),
            [problem for error in errors for problem in error.problems],
        )
    return pairs


def refuse_names_differing_by_extension(
    pics: List[Pic], originals: Mapping[str, str], supplied: Set[str]
) -> None:
    """Refuse published names that only their extension keeps apart.

    A supplied file has its own extension, so it could take such a name.

    Args:
        pics: Entries of the originals
        originals: {hash: original filename}
        supplied: Original filenames that have a supplied file

    Raises:
        RuntimeError: If two such names exist and either photo has a supplied
            file
    """
    by_stem: Dict[str, Dict[str, str]] = {}
    for pic in pics:
        names = by_stem.setdefault(Path(pic.relative_path).stem, {})
        names[pic.relative_path] = originals[pic.hash]

    for names in by_stem.values():
        if len(names) > 1 and supplied.intersection(names.values()):
            raise RuntimeError(
                f"{' and '.join(sorted(names.values()))} would get names that "
                f"differ only by extension: {' and '.join(sorted(names))}"
            )


def rendition_entries(
    originals_manifest: Manifest,
    originals: Mapping[str, str],
    pairs: Mapping[str, str],
    supplied_manifest: Manifest,
) -> Tuple[Manifest, Dict[str, str]]:
    """Build the manifest of one class, in the order of the originals.

    Each entry has the file's own hash, size and mtime, and the name (apart
    from the extension), time and camera of its original.

    Args:
        originals_manifest: Manifest of the published originals
        originals: {hash: original filename}
        pairs: {original filename: supplied filename}
        supplied_manifest: Source manifest of the supplied folder

    Returns:
        The manifest, and {published name: supplied filename}
    """
    own = {pic.relative_path: pic for pic in supplied_manifest.pic}
    pics: List[Pic] = []
    files: Dict[str, str] = {}

    for original in originals_manifest.pic:
        filename = pairs.get(originals[original.hash])
        if filename is None:
            continue
        name = Path(original.relative_path).stem + Path(filename).suffix
        files[name] = filename
        pics.append(
            Pic(
                hash=own[filename].hash,
                size_bytes=own[filename].size_bytes,
                mtime=own[filename].mtime,
                relative_path=name,
                timestamp=original.timestamp,
                timestamp_source=original.timestamp_source,
                camera=original.camera,
            )
        )

    return replace(originals_manifest, pic=pics), files


def _photos_by_stem(folder: Path) -> Dict[str, List[str]]:
    """Return the sorted photo filenames in folder, by name without extension."""
    photos: Dict[str, List[str]] = {}
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix.lower() in PHOTO_EXTENSIONS:
            photos.setdefault(path.stem, []).append(path.name)
    return photos
