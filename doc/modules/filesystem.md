# Filesystem Operations

## Overview

NormPic performs minimal filesystem operations, primarily focused on symlink creation. This document covers the current filesystem interactions.

## Symlink Operations

The output folders are `original/` and each class folder of the run.
After a successful run, the photo links in an output folder are exactly the
ones its copy manifest names.
Each one points at the photo in the current photo folder, or at the supplied
file in its `--rendition` folder.
The code is in `normpic/manager/output.py`.

### Creating and Replacing Links

```python
# folder.links holds (resolved photo, link path) for every photo.
for folder in folders:
    _refuse_taken_folder(folder.path)
    _refuse_taken_filenames(folder.links)

for folder in folders:
    for source_resolved, dest_path in folder.links:
        if not _links_to(dest_path, source_resolved):
            replace_symlink(source_resolved, dest_path)
```

- Every photo in the copy manifest is checked, not only new ones.
- A missing link is created, and its photo keeps its filename.
- A link that points anywhere else is replaced.
  - This happens when the photo folder moved or was copied.
  - It also happens when a file was renamed inside the photo folder.
  - A broken link counts too.
- A link that is already right is left untouched.
- The new link is renamed over the old one, so the filename is never missing.
- Links are absolute paths.
- The original photos are never changed.

A file or folder with a filename that a photo needs stops the run.
The error names it.
This happens before any link changes and before any copy manifest is written,
in every output folder.
A dry run stops with the same error.

### Removing Leftover Links

Leftover links are removed after every copy manifest is written.
A leftover link meets all of these:

- it is a symlink directly inside an output folder;
- it has a supported photo extension, in any case;
- the new copy manifest does not name it.

So a link that no earlier manifest named is removed too.

These are never removed:

- the file a link points to;
- a regular file or a folder;
- anything in a subfolder;
- a link without a photo extension.

A run that fails before the copy manifest is written removes nothing.
A dry run removes nothing, and reports what a normal run would remove.

No output folder may be the photo folder or a `--rendition` folder.
Photos that are symlinks themselves could be removed there.
The run stops before it writes anything.

### Directory Structure

```
source/                          # Original photos
|-- manifest.json                # Source manifest
|-- IMG_001.jpg
|-- IMG_002.jpg
`-- IMG_003.jpg

destination/
`-- original/
    |-- manifest.json            # Copy manifest
    |-- wedding-25-11-07T103045-r5a.jpg -> /full/path/to/source/IMG_001.jpg
    `-- wedding-25-11-07T103047-r5a.jpg -> /full/path/to/source/IMG_002.jpg
```

## File Format Support

### Supported Extensions

Case-insensitive matching:

- `.jpg`, `.jpeg` - JPEG images
- `.png` - PNG images  
- `.heic` - iPhone HEIC format
- `.webp` - WebP images

### File Discovery

```python
from normpic.util.filesystem import PHOTO_EXTENSIONS

source_photos = []

for file_path in source_dir.iterdir():
    if file_path.is_file() and file_path.suffix.lower() in PHOTO_EXTENSIONS:
        source_photos.append(file_path)
```

**Characteristics:**

- Flat directory scanning only (no recursion)
- Filters by file extension
- Ignores non-photo files
- Processes files in directory iteration order

## Path Handling

### Source Directory Validation

```python
def validate_paths(self) -> None:
    source_path = Path(self.source_dir)
    dest_path = Path(self.dest_dir)
    
    if not source_path.exists():
        raise ValueError(f"Source directory does not exist: {source_path}")
        
    if not source_path.is_dir():
        raise ValueError(f"Source path is not a directory: {source_path}")
    
    # Create destination directory if it doesn't exist
    dest_path.mkdir(parents=True, exist_ok=True)
```

### Path Resolution

- Source paths are resolved to absolute paths for symlinks
- Destination directories created recursively if needed
- Nothing but the source manifest is written to the source directory

## Filesystem Utilities Module

The `normpic/util/filesystem.py` module provides low-level filesystem operations for photo organization.

### Symlink Operations

#### `create_symlink(source, destination, atomic=True, progress_callback=None)`

Creates symlinks with atomic operations by default:

```python
from normpic.util.filesystem import create_symlink

# source is the real file; link is where the symlink is created
source = source_dir / source_pic.relative_path
link = dest_dir / pic.relative_path

# Basic usage
create_symlink(source, link)

# With progress reporting
def progress_handler(message):
    print(f"Progress: {message}")

create_symlink(source, link, progress_callback=progress_handler)

# Non-atomic operation (faster but not crash-safe)
create_symlink(source, link, atomic=False)
```

**Features:**

- **Atomic operations**: Uses temporary file + rename for crash safety
- **Progress reporting**: Optional callback for UI integration
- **Parent directory creation**: Creates destination directories as needed
- **Error handling**: Clear exceptions for missing sources or existing destinations

#### `replace_symlink(source, destination)`

Makes `destination` a symlink to `source`, in place of any older symlink:

```python
from normpic.util.filesystem import replace_symlink

replace_symlink(source, link)
```

- It makes a temporary link and renames it over `destination`.
- The caller checks first that `destination` is not a file or a folder.
- `photo_manager.py` uses this one, because `create_symlink` refuses a
  destination that exists.

#### `validate_symlink_integrity(symlink_path)`

Validates symlink targets exist:

```python
from normpic.util.filesystem import validate_symlink_integrity

is_valid = validate_symlink_integrity(symlink_path)
# Returns True if symlink exists and points to valid file
```

#### `detect_broken_symlinks(directory, progress_callback=None)`

Recursively finds broken symlinks with performance optimizations:

```python
from normpic.util.filesystem import detect_broken_symlinks

# Basic usage
broken_links = detect_broken_symlinks(dest_directory)
for broken_link in broken_links:
    print(f"Broken symlink: {broken_link}")

# With progress reporting for large directories
def scan_progress(scanned, total):
    print(f"Scanned {scanned}/{total} items")

broken_links = detect_broken_symlinks(dest_directory, progress_callback=scan_progress)
```

**Enhanced Features:**

- **Progress reporting**: Callback with scanned count and total items
- **Permission error handling**: Gracefully skips inaccessible files/directories
- **Performance optimization**: Two-pass scanning for accurate progress tracking

#### `scan_directory_symlinks(directory, progress_callback=None)`

Comprehensive directory analysis with file type categorization:

```python
from normpic.util.filesystem import scan_directory_symlinks

# Basic directory analysis
results = scan_directory_symlinks(directory)
print(f"Valid symlinks: {len(results['valid'])}")
print(f"Broken symlinks: {len(results['broken'])}")
print(f"Regular files: {len(results['regular_files'])}")
print(f"Directories: {len(results['directories'])}")

# With detailed progress reporting
def detailed_progress(status, current, total):
    print(f"{status} {current}/{total}")

results = scan_directory_symlinks(directory, progress_callback=detailed_progress)
```

**Return Format:**

```python
{
    'valid': [Path, ...],      # Working symlinks
    'broken': [Path, ...],     # Broken symlinks  
    'regular_files': [Path, ...], # Regular files
    'directories': [Path, ...]     # Subdirectories
}
```

#### `batch_validate_symlinks(symlinks, progress_callback=None)`

Efficient batch validation of multiple symlinks:

```python
from normpic.util.filesystem import batch_validate_symlinks

symlinks = [path1, path2, path3]

# Basic batch validation
results = batch_validate_symlinks(symlinks)
for symlink_path, is_valid in results.items():
    if not is_valid:
        print(f"Broken: {symlink_path}")

# With progress tracking
def validation_progress(completed, total):
    print(f"Validated {completed}/{total} symlinks")

results = batch_validate_symlinks(symlinks, progress_callback=validation_progress)
```

### File Hash Computation

#### `compute_file_hash(file_path, chunk_size=65536, progress_callback=None)`

Optimized BLAKE3-120 hash computation via the b3c32 library:

```python
from normpic.util.filesystem import compute_file_hash

# Basic usage
file_hash = compute_file_hash(file_path)

# With progress reporting for large files
def hash_progress(bytes_read, total_size):
    percent = (bytes_read / total_size) * 100
    print(f"Hashing: {percent:.1f}%")

file_hash = compute_file_hash(file_path, progress_callback=hash_progress)

# Custom chunk size for performance tuning
file_hash = compute_file_hash(file_path, chunk_size=1024*1024)  # 1MB chunks
```

**Optimizations:**

- **64KB default chunks**: Optimal for most file sizes and storage types
- **Progress reporting**: Callback for long-running operations
- **Large file handling**: Efficient memory usage for multi-GB files
- **Configurable chunk size**: Tunable for specific performance requirements

## Current Limitations

1. **No recursion**: Photo manager only scans immediate source directory
2. **No nested structure handling**: Flat organization only  
3. **No file metadata preservation**: Only EXIF data extracted

## Filesystem Utilities vs Photo Manager

The filesystem utilities provide low-level operations, while photo manager provides high-level workflow:

| Component | Responsibility |
|-----------|---------------|
| `normpic/util/filesystem.py` | Atomic symlinks, hash computation, broken link detection |
| `normpic/manager/photo_manager.py` | The whole run, link checks included |

## Future Enhancements

**Recursive Directory Scanning:**

```python
def find_photos_recursive(source_dir: Path) -> List[Path]:
    """Recursively find photos in directory tree."""
    pass
```

**Flat Structure Validation:**

```python
def warn_nested_structure(source_dir: Path) -> List[str]:
    """Warn if source directory contains nested subdirectories."""
    pass
```

## Error Handling

### Permission Errors

```python
try:
    replace_symlink(source.resolve(), link)
except PermissionError:
    logger.error(f"Permission denied creating symlink: {link}")
except OSError as e:
    logger.error(f"Failed to create symlink: {e}")
```

### Path Validation Errors

- Source directory doesn't exist
- Source path is a file, not directory  
- Destination directory not writable
- Symlink target becomes invalid

## Testing Approach

Current filesystem operations are tested with:

- Real temporary directories (`tempfile.TemporaryDirectory`)
- Real file creation and symlink operations
- Path validation with actual filesystem checks

No mocking of filesystem operations in main test suite for integration confidence.

## Security Considerations

- Symlinks use absolute paths to prevent relative path issues
- No modification of source files (read-only approach)
- Destination directory creation respects user permissions
- No following of existing symlinks during source scanning

