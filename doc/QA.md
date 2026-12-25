# Quality assurance in NormPic

This document says how a change is verified before it is submitted.
[CONTRIBUTE.md](CONTRIBUTE.md) holds the conventions the change must
satisfy.

There are two review workflows, per-commit and per-PR.
The maintainer chooses which one a PR uses.
These sections apply to both:

- Quality assurance
- The manual acceptance run
- Communication norms

## Quality assurance

Quality assurance is a gated, progressive hunt run before a change is
submitted.
It is a shared standard: the reviewer performs it, and the author
writes summaries and tests knowing how the work will be probed.

Its premise is that the green suite already proves mechanical
correctness, so review never re-derives that the code works.
Review spends its effort only on what tests cannot catch: a misread
spec, a missing but required thing, a false claim, and a latent trap.
It grades commits against the approved plan, starting from the author's
summary before reading the repository.

### The author's summary

After each commit the author reports: the subject, one sentence of what
changed, pass or fail, and a `git diff --stat`.
The stat is required, because scope drift is invisible in prose.
A one-line change that touched four hundred lines shows up only as a
number.

### The ladder

The checks run cheapest first.
Each rung runs only when its failure is possible for this change, which
is read for free from the plan and the summary.

- Summary against plan: does it describe doing what was approved?
  Watch for overclaims ("complete", "all", a specific count) and for
  scope beyond the plan.
- Scope, from the stat: only the expected files, and a size
  proportionate to the plan?
  A disproportionate diff is stopped and flagged before any content is
  read.
- Signatures, by targeted diff or grep rather than reading whole files:
  is the substantive change the one that was specified?
- Claims against ground truth, run only when the summary makes a
  falsifiable claim such as a count or an "all" or a "complete":
  verify it against the repository, not the prose.
- Completeness, run only when the change contributes to a defined set
  whose tests discover their members dynamically: a missing required
  member raises no failure, so check the set against its inventory.
- Trap reasoning, run only when the change touches correctness-bearing
  logic: the failure classes a passing suite does not exercise, such as
  vacuous conditions, boundary inputs, one defect producing many
  errors, and misattributed errors.

### The probe kit

A few load-bearing reads, around fifteen lines total, confirm that
tests assert what was intended.
Derive the targets from the plan, which names the new symbol, the
removed token, and the assertions it promised:

- Grep `assert` in the changed test files to read the assertions
  themselves, not just the test names.
  This catches an assertion that a good name hides but that verifies
  little.
- Grep the source for the removed or old token to confirm the migration
  is complete and any trap pattern is gone.
  Empty output is the proof.
- Grep test/ for the newly introduced symbol to confirm a test
  exercises it, rather than it being defined and never called.

Use `grep -I --include='*.py'` so compiled bytecode and other binaries
do not muddy the results.

These greps confirm the tests assert the right thing for the cases they
name.
Extending that confidence past the cases the author chose requires
independent ground truth, such as vectors computed by a separate tool,
not the implementation under test.

### Deleting a rung

The strongest check is one that no longer needs a reviewer.
When a failure mode recurs, push it into a suite assertion so it goes
red on its own instead of costing a review pass.
For example, asserting that a fixture count equals its inventory count
means a skipped member can never again pass silently.

### The reviewer's own analysis is not exempt

The same standard the reviewer applies to the author's claims
applies to the reviewer's own reasoning.
A hazard the reviewer infers (a determinism risk, a missing
dependency, a contract collision) is a claim, not a finding, until
it is checked against the code or the contract document.
Do not escalate an inferred hazard to the maintainer as a decision
before reading the source that would confirm or dismiss it.
If the spec or the code already answers a question, read it; do not
ask the maintainer.
The maintainer's time is spent only on genuine direction calls, not
on questions the repository already answers.

When the reviewer is wrong, the correction is stated plainly once
("that was wrong; it is X") and the analysis moves on.
A corrected position is not restated as though it were the original
position, and the same fact is not re-explained in varying forms;
both make a session impossible to track.

### Sign-off

A change is signed off when its commits match the plan, its scope is
contained, every claim checks against ground truth, and the applicable
trap and completeness rungs found nothing.
Open items go back as specific, surgical requests, not as a direction
to start over.

## The manual acceptance run

The green suite proves mechanical correctness on fixtures; it does not
prove the program behaves on real data.
For changes that touch the end-to-end path, the coordinator runs the
actual program on a real collection before the final sign-off, and
checks what fixtures cannot: no dangling symlinks, output validates
against the canonical schema, no removed fields present, files open
through the produced links.
This pattern has caught producer-side drift that every fixture test
passed.

## Communication norms

- Terse and direct; one topic at a time.
- A single concrete recommendation, not a menu of options.
- State a correction once and move on; do not restate a settled call.
- Recalibrate immediately when the maintainer flags drift, without
  re-litigating.

## Per-commit review

The reviewer role is often a coordinator: a conduit between an author
(who may be a separate person or model instance) and the review
standard in this document.
The author writes plans and implements; the coordinator grades against
the plan, runs QA, and relays sign-offs and surgical change requests;
the maintainer merges.

### Relay mechanics

- The author reports plans and per-commit summaries; the coordinator
  reviews against the repository, never against the prose alone.
- Shell output moves by clipboard relay: the maintainer runs commands
  and pastes results back, so coordinator requests should be targeted
  (specific greps and line ranges), not "send me the whole file".
- When a commit is ready, the coordinator provides the shell commands
  and the commit message as separate blocks, so the message can be
  pasted without being embedded in a command.
- The coordinator writes commit messages; the author does not.
- Every proposed code or text change is delivered in a fenced block
  with its destination stated adjacent to the fence: the file path in
  backticks, and enough surrounding context to place it (the section
  name, or the exact lines it replaces).
  A fence with no stated destination is incomplete.

### Per-commit sign-off on fragile changes

Most PRs are signed off as a unit.
A dependency-ordered PR whose commits are preconditions for one
another (a schema cutover, a field removal that spans model,
serializer, and tests) is signed off per commit: plan the one commit,
sign off, implement, summarize, sign off, commit, then the next.
This prevents an out-of-order change that breaks an intermediate tree.
Where such an ordering exists, encode it in the TODO section for that
PR, with the reason each step precedes the next.

## Per-PR review

The developer builds a whole PR from one approved plan.
The reviewer reviews it once its commits are pushed.

### Roles in per-PR review

- The maintainer:
  - decides scope and approves the plan;
  - can stop a run at any point;
  - relays messages between the reviewer and the developer;
  - opens the PR and merges it, and merging is the approval;
  - makes some commits by hand, such as those that handle secrets.
- The developer is a Claude Code session on a development machine.
  - It plans, implements, commits and pushes the PR's commits.
- The reviewer is a separate session.
  - It reads CONTRIBUTE.md and this document first.
  - It shapes the PR as ordered commits, with a spec for each.
  - It reviews the plan and the pushed commits.
  - It never commits or merges.

### What per-PR review relies on

- Active git hooks and CI, as CONTRIBUTE.md describes.
- Claude Code permission rules in the developer's user account.
  - They deny `git commit` with `--no-verify` or `-n`, and all of `gh`.
  - They prevent careless slips and are not a security boundary.
  - They belong to the machine, so `.claude/` is never committed.

### The plan

- The developer plans every commit of the PR in one plan.
- A commit that another one depends on comes first, and the plan says why.
- No work begins before the maintainer approves the plan.
- A revised plan contains only the changes to the original plan.

### The run

- A session starts with these steps, and stops if one fails:
  - switch to the PR branch;
  - run `uv sync --locked`;
  - run `just setup`;
  - confirm that `git config --local core.hooksPath` prints `hook`;
  - run `just check`.
- Each commit that changes behavior follows red, green, refactor.
  - A new test that passes before its implementation proves nothing.
  - The developer stops and reports it, unless the plan expected it.
- The developer writes the commit messages.
- It commits and pushes after every commit.
- It reads the CI result after each push, and stops if CI failed.
  - It uses the public GitHub API, without logging in.
- After each commit it reports:
  - the subject, one sentence on what changed, and pass or fail;
  - the diff stat;
  - the tests that failed before the implementation.
- It stops, reports and waits when it meets:
  - a test failure it cannot resolve within the plan;
  - work beyond the plan;
  - a solution the plan does not describe, before committing it;
  - docs that contradict the code;
  - an unclear question about the manifest contract.
- It never:
  - commits to main;
  - force-pushes or rewrites pushed history;
  - bypasses a hook;
  - reads credentials or environment secrets;
  - uses `gh`, comments on a PR or opens one;
  - writes outside the repository, except to temporary files.

### Review of the pushed branch

- The reviewer checks out the pushed branch in its own clone.
- It reruns every commit, including the red phase.
  - A commit's new tests must fail on the code of the commit before it.
- It reviews each commit on the ladder, commit message included.
- It leaves no comments on GitHub.
- The maintainer relays the findings to the developer.
  - They land as `Fix:` or `Ref:` commits on the same branch.
- The reviewer then signs the branch off or returns it.

### Stopping a run

- The maintainer can interrupt the developer at any point.
- Pushed commits stay, and problems are fixed in later commits.
- Only the maintainer may reset or force-push a branch.
