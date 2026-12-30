# Error Handling Guide

## Overview

NormPic handles per-file problems gracefully so photo processing
continues even when individual files have issues.
Diagnostics are emitted to the producer's runtime logs, not written
into the manifest.
The manifest is contract-pure: it describes only the collection's
pics and carries no error, warning, or status fields.
See [manifest-contract.md](../architecture/manifest-contract.md).

## Error categories and severity

Errors have intrinsic severity based on type.

### Info level

Files intentionally skipped; processing continues normally.

- `unsupported_format`: format not processed (e.g. `.pdf`, `.txt`,
  `.cr2`).
  Common in mixed-content directories.

### Warning level

Individual-file problems that do not stop overall processing.

- `corrupted_file`: corrupted or invalid image data.
  The file is skipped and processing continues.
- `exif_error`: EXIF extraction failed.
  NormPic falls back to a filesystem timestamp; the file may still be
  processed with reduced metadata accuracy.

### Error level

Serious issues that may halt processing.

- `filesystem_error`: permission denied, disk full, or I/O error.
  May indicate a broader system problem.
- `validation_error`: manifest or configuration validation failure.
  Processing typically cannot continue.

## Where diagnostics go

Diagnostics are written to the producer's logs at runtime.
They are not serialized into the manifest, and there is no
`errors`, `warnings`, or `processing_status` field in the manifest
schema.
A structured diagnostics sidecar may be added in a future version;
until then, the live log is the record.
See the anticipated-additions list in
[manifest-contract.md](../architecture/manifest-contract.md).

## Troubleshooting common issues

### "Permission denied"

- Check file and directory permissions.
- Ensure NormPic can read the source directory.
- Ensure NormPic can write the destination directory.
- Ensure NormPic can write the source directory.
  It keeps the source manifest there.
  A dry run writes nothing to it.
- The same holds for each `--rendition` folder.

### "would get the same filename"

- Two different photos have the same time and the same camera code.
  This can happen when a photo is added after its neighbor was published.
- The message names the filename and both original files.
- The run stops before it changes links or writes the copy manifests.

### "a file or folder is in the way"

- Something that is not a link has a filename that a photo needs.
  - Or something that is not a folder has the name of a class folder.
- The message names it.
- NormPic replaces links only, so move or delete it yourself.
- The run stops before it changes links or writes the copy manifests, in
  every folder.

### "are the same folder"

- `source_dir` is `dest_dir`, or `original/` or a class folder inside it,
  perhaps through a symlink.
- Choose another output folder.
- The run stops before it writes anything.

### "so it has the old layout"

- The folder given as `dest_dir` holds a `manifest.json` itself.
- Pass the folder above it, or delete the old output.
- The run stops before it writes anything.

### "unknown rendition class", "is not CLASS=DIR" or "is given twice"

- `--rendition` takes `CLASS=DIR`, once for each class.
- CLASS is `display`, `preview` or `thumb`.
- The run stops before it writes anything.

### A rendition folder is refused

The message names the class and the folder, and says one of these:

- "does not exist".
- "holds no photos".
  - It has no file with a supported photo extension.
  - Check that the drive holding it is mounted.
- "is also the photo folder", or also another class's folder.
- "is also an output folder".
  - `dest_dir`, `original/` and the class folders are output folders.

The run stops before it writes anything.

### "cannot pair the files in"

The message names up to ten problems for each class, and counts the rest:

- "no original for": a supplied file has no original of the same filename.
- "supplied files with one filename": two supplied files differ only by
  extension.
- "matches": a supplied file has two or more originals.

Rename or remove the files, then run again.
The run stops before it writes anything.

### "holds a manifest.json, so it is published"

- A class folder was published by an earlier run, and this run has no
  `--rendition` for it.
- Pass `--rendition CLASS=DIR`, or delete the class folder.
- The run stops before it writes anything.

### "names that differ only by extension"

- Two originals would be published under names that only their extension
  keeps apart, and one of them has a supplied file.
- A supplied file has its own extension, so it could take the other's name.
- The message names both original files.
- The run stops before it changes links or writes the copy manifests.

### "Corrupted file" warnings

- Files may be incomplete downloads.
- Re-download or recover from backup.
- Files are safely skipped; processing continues.

### "EXIF error" with fallback

- The file is processed using a filesystem timestamp instead.
- Temporal ordering may be less accurate.
- Repair EXIF data if accuracy is critical.

### Repeated "unsupported_format" messages

- Normal in directories with mixed file types.
- Point `source_dir` at a photo-only directory.
- Consider pre-filtering the source directory.

## Future enhancements

- CLI commands to filter and analyze diagnostics by type.
- A structured diagnostics sidecar alongside the manifest.
- Integration with photo-repair tools.