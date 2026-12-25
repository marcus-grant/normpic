# Photo Manager Module

## Overview

The `normpic/manager/photo_manager.py` module provides complete photo collection organization workflow orchestration.

## Main Function

### `organize_photos(source_dir, dest_dir, collection_name, collection_description=None, dry_run=False, force=False)`

**Purpose**: End-to-end photo organization workflow

**Process**:
1. Updates the source manifest via `update_source_manifest()`
2. Discovers photos in source directory (jpg, jpeg, png, heic, webp)
3. Extracts EXIF and camera metadata via `normpic/util/exif.py`
4. Orders photos with burst preservation via `_order_photos_with_burst_preservation()`
5. Generates standardized filenames via `normpic/template/filename.py`
6. Stops if two different photos would get the same filename
7. Creates symlinks in destination directory
8. Generates and saves the copy manifest via `normpic/serializer/manifest.py`

A dry run creates no symlinks and writes nothing to the source directory.
[Manifest Operations](manifest.md) describes both manifests.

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