# Manifest Consumption Guide

## Overview

This guide explains how to consume NormPic manifest files in parent
projects such as gallery builders and site generators.
A manifest is a JSON Schema-validated file describing one organized
photo collection.
Field names, semantics, and canonical forms are defined once, in
[manifest-contract.md](../architecture/manifest-contract.md); this
guide shows how to read a manifest, not what each field means.

## Manifest structure

A manifest is contract-pure: it describes only its own collection and
carries no diagnostics.
Diagnostics (errors, warnings, status) are producer-side logs and are
never serialized into the manifest.

```json
{
  "version": "0.1.0",
  "collection_name": "wedding",
  "collection_description": "Wedding photos from August 2025",
  "generated_at": "2025-08-09T13:20:34Z",
  "collection_root": ".",
  "pic": [
    {
      "hash": "b3c32:NW9MKEFNZ6GTD8209QN3DQ69",
      "relative_path": "2025/08/wedding-20250809T132034-r5a.jpg",
      "original_filename": "4F6A5096.JPG",
      "size_bytes": 26786754,
      "mtime": "2025-08-09T13:20:34Z",
      "timestamp": "2025-08-09T13:20:34Z",
      "timestamp_source": "exif",
      "camera": "Canon EOS R5"
    }
  ]
}
```

Optional and nullable fields are omitted when unset rather than
emitted as null.
A consumer must treat an absent field and a null field as equivalent.
See the contract for the full required and optional split.
normpic does not read GPS today, so its manifests have no `gps` field.

## Where the manifests are

The folder given as `--dest-dir` is the collection's folder:

```txt
pics/wedding/
|-- original/
|   |-- manifest.json
|   `-- wedding-24-01-01T100001-r5a.jpg -> /path/to/full/IMG_001.jpg
`-- display/
    |-- manifest.json
    `-- wedding-24-01-01T100001-r5a.jpg -> /path/to/web/IMG_001.jpg
```

- `original/` is always written.
- `display/`, `preview/` and `thumb/` are written for the classes given
  with `--rendition`.
- Each folder is a collection of its own, with its own `manifest.json`.

Read the manifests in these folders.
The `manifest.json` in a photo folder is normpic's source manifest, and
its `relative_path` values are the original filenames.

## Loading a manifest

Read the JSON and validate it against the schema artifact the producer
loads, `normpic/schema/v0.1.0.json`.
Address each pic's file by `relative_path` under the collection root;
the pic stores no source or destination path.

```python
import json
from pathlib import Path


def load_manifest(manifest_path: Path) -> dict:
    """Load and minimally check a NormPic manifest."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    data = json.loads(manifest_path.read_text(encoding="utf-8"))

    required = ["version", "collection_name", "generated_at", "pic"]
    for field in required:
        if field not in data:
            raise ValueError(f"Missing required field: {field}")

    return data


def photo_paths(manifest: dict, collection_root: Path) -> list[Path]:
    """Resolve each pic to a file path under the collection root."""
    root = collection_root / manifest.get("collection_root", ".")
    return [root / pic["relative_path"] for pic in manifest["pic"]]
```

For schema-level validation, use a JSON Schema library
(Draft 2020-12) against `normpic/schema/v0.1.0.json` rather than hand-rolled
field checks.

## Pic ordering is significant

NormPic orders pics at organize time by EXIF time-stamp, falling back
to filename then mtime, and preserves burst sequences so that
consecutive shots from one camera are not interleaved with another
camera's shots sharing the same time-stamp.
This ordering is baked into the manifest: the order of the `pic`
array is the intended presentation order.

A consumer must preserve manifest order and must not re-sort or
regroup pics.
Re-deriving ordering or burst grouping consumer-side can diverge from
NormPic's burst preservation and is not supported.
Read the array in order; that is the grouping.

To present per-camera views, read the `camera` field on each pic
while preserving the array order, rather than re-sorting.

## Change detection

The `hash` field is the content-addressed identity and the basis for
change detection.
Key pics by `relative_path`, then compare hashes to find modified
files.

```python
def compare(old: dict, new: dict) -> dict:
    """Detect added, removed, and modified pics between manifests."""
    old_pics = {p["relative_path"]: p for p in old["pic"]}
    new_pics = {p["relative_path"]: p for p in new["pic"]}

    added = new_pics.keys() - old_pics.keys()
    removed = old_pics.keys() - new_pics.keys()
    modified = {
        path
        for path in old_pics.keys() & new_pics.keys()
        if old_pics[path]["hash"] != new_pics[path]["hash"]
    }

    return {
        "added": sorted(added),
        "removed": sorted(removed),
        "modified": sorted(modified),
    }
```

Two hashes differing means the file content changed.
Two hashes matching means the content is identical, even if the file
was moved or renamed.

## Pairing originals and renditions

Pairs come from one run with `--rendition`:

```bash
normpic --source-dir full --rendition display=web \
  --dest-dir pics/wedding --collection-name wedding
```

A supplied file takes the published name of its original, with its own
extension.
So the two entries of a pair have the same `relative_path` without the
extension:

```python
from pathlib import Path


def pair(original: dict, rendition: dict) -> dict:
    """Match the pics of original/ with those of one class folder."""

    def keyed(manifest: dict) -> dict:
        pics = manifest["pic"]
        return {str(Path(p["relative_path"]).with_suffix("")): p for p in pics}

    originals = keyed(original)
    return {key: (originals[key], p) for key, p in keyed(rendition).items()}
```

Manifests made by separate runs of normpic are not paired.
Their names may agree, but nothing keeps them in agreement.

### Pairing rules

- normpic pairs files by original filename without the extension.
  - `IMG_001.heic` pairs with `IMG_001.jpg`.
  - Upper and lower case count.
- Only files with a supported photo extension are looked at.
  - Subfolders are not looked into.
- Each supplied file needs exactly one original.
- An original may have no supplied file.
  - It is then only in `original/`.
- An original that is left out as corrupted leaves its supplied files out.

A run that cannot pair every supplied file writes nothing.
[errors.md](errors.md) lists the reasons.

### What a rendition entry holds

A class manifest has one entry for each supplied file, in the order of
`original/manifest.json`.

- From the original:
  - `relative_path`, apart from the extension
  - `timestamp`
  - `timestamp_source`
  - `camera`
- From the supplied file:
  - The extension of `relative_path`
  - `hash`
  - `size_bytes`
  - `mtime`

A supplied file without EXIF therefore has the time and camera of its
original, and a `timestamp_source` of `exif` when the original has one.
A class manifest has no `gps` field.

## Moving from two runs to one

Older versions needed one run for each folder of photos, and wrote links
and `manifest.json` straight into `--dest-dir`.

1. Put the two old outputs in one collection folder.
   - The output for the originals is named `original/`.
   - The output for the smaller files is named `display/`.
2. Run once, with the collection folder as `--dest-dir`:

   ```bash
   normpic --source-dir full --rendition display=web \
     --dest-dir pics/wedding --collection-name wedding
   ```

The existing `original/` and `display/` folders are used again.
Published originals keep their names, and supplied files take the names of
their originals.
Links under other names in these folders are removed as leftover links.
If `--dest-dir` itself holds a `manifest.json`, the run stops.
Pass the folder above it, or delete the old output.

## Related guides

- [integration.md](integration.md): broader parent-project
  integration patterns.
- [errors.md](errors.md): how producer diagnostics are surfaced.
