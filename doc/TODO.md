# NormPic TODO

## Current Status: v0.1.2, the guest gallery

The guest gallery work ships as v0.1.2 and keeps the manifest format.
v0.2 is EXIF editing and comes after it.
Other ideas wait in [ROADMAP.md](ROADMAP.md).
Any contract change lands in
[architecture/manifest-contract.md](architecture/manifest-contract.md),
which holds the frozen v0.1 contract.

## Critical Reference Documents

Authoritative planning artifacts for v0.1:

- [Manifest Contract](architecture/manifest-contract.md): the durable
  v0.1 contract.
- [Conformance Requirement](architecture/conformance.md): defines the
  fixture spec all implementations must satisfy to claim v0.1
  conformance.
- `normpic/schema/v0.1.0.json`: machine-readable schema artifact.
- `test/fixture/conformance/`: fixtures implementing the conformance
  spec.
  Built per Phase B.
- [Schema Versioning](architecture/schema-versioning.md):
  implementation-side migration mechanics (distinct from the
  contract).
- [ROADMAP.md](ROADMAP.md): future planning.
- [CHANGELOG.md](CHANGELOG.md): development history;
  earlier releases archived alongside.

## Development rules

See [CONTRIBUTE.md](CONTRIBUTE.md) for TDD, the quality gate, commits
and documentation discipline.
See [QA.md](QA.md) for quality assurance and the review workflows.
Domain rules specific to normpic, not covered there:

- Lazy processing by default: skip unchanged pics.
- Warnings continue; errors stop.

## Tasks

### Guest gallery: identity, ignore list and renditions

Scope for a gallery of photos collected from many guests and cameras.
It ships as v0.1.2, and the manifest format does not change.
Each change gets its own plan and branch.

Settled:

- Identity comes from the original files only.
  - A collection normally has one source folder.
  - Its files are the originals, whatever their quality.
  - normpic runs once per collection.
- Every filename carries a short b3c32 content-hash code, such as ABC123.
  - The code comes from the original file.
  - Adding photos never renames the ones already published.
  - The live wedding gallery is renamed once.
  - Its links to single photos change, which is accepted.
- `--ignore-file PATH` names a plain-text file with one code per line.
  - Blank lines and lines that start with `#` are skipped.
  - A code is matched against the full hash.
  - A code that matches more than one photo is refused.
  - A code that matches no photo is an error that names the code.
- An ignored photo is never treated as removed.
  - It stays in the photo folder and in the source manifest.
  - Only its published output goes.
  - A removed photo is one whose file is gone from the photo folder.
  - Taking its code off the ignore list restores it under the same name.
- `--rendition CLASS=DIR` declares a folder of supplied renditions.
  - It can be repeated, and only a few collections need it.
  - CLASS is `display`, `preview` or `thumb`.
  - A supplied file pairs with the original of the same filename stem.
  - An original without a supplied file is normal.
  - A supplied file without an original is an error that names the file.
  - Ignoring an original drops its supplied renditions too.
- Each class has its own manifest, in today's format.
  - A supplied file gets the filename stem of its original, code included.
  - Only the extension may differ.
  - A photo that is not in a class's manifest had no supplied file.
  - Galleria reads supplied `display` files only, for now.
- `--dest-dir` will name the collection's folder.
  - Originals go in `original/`, with `original/manifest.json`.
  - Each supplied class goes in `CLASS/`, with `CLASS/manifest.json`.
- Byte-identical originals are listed once, and the others are reported.
  - Which one is listed must not change between runs.
- The source manifest gets a filename other than `manifest.json`.
  - So no consumer can mistake it for the copy manifest.
  - The files already in photo folders need a plan.
- Photos with no usable time sort last.
  - Today `normpic/template/filename.py` names them from the current time.
  - `normpic/manager/photo_manager.py` does the same in two places.
  - So two runs give the same photo two different names.

POTENTIALLY PROBLEMATIC decision, to be documented in these terms:

- Names come from the raw reported time plus the hash code.
- They never come from a corrected time.
- So sort order no longer follows filenames.

Deferred:

- Whether normpic should read GPS from photos.
  - It never has, and no consumer uses it.
- Whether published originals keep the GPS location in their EXIF data.
  - They are published unchanged, so today they do.
- Perceptual hashing, tags, comments and per-camera clock offsets.

### EXIF editing: a discussion to hold

This is v0.2, after the guest gallery.
It starts with a discussion with the maintainer.
Nothing is planned or designed before that.

- It likely changes the manifest contract.
- It may change filenames.
- Its first known use is the timezone offset of the wedding photos.
  - See marcustack's `doc/ecosystem.md`.
  - The section is "Wedding gallery: EXIF timezone offset".

### Honor NORMPIC_CONFIG_PATH in the CLI

`doc/guides/environment-variables.md` says that `NORMPIC_CONFIG_PATH`
selects the config file.
The command ignores it and reads only `--config` or `./config.json`.

- [ ] Branch `fix/config-path-env` from main.
- [ ] Failing test: `NORMPIC_CONFIG_PATH` alone selects the config file.
- [ ] Test: `--config` beats `NORMPIC_CONFIG_PATH`.
- [ ] Make the command read the variable.

### Handle truncated JPEG files

A truncated JPEG can stop the run with an `AttributeError`.
One bad file should be reported and skipped, as other corrupt files are.

- [ ] Branch `fix/truncated-jpeg` from main.
- [ ] Failing test: a truncated JPEG among good photos is reported.
- [ ] Failing test: the good photos are still processed.
- [ ] Handle the error where EXIF is read.

### Clean up the manager modules

`organize_photos` in `normpic/manager/photo_manager.py` is 162 lines
covering source manifest resolution, directory walking, change
detection, hashing, ordering, symlink creation, and manifest writing.
`ManifestManager` mixes manifest I/O with reprocessing decisions and
carries dead methods.
Pure refactor: no behavior change, suite green at every commit.

- [ ] Branch `ref/clean-manager-modules` from main.
- [ ] Delete `needs_reprocessing`, `config_affects_reprocessing`, and
      `destination_file_missing`; no production caller exists for any
      of them.
      Confirm each before deleting.
- [ ] Delete `ManifestManager.compute_file_hash`; it duplicates the
      function in `normpic/util/filesystem.py` and is called only from
      tests.
      Redirect those tests to the util function.
- [ ] Extract source photo discovery from `organize_photos` (walk plus
      extension filter).
- [ ] Extract change detection (stat-skip plus hash reuse).
- [ ] Extract symlink creation.
- [ ] Extract manifest writing.
- [ ] `organize_photos` reduces to orchestration over the extracted
      functions.
- [ ] Full gate green at each commit.

### Write the copy manifest atomically

The copy manifest is serialized and written directly in
`normpic/manager/photo_manager.py` rather than through
`ManifestManager.save_manifest`, so it misses the temp-file-then-rename
path the source manifest gets.
An interrupted write can leave a partial manifest on disk.
marcustack's stage contract requires output atomicity.

- [ ] Branch `fix/atomic-copy-manifest` from main.
- [ ] Failing test: an interrupted write leaves no partial manifest.
- [ ] Route the copy manifest write through `save_manifest`.
- [ ] Confirm the dry-run manifest filename is preserved.
- [ ] Delete the ROADMAP entry.

### Stabilize pic array ordering across runs

Reported by marcustack: two runs on identical input produce manifests
whose `pic` arrays differ in order.
Content is identical once sorted by `relative_path`, with the same 645
entries and the same hashes, so this is ordering only and no photo is
lost.
Manifests cannot be diffed or byte-compared between runs.

Isolated to the cache path.
Two cold runs into fresh destinations are byte-identical; a warm run
into a populated destination reorders.
The likely cause is the reassembly of stat-skipped and reprocessed
photos in `normpic/manager/photo_manager.py`, not the temporal sort
key, which is deterministic on both branches.
Observed on the copy manifest; the source manifest is untested.

Sorting by `relative_path` before serialization would fix it, but it
would also reorder cold runs, which are currently temporal.
Whether `pic` array order is semantically meaningful or incidental is
a contract question and must be settled first.

- [ ] Read `doc/architecture/manifest-contract.md` for whether `pic`
      order carries meaning. Settle it with the maintainer if the
      contract is silent.
- [ ] Branch `fix/stable-pic-ordering` from main.
- [ ] Failing test: a warm run over a populated destination emits the
      same `pic` order as a cold run over the same input.
- [ ] Fix the reassembly order, or sort before serialization if the
      contract permits reordering cold runs.
- [ ] Failing test: the source manifest holds the same ordering
      guarantee as the copy manifest.
- [ ] Record the ordering guarantee in the contract document if one
      is established.

### Streaming file hashing

`compute_file_hash` reads the whole file into memory and delegates to
b3c32's one-shot `hash_b32`, because b3c32 exposes no incremental
hasher.
Fine at wedding-gallery scale, but it loads large originals entirely
into memory and makes remote sources impossible: a NAS file cannot be
buffered whole to be hashed.
UNBLOCKED as of b3c32 0.0.3, which added streaming. normpic is pinned
at 0.0.2.

- [x] Raise the streaming API request with the b3c32 maintainer.
- [ ] Bump the pin and migrate off `hash_b32`, which is
      backwards-compatibility only and headed for deprecation. Pick
      the current public interface against b3c32's API.
- [ ] Branch `ft/streaming-file-hash` from main once it lands.
- [ ] Restore `compute_file_hash`'s chunked read loop, delegating
      chunks to the streaming hasher.
- [ ] Restore `progress_callback`.
      The signature already carries `chunk_size` and
      `progress_callback` as accepted-but-unused params, so this is
      not a signature change.
- [ ] Re-enable `test_compute_file_hash_custom_chunk_size` and
      `test_compute_file_hash_progress_callback`.
- [ ] Delete the ROADMAP entry.

### Detect config changes that affect output

Reprocessing decisions currently key on file identity alone.
A config change that alters output (filename pattern, collection name,
symlink versus copy) leaves existing output stale while every stat and
hash check still matches, so nothing regenerates.
`ManifestManager.config_affects_reprocessing` was written toward this
and never wired up.

- [ ] Branch `ft/config-change-detection` from main.
- [ ] Decide which config fields affect output; document the list.
- [ ] Failing test: changing an output-affecting field forces
      reprocessing; changing an unrelated field does not.
- [ ] Hash the output-affecting fields and store the digest.
- [ ] Compare on run and reprocess on mismatch.

### Stale symlinks after a source move

When a collection's source folder moves, a run fails with "File
exists". A previous run left symlinks under
`pics/COLLECTION/original` and `pics/COLLECTION/display` pointing at
the old source path; the new run tries to create them again, finds
the stale ones in the way, and stops instead of replacing them.

Hit when the wedding source moved to `/opt/share/picture/wedding`.

Workaround: delete those two link trees and rerun. They hold only
normpic's links and manifests, so nothing is lost.

- [ ] Replace stale links rather than failing on them.
- [ ] Remove the link of a photo whose file is gone from the photo folder.
