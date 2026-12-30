"""Pairing supplied files with their originals. Nothing here writes."""

from pathlib import Path
from typing import Dict, List

from ..util.filesystem import PHOTO_EXTENSIONS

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


def _photos_by_stem(folder: Path) -> Dict[str, List[str]]:
    """Return the sorted photo filenames in folder, by name without extension."""
    photos: Dict[str, List[str]] = {}
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix.lower() in PHOTO_EXTENSIONS:
            photos.setdefault(path.stem, []).append(path.name)
    return photos
