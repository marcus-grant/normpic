# NormPic Development Changelog

Entries for post-v0.1.0 development.
Each entry filed under a date header with the branch that produced it.

## 2026-12-30

### ft/rendition

- Made `--dest-dir` the collection's folder.
  - Links and `manifest.json` for the photos go in `original/`.
  - A folder that holds a `manifest.json` itself has the old layout, and
    the run stops.
- Added `--rendition CLASS=DIR` for `display`, `preview` and `thumb` files.
  - A supplied file pairs with the original of the same filename, without
    the extension.
  - It is published in `CLASS/` under its original's name, with its own
    extension.
  - Its manifest entry has its own hash, size and mtime, and the time and
    camera of its original.
  - Any file that cannot be paired stops the run before anything is written.
- Stopped a run that leaves out a class published earlier.
- Named each leftover link with its folder in `--verbose` output.

## 2026-12-29

### fix/leftover-links

- Made the photo links in the output folder match its manifest.
  - A missing link is created, and its photo keeps its filename.
  - A link that points somewhere else is replaced in one step.
  - So a moved or copied photo folder no longer needs a manual cleanup.
- Removed leftover photo links after each successful run.
  - The command prints how many, and `--verbose` prints their filenames.
  - Files, folders, subfolders and links to other formats always stay.
- Stopped the run when a file or folder is in the way of a photo link.
- Refused one folder as both photo folder and output folder.
- Made a dry run start from `manifest.json`.
  - It shows the filenames and leftover links of a normal run.

## 2026-12-25

### fix/source-manifest

- Brought the source manifest up to date on every run.
  - A photo added or edited after the first run used to stop the next one.
  - Only the files in the photo folder decide which entries it holds.
  - Unchanged photos keep their stored hash, and `--force` hashes them again.
  - The file is written only when an entry changed.
- Made a dry run write nothing to the photo folder.
- Recorded EXIF time, time source and camera in the source manifest.
  - Entries from older versions gain them on the next run.
- Left a blank camera tag out of both manifests, where it stopped the run.
- Stopped the run when two different photos would get the same filename.
- Added a test that guards the EXIF fields of the copy manifest.
- Described the source manifest in `doc/modules/manifest.md`.
  - Corrected the docs that said normpic records GPS.

### chr/per-pr-review

- Isolated the test suite from `NORMPIC_*` variables in the shell.
  - Added CLI tests for the config file, the variables and their order.
- Added `just setup`, which activates the git hooks in `hook/`.
  - Added a pre-commit hook that refuses `main` and runs `just check`.
  - Made the commit-msg hook ignore lines that git strips.
  - The suite fails in a clone where the hooks are not active.
- Added the schema check to `just check`.
- Ignored `.claude/`, and stopped pytest from searching dot folders.
- Added CI on GitHub Actions for every branch except `main`.
  - Added `script/check_message.py`, which checks each new commit message.
- Added `doc/QA.md`.
  - Moved quality assurance and per-commit review there, rules unchanged.
  - Described per-PR review as a second workflow.

## 2026-08-24

### Planning

- Consolidated the dry-run side effects and source-manifest EXIF
  gaps into one TODO item, placed first.
  They compound: a stray source manifest lacking the optional fields
  reads as a copy manifest produced by a broken producer, and a
  consumer reported exactly that.
  Verified against the wedding collection: copy manifests carry
  `timestamp`, `timestamp_source` and `camera` on 645 of 645
  records, all `timestamp_source: exif`; source manifests carry
  none.
- Added a regression guard to that item asserting the copy path
  populates those fields, since the gap was found by inspecting a
  manifest by hand rather than by a failing test.
- Dropped the `original_filename` TODO item.
  The field is unpopulated because relating renditions to originals
  is an open scope question, not because the implementation is
  missing.
- Recorded identity, provenance and collection-level claims as one
  ROADMAP entry under contract extensions.

## 2026-08-14

### fix/cli-entry

- Moved `cli/main.py` to `normpic/cli.py`, inside the package.
  The CLI was excluded from the distribution by `packages.find`,
  so `uv tool install` exposed no executable.
- Added `normpic/__main__.py` for `python -m normpic`.
- Declared the `normpic` console script in `[project.scripts]`.
- Deleted the root `main.py` shim and repointed
  `script/performance_test.py` at `python -m normpic`.
- Corrected `doc/architecture/package-structure.md` and documented
  installation and all invocation forms in `doc/guides/cli.md`.
- Moved `schema/` to `normpic/schema/` so it ships with the package.
  The installed CLI crashed on a missing schema file, since the root
  `schema/` directory was never part of the distribution.
- Repointed all schema path resolution at the package location:
  the serializer, the test helper's exported `SCHEMA_PATH`, and
  `script/check_schema.py`.
- Verified from a real `uv tool install`: the `normpic` executable
  runs and loads the schema from the installed package.

## Archive

- [changelog-v0.1.0.md](changelog-v0.1.0.md): development through v0.1.0 release.
