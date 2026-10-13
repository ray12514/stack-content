# Fran: controls update and CCE Serial/MPI diagnosis

## Manual update now

Source the existing saved operator `activate.sh`, then enter the existing
workspace. Stop all writers first. If a Spack environment is active, run
`spack env deactivate`. Paste this Bash block to pull the published fixes and
refresh controls; existing recipes, specs, locks and installed packages are
retained. The Git merge retains local commits and stops on conflicts or
overlapping edits before controls are replaced. If it stops, keep that exact
error and resolve the source differences; do not force a reset or replace
whole files with `ours`/`theirs`.

```bash
(
  set -e
  : "${CONTENT:?Source your saved operator activate.sh first}"
  : "${BUILD_WORKSPACE:?Source your saved operator activate.sh first}"
  : "${CSE_PYTHON:?Source your saved operator activate.sh first}"
  : "${STACK_COMPOSER:?Source your saved operator activate.sh first}"
  : "${BUILD_VALUES:?Source your saved operator activate.sh first}"
  test -z "${SPACK_ENV:-}" || { printf 'Run spack env deactivate first.\n' >&2; exit 1; }
  git -C "$CONTENT" fetch https://github.com/ray12514/stack-content.git \
    refs/heads/codex/cse-fast-login:refs/remotes/origin/codex/cse-fast-login
  git -C "$CONTENT" checkout codex/cse-fast-login
  git -C "$CONTENT" -c user.name="Ravon Venters" \
    -c user.email="ray12514@gmail.com" merge --no-edit origin/codex/cse-fast-login
  cse_update=(
    "$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py"
    --composer "$STACK_COMPOSER" --blueprint "$CONTENT/pilots/cse-pilot"
    --values "$BUILD_VALUES" --workspace "$BUILD_WORKSPACE" --scope startup
  )
  "${cse_update[@]}" --dry-run
  "${cse_update[@]}"
  cd "$BUILD_WORKSPACE"
  ./cse-build login status
)
```

The refresh journals the previous control bytes and replaces only the selected
startup controls and their bounded metadata. The status check avoids recursive
permission maintenance. Do not repeat the full `permissions` repair or full
`verify` scan for this controls-only update; those remain explicit handoff and
release operations when needed later.
This update delivers the receiving-builder snapshot handoff, MPI namespace
fix and live Spack dashboard support during resume. The remaining sections
give the complete checks and workspace map, plus an optional prompt for a
future agent session.

## MPI resume: live job server and build logs

Fran's reported `Inappropriate ioctl for device` during MPI resume stopped
occurring when the operator appended `< /dev/null`, but that workaround also
disables Spack's keyboard controls. The previous resume wrapper redirected the
dashboard into a file while starting Spack in a separate session without its
own controlling terminal. Updated controls give interactive commands their
own terminal, forward keyboard input and display the dashboard live while
retaining both output streams in the command log. Terminal dimensions follow
resizes, and the operator terminal settings are restored on exit.

Let an already running build finish before refreshing controls. After the
controls update, run resume normally in an interactive terminal. Replace the
placeholder with the exact recorded environment name:

```bash
./cse-build login resume --environment '<compiler>/<mpi-lane>'
```

Spack's `+` / `-` keys change the target job count; `n` / `p` select package
logs, `v` switches between the overview and selected logs, and `/` filters by
package name or hash prefix. Spack can adjust the job count when it owns the
job server; an inherited parent job server can limit those adjustments.

Updated controls print `Spack resume log: PATH` before starting the child. In
a second terminal, you can also follow the printed path:

```bash
tail -f '/exact/path/printed/for/the/resume.log'
```

The logs live under `.cse-build-recovery/<record>/logs/`; package-specific
build logs also remain available. Redirecting stdin or stdout intentionally
selects the noninteractive logged path instead of the dashboard; commands
capturing structured results use that path too. The abbreviated Fran error
does not identify the exact Spack terminal-control call that failed. No lock
change, reconcretization or full permission scan is required for this
terminal-handling correction.

## Optional: prompt for an existing agent session

Copy the entire text block below into your existing agent. The agent performs
all terminal commands, source reconciliation, refresh and checks. No separate
human shell commands, path substitutions or agent launcher are required.

```text
Update the existing Fran CCE workspace using this single guide: locate its saved operator session and Stack Content checkout from the current workspace context, fetch https://github.com/ray12514/stack-content.git branch codex/cse-fast-login, and read pilots/cse-pilot/templates/WORKSPACE-RECOVERY.md from the fetched revision before changing files. Preserve BUILD-PROGRESS.md, local source/control edits, overlays, manifests and locks; compare our Fran permission fixes with upstream, perform the Git pull/merge and resolve conflicts hunk by hunk using the behavior and tests in the guide, retaining useful local fixes. Test the reconciled controls, finish any merge, preview and apply only the startup-controls refresh to the existing workspace, then run syntax, Serial/MPI status, rejected-preflight, retained-lock, pinned MPI repository/locked-root regression, permission and final verify checks as directed. Prioritize the reported CCE MPI resume failure; preserve all existing live locks and skip a live solve if its lock is missing or a new solve is required. Carry the authorized update through completion without handing terminal steps back to me; report the commits, reconciliation decisions, timings, test results and remaining CCE MPI/Serial issues. Preserve existing specs, locks, overlays, versions, runtime pins and installed packages; propose any forced solve, ownership transfer or rebuild for later review. Do not push from Fran.
```

## Temporary MPI build using its existing lock

The teammate may finish the unchanged CCE MPI lock with direct Spack commands
before applying the controls update. Use the existing prepared CSE shell on the
appropriate build node; direct `spack -e` sees that environment's repositories
before initializing them and bypasses the reproduced tracked-dispatch bug.

```bash
cse_manual_mpi="${PLATFORM_COMPILER_NAME:?Prepared CSE shell required}/mpi-${PLATFORM_MPI_NAME:?Prepared CSE shell required}"
test -r "$CSE_BUILD_WORKSPACE/environments/$cse_manual_mpi/spack.lock" && \
spack -e "$CSE_BUILD_WORKSPACE/environments/$cse_manual_mpi" \
  install --only-concrete --no-add --fail-fast -j "$BUILD_JOBS"
```

Keep the selected lock and overlays unchanged for this temporary build. A
package build failure alone does not require a new solve: diagnose it first.
Raw reconcretization still has Spack's foreign-file chmod limitation until the
copy-on-write fix below is delivered or the original owner performs that solve.
An overlay change can make the lock stale; its inventory/pending-solve warning
is not automatically benign. Record any manual edits and exact commands for
later review instead of bypassing graph consistency checks silently.

After the build and all other writers stop, the owning builder can run explicit
`./cse-build login permissions --permission-jobs 4`. Apply the controls update
and inspect/reconcile any reviewed manual overlay changes after the active
build, then use `verify` as the final check. Permissions repair shares modes;
it does not itself reconcile overlay inventory or prove the lock incorporates
a recipe edit. No full rebuild is required by either wrapper bug.

## 0. Agent entry and checkpoint

The remaining sections are instructions for that agent. This file contains the
complete procedure and workspace map. `BUILD-CONTEXT.yaml` supplies actual
paths and pinned runtime values; manifests and configs remain authoritative.
The order is **locate → checkpoint → pull/reconcile → test → refresh controls →
check Serial → report**. Keep the teammate's overlays and build inputs intact.

Identify the current existing Fran trial from the agent's working directory,
`workspace-manifest.yaml`, `BUILD-CONTEXT.yaml`, retained values and the saved
operator session. Sessions normally live at
`${WORK_ROOT:-$HOME/STACK_TESTING}/operator-sessions/fran/*/activate.sh`. Use the
session matching this workspace; do not use interactive `read`/`select` or
create a replacement trial. If several sessions exist, match recorded workspace
paths and provenance. Ask only if those facts leave the target ambiguous.

Use a fresh native-login Bash execution context with the site's `WORKDIR` and
module initialization, no active `SPACK_ENV`, and source the discovered session
there. Keep the selected session path and exported values in subsequent tool
executions. An agent started earlier does not inherit another terminal's later
exports. Each finite `cse-build login ACTION` prepares its own runtime; launching
an interactive CSE shell or a new agent is unnecessary. Stop or wait for all
workspace writers, including manual Spack processes, before changing controls;
coordinate other builders rather than terminating their work.

The session supplies `CONTENT`, `BUILD_WORKSPACE`, `BUILD_VALUES`, `CSE_PYTHON`
and `STACK_COMPOSER`. Validate those paths against the workspace provenance.
Fetch the guide into a private checkpoint outside workspace recovery history:

```bash
: "${CONTENT:?Existing operator session required}"
: "${BUILD_WORKSPACE:?Existing operator session required}"
: "${WORKDIR:?Site WORKDIR required}"
cse_update_git() {
  GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false GIT_EDITOR=false GIT_MERGE_AUTOEDIT=no \
    command git --no-pager "$@"
}
export CSE_DIAG_DIR
CSE_DIAG_DIR="$(mktemp -d "$WORKDIR/cse-fran-diagnosis.XXXXXX")"
chmod 700 "$CSE_DIAG_DIR"
cse_update_git -C "$CONTENT" -c credential.helper= -c credential.interactive=false \
  fetch https://github.com/ray12514/stack-content.git \
  refs/heads/codex/cse-fast-login:refs/remotes/origin/codex/cse-fast-login
cse_update_git -C "$CONTENT" show \
  origin/codex/cse-fast-login:pilots/cse-pilot/templates/WORKSPACE-RECOVERY.md \
  > "$CSE_DIAG_DIR/WORKSPACE-RECOVERY.md"
printf 'Workspace: %s\nGuide and evidence: %s\n' "$BUILD_WORKSPACE" "$CSE_DIAG_DIR"
```

Read that fetched guide before integrating changes. The command only fetches;
it does not replace local source or generated workspace controls. Check each
command's exit status and retain the exact failure before taking a dependent
step. Save the initial state in the same checkpoint:

```bash
cse_update_git -C "$CONTENT" status --short > "$CSE_DIAG_DIR/source-status.before.txt"
cse_update_git -C "$CONTENT" rev-parse HEAD > "$CSE_DIAG_DIR/source-head.before.txt"
cse_update_git -C "$CONTENT" show-ref > "$CSE_DIAG_DIR/source-refs.before.txt"
cse_update_git -C "$CONTENT" diff --binary > "$CSE_DIAG_DIR/source-working.before.patch"
cse_update_git -C "$CONTENT" diff --cached --binary > "$CSE_DIAG_DIR/source-staged.before.patch"
cse_update_git -C "$CONTENT" bundle create "$CSE_DIAG_DIR/source-history.before.bundle" --all HEAD
cse_controls=(cse-build env scripts)
for cse_note in BUILD-PROGRESS.md WORKSPACE-RECOVERY.md BUILD-CONTEXT.yaml; do
  [ ! -f "$BUILD_WORKSPACE/$cse_note" ] || cse_controls+=("$cse_note")
done
tar -C "$BUILD_WORKSPACE" -cf "$CSE_DIAG_DIR/controls.before.tar" "${cse_controls[@]}"
shopt -s nullglob
cse_inputs=("$BUILD_WORKSPACE"/environments/*/*/spack.yaml "$BUILD_WORKSPACE"/environments/*/*/spack.lock)
[ "${#cse_inputs[@]}" -gt 0 ]
sha256sum -- "${cse_inputs[@]}" > "$CSE_DIAG_DIR/environment-inputs.before.sha256"
tar -C "$BUILD_WORKSPACE" -cf "$CSE_DIAG_DIR/package-repos.before.tar" package-repos
```

Also copy each relevant untracked source/control file named by `git status`
into the checkpoint before integration. Preserve its relative path and bytes.
Inspect `BUILD-PROGRESS.md` and the patches; a summary does not prove every
local fix is redundant. Checkpoint only the named live inputs/controls, not
whole historical recovery trees. Completion: target/session verified, writers
quiescent, fetched guide read, and local edits and original input bytes saved.

## 1. Agent pull, reconciliation, tests and startup refresh

Only Stack Content needs updating to deliver controls. Stack Planning's matching
branch is also `codex/cse-fast-login`, but pulling it is optional. Existing
Composer/Inspector binaries and recorded build values stay in use. Keep Spack,
builtin, compiler/package versions, target, paths and padding unchanged.

Inspect the current branch, staged/working edits, upstream diff and unique
local commits before pulling. Integrate `codex/cse-fast-login` in the existing
source checkout. If a merge/rebase is already active, save its conflicting
files and index-stage versions, resolve and finish it before starting another
pull. If it is already the selected branch, a clean fast-forward can
use this command; with divergence it deliberately performs a merge:

```bash
cse_update_git -C "$CONTENT" -c credential.helper= -c credential.interactive=false \
  pull --no-rebase --no-edit https://github.com/ray12514/stack-content.git codex/cse-fast-login
```

Make the reviewed relevant source edits mergeable first: checkpoint them in a
local commit or stash only the named edited paths, preserving unrelated work
and the original staged/unstaged distinction in the saved patches. Local
checkpoint and merge commits are authorized; use
`Ravon Venters <ray12514@gmail.com>` for author and committer. If a different
branch is checked out, inspect its relationship to the rollout branch and
preserve its commits before switching or integrating. Do not merge unrelated
branch work blindly. Reapply any saved relevant edits after the pull and resolve
those conflicts too; keep the stash/patch until validation succeeds. Local
divergence is a reconciliation task, not a reason to stop at a fast-forward
gate. No push from Fran is needed.

For an existing or newly started merge/rebase, inspect its status, conflicting
files, both versions and commit intent. Resolve each hunk, preserving both
useful intents where possible. Review every unique local permission fix against
the following required behavior, using tests to settle the result:

- Entry/exit and routine read-only commands check bounded roots. A rejected
  preflight triggers no recursive output-permission repair.
- Routine mutations share only actual recorded writes and their ancestors,
  including partial outputs and child Spack writes. A newly moved output
  subtree may be traversed; unrelated environments, cache/view/module trees and
  historical recovery snapshots are excluded. Keep the original failure code.
- A selected solve touches only its chosen environment. Before changing inputs,
  check access and ownership only in its live `.spack-env/repos`. Readable
  foreign-owned regular files are backed up and atomically replaced with
  byte-identical receiving-builder-owned files before Spack rewrites provenance;
  existing shared directories retain their owners. A real read/directory-access
  failure gets an actionable error. An unchanged retained lock skips that scan.
- Only explicit writer-stop `permissions` performs full recursive handoff
  repair; final `verify` retains the full read-only release check. Raw Spack
  commands remain outside CSE's output tracking and maintenance-lock guards.

Compare source templates and helpers with upstream; compare the saved generated
controls against a refresh preview rendered for this workspace's actual values.
Prioritize `cse-build`, `env/share-generated-permissions.sh`, permission/build/
overlay/recovery helpers, both output trackers and any local generator edits.
Preserve a useful local fix when it meets this contract and tests; replace a
redundant or conflicting implementation with the validated behavior and record
why. Avoid whole-repository `ours`/`theirs`, `reset --hard`, deletion of untracked
files and piecemeal replacement of the generated runtime. Move required fixes
into the owning source templates/helpers so the refresh retains them.

Run the repository's relevant tests on the reconciled source, fix failures
caused by integration, then stage only reviewed resolutions and finish the
merge/rebase or source-edit commit. Verify no conflict markers or unmerged
index entries remain and run `git diff --check`. The core regression command is:

```bash
cd "$CONTENT"
CSE_SPACK_TEST_ROOT="${SPACK_ROOT:?Saved operator session required}" \
  PYTHONDONTWRITEBYTECODE=1 "$CSE_PYTHON" -m pytest \
  pilots/cse-pilot/tests/test_routine_permission_outputs.py \
  pilots/cse-pilot/tests/test_workspace_permissions.py \
  pilots/cse-pilot/tests/test_workspace_build.py \
  pilots/cse-pilot/tests/test_workspace_overlay.py \
  pilots/cse-pilot/tests/test_overlay_recovery.py \
  pilots/cse-pilot/tests/test_toolchain_templates.py \
  pilots/cse-pilot/tests/test_startup_refresh_cli.py \
  pilots/cse-pilot/tests/test_refresh_workspace_controls.py \
  pilots/cse-pilot/tests/test_tracked_spack_runtime.py -q
```

Use an existing suitable test Python, or create an isolated test environment in
`CSE_DIAG_DIR` with the repositories' documented test dependencies and the
recorded Composer source if the build Python lacks them. Preserve the live
Spack/runtime Python. Some tests need process-session inspection and local
multiprocessing sockets; retain an actual host-policy block as a limitation,
not as a passing test. Passing upstream tests do not replace validation of a
locally reconciled implementation. The
pinned-runtime checks exercise the selected `cse_trials` namespace, its store/
cache paths and MPI resume's locked-root validation using private test state.
They skip when `CSE_SPACK_TEST_ROOT` is absent; a skipped check is not a pass.

Once source integration is complete and tests pass, preview and apply the
startup refresh together. This updates controls and the guide without
re-rendering the environment. It can initialize a missing inventory from current
recipe bytes, select the per-builder cache and repair the known grouped-lockfile
format gate; inspect those proposed changes against the retained baseline.

```bash
cse_refresh=(
  "$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py"
  --composer "$STACK_COMPOSER"
  --blueprint "$CONTENT/pilots/cse-pilot"
  --values "$BUILD_VALUES"
  --workspace "$BUILD_WORKSPACE"
  --scope startup
)
"${cse_refresh[@]}" --dry-run > "$CSE_DIAG_DIR/refresh-preview.log" 2>&1
cat "$CSE_DIAG_DIR/refresh-preview.log"
```

Check that the preview succeeded and affects only the documented startup
scope. Compare it with the saved local controls, then apply and confirm the
original checksums and overlay bytes remain intact:

```bash
"${cse_refresh[@]}" > "$CSE_DIAG_DIR/refresh-apply.log" 2>&1
cat "$CSE_DIAG_DIR/refresh-apply.log"
cd "$BUILD_WORKSPACE"
export CSE_BUILD_WORKSPACE="$BUILD_WORKSPACE"
export CSE_PERMISSION_JOBS=4
export CSE_SERIAL_ENV
CSE_SERIAL_ENV="$("$CSE_PYTHON" - <<'PYTHON'
import os
from pathlib import Path
import yaml
context = yaml.safe_load((Path(os.environ['BUILD_WORKSPACE']) / 'BUILD-CONTEXT.yaml').read_text())
compiler = context['surfaces']['platform']['compiler']
print(compiler + '/serial')
PYTHON
)"
export CSE_MPI_ENV
CSE_MPI_ENV="$("$CSE_PYTHON" - <<'PYTHON'
import os
from pathlib import Path
import yaml
context = yaml.safe_load((Path(os.environ['BUILD_WORKSPACE']) / 'BUILD-CONTEXT.yaml').read_text())
surface = context['surfaces']['platform']
choices = [name for name in surface['environments'] if name.startswith(surface['compiler'] + '/mpi-')]
if len(choices) != 1:
    raise SystemExit('Expected one recorded platform MPI environment; inspect BUILD-CONTEXT.yaml')
print(choices[0])
PYTHON
)"
printf 'Updated workspace: %s\nSelected Serial: %s\n' "$BUILD_WORKSPACE" "$CSE_SERIAL_ENV"
printf 'Selected MPI: %s\n' "$CSE_MPI_ENV"
```

Each new finite launcher invocation uses the refreshed controls. Continue
through the checks below; the agent remains in charge of execution. Completion:
source pull and reconciliation finished, required tests passed, startup preview
reviewed and refresh applied, original build inputs preserved.

## 2. Check that entry and status are now fast

Run from the existing workspace in the agent's saved operator-session context.
Confirm the printed environment is the intended CCE Serial environment.

```bash
printf 'Workspace: %s\nSerial: %s\nEvidence: %s\n' \
  "$CSE_BUILD_WORKSPACE" "$CSE_SERIAL_ENV" "$CSE_DIAG_DIR"
test -r "environments/$CSE_SERIAL_ENV/spack.yaml"
{ time ./cse-build login status --environment "$CSE_SERIAL_ENV"; } \
  > "$CSE_DIAG_DIR/serial-status.log" 2>&1
cse_status_rc=$?
cat "$CSE_DIAG_DIR/serial-status.log"
printf 'status exit: %s\n' "$cse_status_rc"
{ time ./cse-build login overlay status; } > "$CSE_DIAG_DIR/overlay-status.log" 2>&1
cse_overlay_rc=$?
cat "$CSE_DIAG_DIR/overlay-status.log"
printf 'overlay status exit: %s\n' "$cse_overlay_rc"
{ time ./cse-build login status --environment "$CSE_MPI_ENV"; } \
  > "$CSE_DIAG_DIR/mpi-status.log" 2>&1
cse_mpi_status_rc=$?
cat "$CSE_DIAG_DIR/mpi-status.log"
printf 'MPI status exit: %s\n' "$cse_mpi_status_rc"
```

Entry, status and shell exit no longer recursively repair the workspace and
caches. Routine actions now record actual written paths and repair those entries and
their ancestors at completion, including outputs from child Spack processes.
A rejected preflight or retained lock with no writes runs no permission repair.
A partial failure shares only its recorded outputs and keeps the original
failure status. No routine permission repair walks old recovery snapshots or unrelated
cache/view/module trees. Only explicit `permissions` and final `verify` retain
full shared-workspace checks. The reported Fran local patch took about 12 seconds
on a rejected command and 1.5 seconds for concretization cleanup. These are
prior live observations, not a timing guarantee for the new upstream controls;
retain new timings and the exact commands in `BUILD-PROGRESS.md`.

If either command fails, retain its log and diagnose the failure in this same
agent session. Continue independent read-only checks where possible.
A stale/missing overlay inventory is different from a permission failure.
Do not reconcile or remove overlays just to get past the error.

If the error identifies actual owner/group access problems, stop all writers
and have each builder who owns the affected files run this **once**, then retry
status:

```bash
{ time ./cse-build login permissions --permission-jobs 4; } \
  > "$CSE_DIAG_DIR/permissions.log" 2>&1
cse_permissions_rc=$?
cat "$CSE_DIAG_DIR/permissions.log"
printf 'permissions exit: %s\n' "$cse_permissions_rc"
```

This explicit maintenance can take time. Skip it when there is no access issue
and no builder handoff to repair. It changes group/modes on owned generated
content; it does not repair foreign-owned files or descend through installed
prefixes. Retain the named paths/owners for the report if it fails. Never delete
`.cse-maintenance.lock`; its presence is normal. A lock-in-use error needs the
other operation to finish, not removal of its lock file.

A real selected solve checks access and ownership only under that environment's
live `.spack-env/repos` tree. An unchanged retained-lock check skips this scan.
Group write permits file replacement but not chmod of another builder's inode;
Spack explicitly chmods copied provenance files. The updated wrapper therefore
automatically backs up each readable foreign-owned regular file in the selected
solve record, retains its prior ownership/mode/hash metadata, and atomically
replaces it with a byte-identical file owned by the receiving builder before
running Spack. It leaves the group-accessible directories owned by their
existing builders. This mechanical handoff changes no recipe content and does
not require an administrator or full rebuild. If copying is interrupted, each
live file still contains its original bytes and the handoff can be retried;
ordinary solve failures retain the existing manifest/lock rollback behavior.

An old launcher that still reports the blanket foreign-owner rejection needs
the source pull and startup refresh in section 1, not another full permissions
pass. If current preflight instead reports unreadable files or directories
lacking read/write/search access, inspect only the named path and parent using
`stat -c '%U %u %G %g %a %n' PATH`, retain that output, and have the owner repair
the named access issue with writers stopped. Ownership differences alone no
longer block the normal selected reconcretize action. Keep a forced solve as a
separate reviewed action during this diagnostic visit; future normal builder
handoffs need no special snapshot command. Preserve `.spack-env`, existing
snapshots and completed locks; a full rebuild is not the recovery path.

The reported MPI `Unknown namespace: cse_trials` error was reproduced in the
tracked launch path: `spack python SCRIPT -e ENV ...` eagerly initialized the
base repositories before seeing the environment. The updated controls enter
the tracker with `spack python -m workspace_output_tracker`, which keeps the
repositories lazy until the selected environment's config has been loaded.
This corrects both direct launcher actions and resume's child validation/install
commands, including their selected store and caches. Preserve the MPI lock and
overlay repository; do not delete them or force a new solve to fix dispatch.

## 3. Check the retained Serial lock without a new solve

Run this selected check only if status and overlay inspection are clear and
the Serial lock already exists. It keeps that lock. If the lock is missing,
record that finding and skip this check; this controls update does not need
a live solver run. If preflight rejects it, retain that error and continue
the diagnosis.

```bash
test -f "environments/$CSE_SERIAL_ENV/spack.lock" && \
{ time ./cse-build login concretize --environment "$CSE_SERIAL_ENV"; } \
  > "$CSE_DIAG_DIR/serial-concretize.log" 2>&1
cse_solve_rc=$?
cat "$CSE_DIAG_DIR/serial-concretize.log"
printf 'concretize exit: %s\n' "$cse_solve_rc"
sha256sum -c "$CSE_DIAG_DIR/environment-inputs.before.sha256" \
  > "$CSE_DIAG_DIR/input-checksums.after.log" 2>&1
cat "$CSE_DIAG_DIR/input-checksums.after.log"
```

`Keeping existing lock` means the retained-lock path passed, not that a fresh
solver run or package build succeeded. A newly created lock was absent from the
original checksum list. Completed locks and all existing manifests should still
match. If the command asks for explicit selected reconcretization because of
recipe impacts, keep that error for the agent. Do not add `--reconcretize`, use a
raw Spack solve, edit a pending record, or install packages during this visit.

Check a deterministic rejected preflight too; it must fail quickly without a
permission repair or changes to recovery history. This deliberately names an
environment that is not in the recorded build order:

```bash
{ time ./cse-build login concretize --environment cse-probe/nonexistent; } \
  > "$CSE_DIAG_DIR/rejected-preflight.log" 2>&1
cse_rejected_rc=$?
cat "$CSE_DIAG_DIR/rejected-preflight.log"
printf 'expected nonzero preflight exit: %s\n' "$cse_rejected_rc"
```

Check each changed shell script with `bash -n` and compile the changed Python
controls without writing bytecode. Keep syntax results and
timings in `BUILD-PROGRESS.md`. After all writers stop, the final check is:

```bash
bash -n cse-build
bash -n env/share-generated-permissions.sh
"$CSE_PYTHON" - <<'PY'
from pathlib import Path
for name in ("workspace-build.py", "workspace-permissions.py", "workspace-output-tracker.py",
             "workspace_output_tracker.py", "workspace-overlay.py", "overlay-recovery.py"):
    path = Path("scripts") / name
    compile(path.read_bytes(), str(path), "exec")
print("Changed Python controls: syntax OK")
PY
{ time ./cse-build login verify; } > "$CSE_DIAG_DIR/final-verify.log" 2>&1
cse_verify_rc=$?
cat "$CSE_DIAG_DIR/final-verify.log"
printf 'verify exit: %s\n' "$cse_verify_rc"
```

This full read-only release check can take time and can report missing locks in
other environments. Retain those findings; do not solve or rebuild unrelated
environments just to make it pass. Explicit `permissions` is the writer-stop
repair operation, while `verify` is the complete check.

Keep your teammate's overlays intact. They are shared by multiple environments,
so permission correctness alone does not justify removing them. The later
baseline proposal must identify which edits were experimental versus accepted,
retain complete recipes and patches, and isolate the comparison from completed
builds. The agent will propose that plan without executing it.

## 4. Complete the agent handoff report

Continue in the same agent session. Record the source revision before and after,
any checkpoint/merge commits, each conflict decision, test command/results,
refresh evidence and timings. Update the existing `BUILD-PROGRESS.md` with this
controls-update evidence while retaining prior entries. Diagnose remaining
Serial issues using the map and scope below, then return the findings to the
operator. No separate agent launch or manual terminal handoff is needed.

## Workspace map for the agent

All paths below are relative to the existing workspace root unless identified
as runtime variables. Read `BUILD-CONTEXT.yaml` for actual names and roots; it
is a navigation index, not an input to edit or a new blueprint to render.

| What to inspect | Location |
| --- | --- |
| Recorded system, compiler/environment order, pins and deployment roots | `BUILD-CONTEXT.yaml` |
| Workspace provenance and recorded input paths | `workspace-manifest.yaml` |
| Optional retained values snapshot | `inputs/cse-trials-build-values.yaml`; older workspaces may lack it, so use the manifest's recorded values path |
| CCE Serial root specs and accepted graph | `environments/<platform-compiler>/serial/spack.yaml`, `spack.lock` |
| Other environments for comparison | `environments/*/*/spack.yaml`, `spack.lock` |
| Effective machine configuration and includes | `configs/`; follow Serial's recorded includes |
| Install tree and padding | `configs/common/config.yaml` |
| Selected repository and builtin pin | `configs/common/repos.yaml` |
| Live complete overlay recipes and support files | `package-repos/spack_repo/cse_trials/packages/` |
| Recorded overlay hashes | `package-repos/overlay-inventory.json` |
| Prior overlay changes/backups and affected-lock records | `.cse-overlay/<record>/record.json` and sibling files |
| Prepared overlay candidates and provenance | `.cse-overlay-candidates/<candidate>/candidate.json` |
| Solve/build recovery evidence | `.cse-build-recovery/<record>/recovery.json`, sibling `logs/` and saved manifests/locks |
| Spack-owned concrete recipe snapshot, if present | `environments/<environment>/.spack-env/repos`; inspect, never edit |
| Launcher, native agent entry and setup | `cse-build`, `cse-agent-workspace`, `env/setup-build-env.sh`, `env/workspace-shell.rc` |
| Permission-sharing and selected build/recovery implementation | `env/share-generated-permissions.sh`, `scripts/workspace-permissions.py`, `scripts/workspace-output-tracker.py`, `scripts/workspace_output_tracker.py`, `scripts/workspace-build.py` |
| Exact module/provider and host facts retained in the catalog | `catalog/profile.yaml`, `catalog/manifest.yaml` |
| Active Spack, build stage and builder-specific cache in the prepared shell | `SPACK_ROOT`, `CSE_BUILD_STAGE`, `SPACK_MISC_CACHE_PATH`, `SPACK_USER_STATE_ROOT` |
| Logs/checksums and recipe copy from this visit | `$CSE_DIAG_DIR`; if absent, locate the recent `cse-fran-diagnosis.*` directory under `WORKDIR` |

## Agent task and stopping point

The source pull/reconciliation and local integration commits, controls update,
checkpoints, test setup and nonforced selected checks above are authorized.
After that, the investigation phase authorizes inspection and a report. It
supersedes any broader finish-the-build wording in older handoff documents.
Read the actual manifests, configuration, recipes and logs above as evidence;
no other Markdown guide is
required to understand the task.

1. Confirm this is Fran, the existing restricted build workspace and the
   assigned platform compiler's Serial environment. Establish which controls
   were delivered and which failing step is recorded. Identify the other
   unfinished environment if the evidence establishes it, but keep this visit
   focused on Serial.
2. Inspect the first substantive setup/solver/configure/link error, not the
   trailing summary. Separate access/group problems, stale overlay inventory,
   pending selected solves, missing source artifacts, runtime/module issues
   and package defects. Use the retained input checksums to distinguish the
   original state from this visit's permitted control update.
   Include the reported CCE MPI resume log: distinguish the fixed tracked
   namespace dispatch error from any subsequent package failure. Inspect that
   environment's current lock and repository config without installing it or
   forcing a new solve in this diagnostic phase.
3. Trace current overlay files against recorded inventory and recovery backups.
   Identify accepted changes, intentional but unregistered changes, missing
   support files and uncertain provenance. Report exact package paths and
   affected environments. Do not register, apply, restore or remove anything.
4. For the reported HDF5/NetCDF compression issue, trace the exact HDF5 hash,
   variants and prefix selected by NetCDF's existing lock, then compare with
   the prefix and compression configuration shown in the build/configure logs.
   Multiple HDF5 installations are normal. Installed zlib elsewhere does not
   establish that this HDF5 supports compression. If the live error differs,
   follow that evidence rather than presuming this diagnosis.
5. Inspect launcher/share helpers to confirm entry and status avoid recursive
   maintenance and routine work shares only recorded writes and skips historical journals.
   Keep whole-tree permission maintenance distinct from Spack solving latency.
6. Propose the smallest next repair and, separately, a reversible clean-baseline
   experiment for Serial if useful. Explain shared-repository/store impact and
   what would be retained. No reinstall, full rebuild, forced solve, overlay
   removal, compiler change or further source commit is authorized in this
   diagnostic phase; the source integration commits above are permitted. Do not
   push from Fran.

Direct manual Spack commands bypass CSE's output tracker and ownership
preflight, and do not automatically participate in its maintenance lock.
Coordinate those writers before any repair or controls refresh. During this
diagnostic phase use manual commands only for inspection; record their exact
environment and arguments. For later manual writes, use the prepared CSE shell
and the recorded environment, retain the changes, and have the owning builder
run explicit `permissions` with all writers stopped before handoff. These
controls cannot guarantee that arbitrary manual edits or resets preserve build
state. A fresh whole-workspace rebuild is not the default recovery path.

Prefer existing files/logs. Some nominally informational Spack commands populate
caches; if inspection would need a write or the existing sandbox blocks it,
inspect the existing lock/config and operator-captured logs instead. Do not rerun finite `cse-build` commands
inside the diagnostic phase: they acquire a maintenance lock or record/share
outputs. Report a missing live measurement and the exact proposed operator
command rather than loosening permissions.

Return the findings **in the agent's final response**, so they can be brought
back here. Retain the update evidence in the existing `BUILD-PROGRESS.md`. Include:

- Whether the startup refresh and fast permission path are verified, and the
  evidence or limitation for that conclusion.
- Serial's retained-lock/pending-overlay state and the first real failure.
- The current overlay changes, provenance gaps and affected environments.
- A ranked diagnosis, each supporting file/log and any missing evidence.
- The smallest proposed next action and a separate baseline-comparison plan.
- Any needed reusable update: repository, exact file/package and justification.

Stop after the report. The operator will decide the next changes after review.
Raw Spack mutations bypass CSE guards; future learning experiments need a
separate environment plus its own store, configuration, caches and views/modules.
An environment directory alone still uses the configured shared store.
