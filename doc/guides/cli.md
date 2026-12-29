# NormPic CLI Usage Guide

## Overview

NormPic provides a command-line interface for
organizing photo collections using JSON configuration files.

>**⚠️ Note**: This CLI is in rapid development and will change significantly.
>This guide will need frequent updates.

## Installation

Install from git as a tool, which puts `normpic` on your PATH:

```bash
uv tool install git+https://github.com/marcus-grant/normpic@v0.1.1
```

Three invocation forms, all equivalent:

```bash
normpic --help
python -m normpic --help
uv run python -m normpic --help
```

The console script is the normal form.
Use `python -m normpic` from a pinned install when a consumer
pipeline needs the module path rather than a PATH lookup.

## Basic Usage

```bash
# Organize photos using default config (./config.json)
normpic

# Use custom config file
normpic --config /path/to/my-config.json

# Dry run (no symlinks, nothing written to the photo folder)
normpic --dry-run

# Verbose output
normpic --verbose

# Hash every photo again (ignore stored hashes)
normpic --force

# Override configuration with CLI arguments
normpic --source-dir /path/to/photos --dest-dir /path/to/output \
  --collection-name "my-photos"

# Mix config file and CLI overrides
normpic --config my-config.json --collection-name "override-name"
```

## CLI Configuration Options

The following CLI options override configuration file and environment variables:

### --source-dir

Override source directory containing original photos.

```bash
normpic --source-dir /path/to/raw/photos
```

### --dest-dir

Override destination directory for organized photos.

```bash
normpic --dest-dir /path/to/organized/photos
```

It may not be the source directory.

### --collection-name

Override collection name used in generated filenames.

```bash
normpic --collection-name "wedding-2024"
```

## Configuration Precedence

CLI arguments have the highest precedence and override all other configuration sources:

1. **Default values** (lowest)
2. **Configuration file** (--config)
3. **Environment variables** (NORMPIC_*)
4. **CLI arguments** (highest)

```bash
# Example: CLI argument overrides config file
# config.json contains: "collection_name": "from-file"
# ENV: NORMPIC_COLLECTION_NAME="from-env"
# CLI: --collection-name "from-cli"
# Result: "from-cli" is used
```

## Configuration File

Create a `config.json` file in your project directory:

```json
{
  "collection_name": "wedding-photos",
  "source_dir": "/path/to/raw/photos",
  "dest_dir": "/path/to/organized/photos",
  "collection_description": "John and Jane's Wedding",
  "timestamp_offset_hours": 0,
  "force_reprocess": false
}
```

## Basic Workflow Example

1. **Prepare photos**: Place all photos in a source directory
2. **Create config**: Write a `config.json` file specifying source and destination
3. **Test first**: Run with `--dry-run --verbose` to preview results
4. **Organize**: Run without flags to create organized symlinks and manifest

```bash
# Preview what will happen
normpic --config wedding-config.json --dry-run --verbose

# Actually organize the photos
normpic --config wedding-config.json --verbose
```

## CLI Flags

| Flag | Description | Default |
|------|-------------|---------|
| `--config PATH` | Path to configuration file | `./config.json` |
| `--dry-run` | Generate manifest without changing symlinks | False |
| `--verbose` | Show detailed processing information | False |
| `--force` | Hash every photo again, ignoring stored hashes | False |
| `--help` | Show help message | - |

A normal run keeps a source manifest, `manifest.json`, in the photo folder.
It is updated on every run.
`--dry-run` writes nothing to the photo folder.
It writes only `manifest.dryrun.json`, in the output folder.
See [modules/README.md](../modules/README.md) for the manifest details.

## Output

NormPic displays a summary after processing:

```txt
Processed 42 pics, 3 warnings, 0 errors
```

A run also removes the photo links in the output folder that its manifest
does not name, such as the link of a deleted photo.
When there are any, it prints one more line:

```txt
Removed 2 leftover links
```

A dry run removes none and prints this instead:

```txt
Would remove 2 leftover links
```

In verbose mode, you'll see:

- Configuration loading details
- Source and destination directories
- Collection name and description
- Processing progress
- The filename of each leftover link
- Manifest file location

## Future Development

- Additional output formats
- Batch processing multiple collections
- Integration with cloud storage
- Advanced filtering options

This guide will be updated as the CLI evolves.
