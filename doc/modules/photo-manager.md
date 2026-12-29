# Photo Manager Module

## Overview

The `normpic/manager/photo_manager.py` module provides complete photo collection organization workflow orchestration.

## Main Function

### `organize_photos(source_dir, dest_dir, collection_name, collection_description=None, dry_run=False, force=False, leftover_callback=None)`

**Purpose**: End-to-end photo organization workflow

**Process**:
1. Stops if the source and destination directories are the same
2. Updates the source manifest via `update_source_manifest()`
3. Discovers photos in source directory (jpg, jpeg, png, heic, webp)
4. Extracts EXIF and camera metadata via `normpic/util/exif.py`
5. Orders photos with burst preservation via `_order_photos_with_burst_preservation()`
6. Generates standardized filenames via `normpic/template/filename.py`
7. Stops if two different photos would get the same filename
8. Stops if a file or folder has a filename that a photo needs
9. Creates missing symlinks and replaces wrong ones
10. Generates and saves the copy manifest via `normpic/serializer/manifest.py`
11. Removes leftover symlinks

A dry run changes no symlinks and writes nothing to the source directory.
[Manifest Operations](manifest.md) describes both manifests.
[Filesystem Operations](filesystem.md) describes the symlinks.

`leftover_callback` is called once, at the end of the run.
It gets the sorted filenames of the leftover links that were removed.
In a dry run it gets those that a normal run would remove.

**Returns**: `Manifest` object with organized photo information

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