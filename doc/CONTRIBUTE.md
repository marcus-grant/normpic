# Contributing to NormPic

This document is the canonical statement of how work is done in this
repository: how changes are planned, tested, committed, reviewed, and
documented.
It is the source of truth for these conventions.
Other documents (including doc/TODO.md) point here rather than
restating them, so the rules live in one place and do not drift.

## Security

This repository handles credentials for production infrastructure.
Never read shell environment variables.
Reading them risks leaking secrets into logs, command output, commits,
or generated files, and recovering from a leak means rotating live
credentials.
There is no contribution that requires reading the environment.
The single exception is a `NORMPIC_*` path variable named explicitly
by the maintainer for a specific task, such as pointing a run at a
photo collection.
Never enumerate the environment, never read a variable the maintainer
has not named, and never echo one whose value is not a path.

## Ways of working

Every change moves through the same path: plan, review, implement,
verify, submit.
Three roles participate, whoever fills them:

- Author: writes the plan, implements it, and reports a short summary
  after each commit.
- Reviewer: signs off the plan before any code is written, and runs
  quality assurance before the change is submitted.
- Maintainer: approves and performs the merge.

[QA.md](QA.md) describes the two review workflows, per-commit and per-PR,
and what each role does in them.

Plan-first is the rule.
No implementation begins before the plan is reviewed and signed off.
The plan is also the baseline that review grades against, so the
effort spent making it precise is repaid at review time.

## Planning

A change begins as a written plan: an ordered task list precise enough
that following it top to bottom produces the change and satisfies the
conventions in this document.

A well-formed plan has this shape:

- The first task is branching.
  `git checkout -b <prefix>/<slug>` from the current head, using one of
  the branch prefixes below.
- The body is a sequence of spec-then-test-then-implement cycles,
  grouped by behavior rather than by category.
  Each cycle names the spec it satisfies, the test that pins it, and
  the implementation that makes the test pass.
  Related cases for one rule stay in one cycle, because they verify a
  single boundary and a reviewer should see them together.
- Where a behavior has a known boundary or trap (an empty input, a
  leading-zero value, a null where a string is expected), the plan
  names the test that closes it.
  This is required wherever such a boundary exists,
  because a named boundary test is what allows to evaluate the plan &
  what review verifies directly.
- The plan cites the spec source each cycle satisfies
  (`doc/architecture/manifest-contract.md`,
  `doc/architecture/conformance.md`, `normpic/schema/v0.1.0.json`),
  so tests pin the documented contract, not an interpretation of it.
- The plan states scope concretely: which files change and roughly how
  much.
  A later diff that is disproportionate to this is a signal of drift.
- The change closes with two commits by default: a `Doc:` commit for
  any reference documentation the work added, changed, or invalidated,
  then a `Pln:` commit updating `doc/TODO.md`, `doc/CHANGELOG.md`, and
  `doc/ROADMAP.md`.
  Either is skipped when the change genuinely touched nothing in its
  scope, but both are the default and their absence should be
  deliberate.
  The `Pln:` commit is last, leaving the change ready to submit.

When a planned change is recorded in doc/TODO.md, it takes the same
shape: a branch-named section, a short framing of the work, an ordered
task list that opens with the branch task, runs the cycles through the
middle, and closes with the Doc and Pln commits described above.
A reader should be able to execute the section without reconstructing
the plan.

## Test-driven development

Test-driven development is the default discipline for any change that
alters behavior.

At the keyboard the rhythm is red, green, refactor: write a failing
test, make it pass, then improve the code with the test still green.
This is a working rhythm, not a commit boundary.
A single commit may contain several closely related cycles when they
form one coherent piece of work.

Build one behavior at a time, in small steps with clear logical breaks.
Run the relevant tests immediately after each testable addition.
Broken code is never committed: every commit leaves the suite green.

The conformance fixtures under test/fixture/conformance/ are a
language-agnostic artifact.
They are exercised through the Python suite today, but they are meant
to validate against normpic/schema/v0.1.0.json directly so that other
implementations can run them.
Do not bake Python-only assumptions into a fixture.

## Commits and branches

### The pre-commit quality gate

Before every commit, all applicable checks must pass.
For the Python code today, in this order:

1. `uv run ruff check`
2. `uv run pyright`
3. `uv run python script/check_schema.py`
4. `uv run pytest` (the full suite, not a single file)

All four are enforced now; the tree is green under each.
When code in another language lands, that code's own checks join the
gate and must also pass.

`just check` runs these four in this order.
The list above is the definition; the recipe follows it, so a change
here requires the same change in the Justfile.

Use `uv run`, not a bare interpreter, or `just` which wraps it.
Run a focused file with `uv run pytest test/unit/test_name.py -v`
during development, but always run the full suite before committing.

### Git hooks and CI

`just setup` activates the git hooks in `hook/`.
Run it once in each clone; it is safe to run again.
Git worktrees of that clone share the setting.
The test suite fails in a clone where the hooks are not active.

- `pre-commit` guards the commit itself:
  - It refuses a commit while `main` is checked out.
  - Otherwise it runs `just check` and refuses the commit if that fails.
- `commit-msg` checks the message format:
  - It ignores lines that start with "#".
  - Never start a line of a message with "#".
  - It does not check that a message is ASCII only.
  - It does not check that the prefix is on the list below.
  - Review checks those last two.

CI runs on GitHub Actions on every push to any branch except `main`.
It runs `just check`, then `hook/commit-msg` on every commit the branch
adds to `main`, through `script/check_message.py`.
Merge commits are skipped.
To run the message check locally:

```bash
python3 script/check_message.py origin/main
```

### Commit sizing

Group commits by logical coherence.
A commit is a self-contained unit of related work that leaves the tree
green.

Sizes below are guidelines, not gates:

- A code commit around 300 lines is a soft ceiling.
  Going well past it usually means the work was divided badly, though
  not always.
  Staying under it is normal and is not a target to pad toward.
- Roughly two to eight commits per change.
  Added complexity can justify exceeding this.

A coherent, slightly larger unit is better than fragmenting one
behavior across many tiny commits or changes.

### Commit message format

- Title: at most 50 characters including the prefix.
- Title starts with a capital letter or a digit after the prefix and
  colon.
- Body: lines at most 72 characters, using "-" bullets with nested
  detail.
- No signature block: no emoji, links, or co-authored-by lines.

Commit prefixes:

- `Pln:` planning and TODO updates
- `Ft:` new feature or capability
- `Fix:` bug fix
- `Ref:` pure refactor, no new behavior
- `Doc:` documentation
- `Chr:` chore and maintenance
- `Tst:` test-only changes

### Branch names

Branches use a lowercase prefix, a slash, and a kebab-case slug:
`pln/`, `ft/`, `fix/`, `ref/`, `doc/`, `chr/`, `tst/`.
Examples: `ft/hash-blake2b-crockford`, `tst/conformance-harness`.
Refer to other work by branch name, never by an ordinal position,
which loses meaning when the sequence shifts.

## Quality assurance

[QA.md](QA.md) says how a change is verified before it is submitted.
It holds the review standard, the manual acceptance run, the
communication norms and the two review workflows.

## Style and formatting

These rules apply to all text in the repository: code, comments,
docstrings, commit messages, and pull request descriptions.

- ASCII only.
  No em dashes, no emoji, no decorative Unicode.
  A rare document may justify an exception, called out explicitly when
  it arises.
- Line length depends on context:
  - Commit body lines at most 72 characters (enforced).
  - Prose and documentation lines at most 80 characters.
  - Python code lines at most 88 characters (ruff default).
- In prose, sentence-ending punctuation is followed by a newline.
  A sentence longer than the prose limit breaks at a natural point
  before the limit.
- Singular directory and field names by default: `doc/` not `docs/`,
  `test/` not `tests/`, `asset/` not `assets/`.

Code conventions:

- Functions carry a docstring.
- Code is type annotated; prefer dataclasses for basic data structures.
- Match the patterns and formatting of neighboring files.
- Verify a library is available before using it.
- Follow PEP 8 and ruff: no trailing whitespace, a blank line at end of
  file, two blank lines between top-level definitions, one between
  methods, spaces around operators and after commas.

## Documentation discipline

### Single source of truth

A fact lives in exactly one place.
The manifest's fields, semantics, and canonical forms live in
doc/architecture/manifest-contract.md.
Conformance rules live in doc/architecture/conformance.md.
The machine-readable schema is normpic/schema/v0.1.0.json.
Do not restate these in other documents.
Point to them, so they cannot drift out of agreement.

### Documentation hierarchy

Every document is reachable from the root README through a chain of
links.
The top-level README gives the overview and links into doc/README.md.
Each directory has a README acting as its index.
A document links to peers at its own level or to a subdirectory README
one level down, never deeper.
No document is an orphan.

### Maintaining state during a change

doc/TODO.md and doc/CHANGELOG.md are maintained throughout, treated as
append-and-prune.
Do not read either file end to end to make an edit.
Find the section with `grep -n`, view a few lines around it, and edit
surgically.

Where the CHANGELOG entry is written depends on the change's span.
A change spanning multiple sessions appends one concise line after
each commit, under today's date header, so the record survives a
session ending mid-change.
The final commit then consolidates those lines into one summary block
and deletes the granular ones.

A change completed within a single session skips the running lines and
writes its CHANGELOG entry once, in the final commit.
Writing lines only to delete them in the same sitting is churn, not a
record.

The final commit also deletes the completed task lines from
doc/TODO.md.
