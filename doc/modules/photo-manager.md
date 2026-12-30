# Photo Manager Module

## Overview

The `normpic/manager/photo_manager.py` module provides complete photo collection organization workflow orchestration.

## Main Function

### `organize_photos(source_dir, dest_dir, collection_name, ...)`

The other arguments, all optional:

- `collection_description=None`
- `dry_run=False`
- `force=False`
- `report_callback=None`
- `rendition=None`, a `{class: folder}` mapping of supplied files

**Purpose**: End-to-end photo organization workflow

**Process**:
1. Stops if the source directory is an output folder, or `dest_dir` has
   the old layout
2. Checks and pairs the `rendition` folders via
   `normpic/manager/rendition.py`, and stops if a published class has none
3. Updates the source manifest via `update_source_manifest()`
4. Discovers photos in source directory (jpg, jpeg, png, heic, webp)
5. Extracts EXIF and camera metadata via `normpic/util/exif.py`
6. Orders photos with burst preservation via
   `_order_photos_with_burst_preservation()`
7. Generates standardized filenames via `normpic/template/filename.py`
8. Stops if two different photos would get the same filename
9. Builds the manifest of each class, and updates the source manifest in
   each supplied folder
10. Writes `original/` and the class folders via `write_outputs()` in
    `normpic/manager/output.py`

`write_outputs()` finishes each step in every folder before the next:

1. Stops if anything is in the way of a folder or link
2. Creates missing symlinks and replaces wrong ones
3. Saves the copy manifests via `normpic/serializer/manifest.py`
4. Removes leftover symlinks

A dry run changes no symlinks and writes nothing to the source directory or
the supplied folders.
[Manifest Operations](manifest.md) describes the manifests.
[Filesystem Operations](filesystem.md) describes the symlinks.

`report_callback` is called once, at the end of the run, with a `RunReport`
from `normpic/model/report.py`:

- `leftover_links` holds `folder/filename` of each leftover link removed.
  - In a dry run it holds those that a normal run would remove.
- `pairings` holds, for each class, how many of the photos have a file.

**Returns**: `Manifest` object of the originals

## Core Ordering Functions

### `_order_photos_with_burst_preservation(pics_data)`

**Purpose**: Main ordering algorithm preserving camera burst sequences

**Algorithm**:
- Groups photos by main timestamp (ignoring microseconds)
- For single-camera groups: maintains temporal order
- For multi-camera groups: groups by camera to prevent burst interleaving
- Orders camera groups by earliest photo's full timestamp

### `_order_photos_temporally(pics_data)`

**Purpose**: Basic temporal sorting with subsecond precision

**Sort Priority**:
1. EXIF timestamp availability
2. Full timestamp + subsecond precision  
3. Subsecond data availability
4. Filename lexical order

## Key Design Decisions

- **Burst Preservation**: Canon burst [A1,A3,A5] stays together despite iPhone [B2,B4] chronologically interrupting
- **Graceful Degradation**: Falls back to filename ordering when EXIF unavailable
- **Symlink Strategy**: Preserves originals while creating organized access layer
- **Schema Validation**: All manifests are JSON Schema validated

## Module Dependencies

- `normpic/util/exif.py` - EXIF extraction
- `normpic/template/filename.py` - Filename generation  
- `normpic/serializer/manifest.py` - JSON serialization
- `normpic/model/manifest.py` - Data structures