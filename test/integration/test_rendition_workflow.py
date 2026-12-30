"""Integration tests for publishing supplied files with their originals."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import piexif
import pytest
from click.testing import CliRunner
from PIL import Image

from normpic.cli import main
from normpic.manager import manifest_manager, photo_manager
from normpic.manager.photo_manager import organize_photos
from normpic.util.hash import content_id


def _save(
    path: Path,
    second: int | None,
    color: str = "red",
    size: int = 32,
    make: str = "Canon",
    model: str = "EOS R5",
    subsecond: str = "000",
) -> Path:
    """Write a photo taken at 10:00 and the given second.

    A photo with no second has no EXIF at all.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (size, size), color)
    if second is None:
        image.save(path, "JPEG")
        return path
    exif = {
        "0th": {
            piexif.ImageIFD.Make: make.encode(),
            piexif.ImageIFD.Model: model.encode(),
        },
        "Exif": {
            piexif.ExifIFD.DateTimeOriginal: f"2024:01:01 10:00:{second:02}".encode(),
            piexif.ExifIFD.SubSecTimeOriginal: subsecond.encode(),
        },
    }
    image.save(path, "JPEG", exif=piexif.dump(exif))
    return path


def _records(folder: Path, filename: str = "manifest.json") -> list[dict]:
    """Return the pic records of the manifest in a folder."""
    return json.loads((folder / filename).read_text())["pic"]


def _links(folder: Path) -> dict[str, Path]:
    """Return {name: target as written} for every link in a folder."""
    return {p.name: p.readlink() for p in folder.iterdir() if p.is_symlink()}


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


def _assert_paired(collection_dir: Path, count: int) -> None:
    """Check that each display link belongs to exactly one original link."""
    originals = _links(collection_dir / "original")
    supplied = _links(collection_dir / "display")
    assert len(supplied) == count
    for name, target in supplied.items():
        (original,) = [
            path
            for other, path in originals.items()
            if Path(other).stem == Path(name).stem
        ]
        assert original.stem == target.stem


@pytest.fixture
def folders(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Return a photo folder, a supplied folder and an empty output folder.

    a.jpg and b.jpg share a second and camera, and c.jpg stands alone.
    """
    full = tmp_path / "full"
    web = tmp_path / "web"
    collection_dir = tmp_path / "dest"
    collection_dir.mkdir()
    for name, second, color, subsecond in (
        ("a.jpg", 1, "red", "100"),
        ("b.jpg", 1, "blue", "200"),
        ("c.jpg", 2, "green", "000"),
    ):
        _save(full / name, second, color, subsecond=subsecond)
        _save(web / name, second, color, size=16, subsecond=subsecond)
    return full, web, collection_dir


def _run(folders: tuple[Path, Path, Path], **options):
    """Organize the fixture's folders with web as the display class."""
    full, web, collection_dir = folders
    return organize_photos(
        full, collection_dir, "test", rendition={"display": web}, **options
    )


def test_every_display_link_pairs_with_one_original(folders):
    """Pairs hold for shared seconds, other EXIF times and added photos."""
    full, web, collection_dir = folders
    _save(web / "c.jpg", 45, "green", size=16)

    _run(folders)

    _assert_paired(collection_dir, 3)
    _save(full / "d.jpg", 3, "black")
    _save(web / "d.jpg", 3, "black", size=16)

    _run(folders)

    _assert_paired(collection_dir, 4)


def test_supplied_file_keeps_its_extension(folders):
    """A supplied JPG of a HEIC original is published as a JPG."""
    full, web, collection_dir = folders
    (full / "c.jpg").rename(full / "c.heic")

    _run(folders)

    originals = {Path(name) for name in _links(collection_dir / "original")}
    (heic,) = [name for name in originals if name.suffix == ".heic"]
    assert f"{heic.stem}.jpg" in _links(collection_dir / "display")


def test_original_without_supplied_file(folders):
    """An original without a supplied file is only in original/."""
    _, web, collection_dir = folders
    (web / "c.jpg").unlink()

    _run(folders)

    assert len(_records(collection_dir / "original")) == 3
    assert len(_records(collection_dir / "display")) == 2
    _assert_paired(collection_dir, 2)


def test_supplied_file_without_exif_takes_name_and_time(folders):
    """Time and camera come from the original."""
    _, web, collection_dir = folders
    _save(web / "c.jpg", None, "green", size=16)

    _run(folders)

    _assert_paired(collection_dir, 3)
    fields = ("timestamp", "timestamp_source", "camera")
    original = _records(collection_dir / "original")[2]
    supplied = _records(collection_dir / "display")[2]
    assert [supplied[f] for f in fields] == [original[f] for f in fields]
    assert supplied["relative_path"] == original["relative_path"]


def test_rendition_entries_hold_own_file_and_original_time(folders):
    """A supplied entry has its own hash, size and mtime, in the same order."""
    _, web, collection_dir = folders

    _run(folders)

    originals = _records(collection_dir / "original")
    supplied = _records(collection_dir / "display")
    assert [r["relative_path"] for r in supplied] == [
        r["relative_path"] for r in originals
    ]
    for name, record in zip(("a.jpg", "b.jpg", "c.jpg"), supplied):
        path = collection_dir / "display" / record["relative_path"]
        assert path.readlink() == web / name
        assert record["hash"] == content_id((web / name).read_bytes())
        assert record["size_bytes"] == (web / name).stat().st_size
    assert [r["timestamp"] for r in supplied] == [r["timestamp"] for r in originals]


def test_new_time_renames_both_files(folders):
    """Both files of a pair follow the original's new name."""
    full, _, collection_dir = folders
    _run(folders)
    old = _records(collection_dir / "original")[2]["relative_path"]
    _save(full / "c.jpg", 30, "green")

    _run(folders)

    _assert_paired(collection_dir, 3)
    for folder in ("original", "display"):
        assert old not in _links(collection_dir / folder)
        assert len(_links(collection_dir / folder)) == 3


def test_corrupted_original_leaves_its_file_out(folders):
    """A supplied file is left out with its corrupted original."""
    _, _, collection_dir = folders
    real = photo_manager.extract_exif_data

    def fail_for_c(path: Path):
        if path.name == "c.jpg":
            raise ValueError("corrupted data")
        return real(path)

    with patch.object(photo_manager, "extract_exif_data", side_effect=fail_for_c):
        _run(folders)

    assert len(_records(collection_dir / "original")) == 2
    _assert_paired(collection_dir, 2)


def test_pairing_error_in_second_class_changes_nothing(folders, tmp_path: Path):
    """No class is written, and no source manifest, when one cannot pair."""
    full, web, collection_dir = folders
    small = _save(tmp_path / "small" / "stray.jpg", 1).parent
    before = _snapshot(tmp_path)

    with pytest.raises(ValueError, match="stray.jpg"):
        organize_photos(
            full, collection_dir, "test", rendition={"display": web, "thumb": small}
        )

    assert _snapshot(tmp_path) == before


@pytest.mark.parametrize(
    "values, message",
    [
        (["large=web"], "unknown rendition class"),
        (["original=web"], "unknown rendition class"),
        (["display=web", "display=web"], "given twice"),
        (["web"], "CLASS=DIR"),
        (["display=nowhere"], "does not exist"),
        (["display=full"], "also the photo folder"),
        (["display=web", "thumb=web"], "also the display folder"),
        (["display=dest"], "also an output folder"),
        (["display=dest/original"], "also an output folder"),
        (["display=dest/preview"], "also an output folder"),
    ],
)
def test_bad_rendition_value_is_refused(
    folders, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, values, message
):
    """The command names the fault and writes nothing."""
    monkeypatch.chdir(tmp_path)
    for name in ("original", "preview"):
        _save(tmp_path / "dest" / name / "x.jpg", 1)
    before = _snapshot(tmp_path)
    args = ["--source-dir", "full", "--dest-dir", "dest", "--collection-name", "t"]
    for value in values:
        args += ["--rendition", value]

    result = CliRunner().invoke(main, args)

    assert result.exit_code != 0
    assert message in result.output
    assert _snapshot(tmp_path) == before


def test_photo_folder_that_is_a_class_folder_is_refused(folders):
    """The photo folder may not be a folder the run writes in."""
    _, web, collection_dir = folders
    source_dir = _save(collection_dir / "display" / "a.jpg", 1).parent

    with pytest.raises(ValueError, match="same folder"):
        organize_photos(source_dir, collection_dir, "test", rendition={"display": web})


@pytest.mark.parametrize("dry_run", [False, True])
def test_empty_supplied_folder_is_refused(folders, tmp_path: Path, dry_run: bool):
    """A folder that may not be mounted removes no link."""
    _, web, _ = folders
    _run(folders)
    for photo in web.glob("*.jpg"):
        photo.unlink()
    before = _snapshot(tmp_path)

    with pytest.raises(ValueError, match=str(web)):
        _run(folders, dry_run=dry_run)

    assert _snapshot(tmp_path) == before


def test_identical_supplied_files_keep_their_own_links(folders):
    """Each link leads to its own file even when two files are identical."""
    _, web, collection_dir = folders
    shutil.copy(web / "a.jpg", web / "c.jpg")

    _run(folders)

    _assert_paired(collection_dir, 3)


def test_identical_originals_stay_paired_over_two_runs(folders):
    """Each display link follows the original that its original link follows."""
    full, _, collection_dir = folders
    shutil.copy(full / "a.jpg", full / "b.jpg")

    for _ in range(2):
        _run(folders)

        originals = _links(collection_dir / "original")
        supplied = _links(collection_dir / "display")
        assert supplied
        for name, target in supplied.items():
            (original,) = [
                path
                for other, path in originals.items()
                if Path(other).stem == Path(name).stem
            ]
            assert original.stem == target.stem


def test_unchanged_supplied_files_are_not_hashed_again(folders):
    """A second run takes the stored hashes."""
    _run(folders)

    with patch.object(manifest_manager, "content_id", wraps=content_id) as hashed:
        _run(folders)

    assert hashed.call_count == 0


def test_dry_run_writes_nothing_in_supplied_folder(folders):
    """A dry run leaves the supplied folder as it was."""
    _, web, collection_dir = folders
    before = _snapshot(web)

    _run(folders, dry_run=True)

    assert _snapshot(web) == before
    assert list(_snapshot(collection_dir / "display")) == ["manifest.dryrun.json"]


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("in_the_way", ["link name", "class folder"])
def test_file_in_the_way_in_class_folder_changes_nothing(
    folders, in_the_way: str, dry_run: bool
):
    """A file in display/, or instead of it, stops every folder."""
    _, _, collection_dir = folders
    if in_the_way == "class folder":
        (collection_dir / "display").write_text("not a folder")
    else:
        _run(folders)
        taken = (
            collection_dir / "display" / next(iter(_links(collection_dir / "display")))
        )
        taken.unlink()
        taken.write_text("not a link")
        next(
            p for p in (collection_dir / "original").iterdir() if p.is_symlink()
        ).unlink()
    before = _snapshot(collection_dir)

    with pytest.raises(RuntimeError, match="in the way"):
        _run(folders, dry_run=dry_run)

    assert _snapshot(collection_dir) == before


def test_names_differing_only_by_extension_are_refused(tmp_path: Path):
    """Two originals may not share a published name before the extension."""
    full = tmp_path / "full"
    web = tmp_path / "web"
    collection_dir = tmp_path / "dest"
    collection_dir.mkdir()
    _save(full / "a.heic", 1, make="Apple", model="iPhone 14")
    _save(full / "b.jpg", 1, "blue", make="Apple", model="iPhone 14 Pro")
    _save(web / "a.jpg", 1, size=16)

    with pytest.raises(RuntimeError, match="only by extension"):
        organize_photos(full, collection_dir, "test", rendition={"display": web})

    assert list(collection_dir.iterdir()) == []


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("rendition_class", ["display", "preview", "thumb"])
def test_forgotten_class_is_refused(
    folders, tmp_path: Path, rendition_class: str, dry_run: bool
):
    """A run without a published class would leave it behind."""
    full, web, collection_dir = folders
    organize_photos(full, collection_dir, "test", rendition={rendition_class: web})
    _save(full / "d.jpg", 3, "black")
    before = _snapshot(tmp_path)

    with pytest.raises(ValueError, match=f"--rendition {rendition_class}="):
        organize_photos(full, collection_dir, "test", dry_run=dry_run)

    assert _snapshot(tmp_path) == before


def test_class_folder_without_manifest_is_fine(folders):
    """Another program's images in display/ do not stop a run."""
    full, _, collection_dir = folders
    theirs = _save(collection_dir / "display" / "made-elsewhere.jpg", 1)
    content = theirs.read_bytes()

    organize_photos(full, collection_dir, "test")

    assert len(_records(collection_dir / "original")) == 3
    assert theirs.read_bytes() == content


def _cli_args(folders: tuple[Path, Path, Path], *flags: str) -> list[str]:
    """Return command arguments for the fixture's folders."""
    full, web, collection_dir = folders
    return [
        "--source-dir",
        str(full),
        "--dest-dir",
        str(collection_dir),
        "--collection-name",
        "test",
        "--rendition",
        f"display={web}",
        *flags,
    ]


@pytest.mark.parametrize("flags", [(), ("--dry-run",)])
def test_cli_prints_pair_counts(folders, flags: tuple[str, ...]):
    """The command prints one line for each class."""
    _, web, _ = folders
    (web / "c.jpg").unlink()

    result = CliRunner().invoke(main, _cli_args(folders, *flags))

    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == [
        "Processed 3 pics, 0 warnings, 0 errors",
        "Paired 2 of 3 photos with supplied display files",
    ]


def test_cli_verbose_names_leftovers_with_folder(folders):
    """One count covers every folder, and each name has its folder."""
    full, web, collection_dir = folders
    CliRunner().invoke(main, _cli_args(folders))
    old = _records(collection_dir / "original")[2]["relative_path"]
    (full / "c.jpg").unlink()
    (web / "c.jpg").unlink()

    result = CliRunner().invoke(main, _cli_args(folders, "--verbose"))

    lines = result.output.splitlines()
    start = lines.index("Removed 2 leftover links")
    assert lines[start + 1 : start + 3] == [f"  original/{old}", f"  display/{old}"]


def _command(tmp_path: Path, source: str, dest: str, *extra: str) -> None:
    """Run the installed command in tmp_path."""
    argv = [sys.executable, "-m", "normpic", "--source-dir", source]
    argv += ["--dest-dir", dest, "--collection-name", "wedding", *extra]
    result = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def _assert_wedding_pairs(wedding: Path, photos: int) -> None:
    """Pair the two manifests by relative_path without its extension."""
    manifests = {}
    for folder in ("original", "display"):
        records = _records(wedding / folder)
        keyed = {str(Path(r["relative_path"]).with_suffix("")): r for r in records}
        assert len(keyed) == len(records) == photos
        manifests[folder] = keyed
    originals, supplied = manifests["original"], manifests["display"]
    assert originals.keys() == supplied.keys()
    for key, record in originals.items():
        other = supplied[key]
        assert record["timestamp"] == other["timestamp"]
        first = (wedding / "original" / record["relative_path"]).readlink()
        second = (wedding / "display" / other["relative_path"]).readlink()
        assert first.name == second.name


def test_wedding_output_stays_paired_over_three_runs(tmp_path: Path):
    """Output made by one run for each folder gains pairs without breaking."""
    photos = [
        ("IMG_1.jpg", 1, "red", "100"),
        ("IMG_2.jpg", 1, "blue", "200"),
        ("IMG_3.jpg", 2, "green", "000"),
    ]
    for name, second, color, subsecond in photos:
        _save(tmp_path / "full" / name, second, color, 64, subsecond=subsecond)
        _save(tmp_path / "web" / name, second, color, 16, subsecond=subsecond)
    wedding = tmp_path / "pics" / "wedding"
    _command(tmp_path, "full", "pics/wedding")
    _command(tmp_path, "web", "other")
    (tmp_path / "other" / "original").rename(wedding / "display")
    rendition = ("--rendition", "display=web")

    _command(tmp_path, "full", "pics/wedding", *rendition)
    _assert_wedding_pairs(wedding, 3)

    _command(tmp_path, "full", "pics/wedding", *rendition)
    _assert_wedding_pairs(wedding, 3)

    _save(tmp_path / "full" / "IMG_4.jpg", 3, "black", 64)
    _save(tmp_path / "web" / "IMG_4.jpg", 3, "black", 16)
    _command(tmp_path, "full", "pics/wedding", *rendition)
    _assert_wedding_pairs(wedding, 4)
