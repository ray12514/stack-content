# Fran: agent-led controls update and Serial diagnosis

## Copy this prompt into the agent already running on Fran

Copy the entire text block below into your existing agent. The agent performs
all terminal commands, source reconciliation, refresh and checks. No separate
human shell commands, path substitutions or agent launcher are required.

```text
Update the existing Fran CCE workspace using this single guide: locate its saved operator session and Stack Content checkout from the current workspace context, fetch https://github.com/ray12514/stack-content.git branch codex/cse-fast-login, and read pilots/cse-pilot/templates/WORKSPACE-RECOVERY.md from the fetched revision before changing files. Preserve BUILD-PROGRESS.md, local source/control edits, overlays, manifests and locks; compare our Fran permission fixes with upstream, perform the Git pull/merge and resolve conflicts hunk by hunk using the behavior and tests in the guide, retaining useful local fixes. Test the reconciled controls, finish any merge, preview and apply only the startup-controls refresh to the existing workspace, then run syntax, status, rejected-preflight, selected Serial concretization, permission and final verify checks as directed. Carry the authorized update through completion without handing terminal steps back to me; report the commits, reconciliation decisions, timings, test results and remaining Serial issues. Preserve existing specs, locks, overlays, versions, runtime pins and installed packages; propose any forced solve, ownership transfer or rebuild for later review. Do not push from Fran.
```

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
  check ownership only in its live `.spack-env/repos`; a foreign owner gets an
  actionable recovery error. An unchanged retained lock skips that scan.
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
PYTHONDONTWRITEBYTECODE=1 "$CSE_PYTHON" -m pytest \
  pilots/cse-pilot/tests/test_routine_permission_outputs.py \
  pilots/cse-pilot/tests/test_workspace_permissions.py \
  pilots/cse-pilot/tests/test_workspace_build.py \
  pilots/cse-pilot/tests/test_workspace_overlay.py \
  pilots/cse-pilot/tests/test_overlay_recovery.py \
  pilots/cse-pilot/tests/test_toolchain_templates.py \
  pilots/cse-pilot/tests/test_startup_refresh_cli.py \
  pilots/cse-pilot/tests/test_refresh_workspace_controls.py -q
```

Use an existing suitable test Python, or create an isolated test environment in
`CSE_DIAG_DIR` with the repositories' documented test dependencies and the
recorded Composer source if the build Python lacks them. Preserve the live
Spack/runtime Python. Some tests need process-session inspection and local
multiprocessing sockets; retain an actual host-policy block as a limitation,
not as a passing test. The upstream suite passed 261 tests before this handoff;
that does not replace validation of a locally reconciled implementation.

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
printf 'Updated workspace: %s\nSelected Serial: %s\n' "$BUILD_WORKSPACE" "$CSE_SERIAL_ENV"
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

A real selected solve also checks ownership only under that environment's live
`.spack-env/repos` tree. An unchanged retained-lock check does not scan it. If
preflight names a foreign owner, it stops before creating a solve record or
changing the manifest/lock. Group-writable modes do not fix Spack's explicit
chmod when it replaces provenance files. With writers stopped, inspect just
the named path and its parent using `stat -c '%U %u %G %g %a %n' PATH`; retain
that output. The recovery choices are for the owning builder to perform the
reviewed selected solve, or for a site administrator to transfer ownership of
only the selected `.spack-env/repos` tree to the receiving builder while
preserving its bytes and group. Then retry the same selected action. Ownership
transfer and a fresh solve are proposed follow-up actions during this
diagnostic visit, not actions for the agent to execute now. Do not repeatedly
run `permissions` as a different owner, delete `.spack-env`/snapshots, or rebuild
all environments to work around this error.

## 3. Check Serial without forcing a new baseline

Run this selected check only if status and overlay inspection are clear. It
keeps an existing lock. If no lock exists, it performs the ordinary selected
solve and may create that missing Serial lock. It never forces replacement of
an existing lock. If preflight rejects it, retain that error and continue the diagnosis; do not
force a new solve.

```bash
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
