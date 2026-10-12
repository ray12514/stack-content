# Fran: update CSE controls, check Serial, then diagnose

This is the complete procedure for the current visit. Run the steps in order.
You do not need to open other Markdown guides. The generated
`BUILD-CONTEXT.yaml` supplies the actual workspace paths and pinned runtime;
the path map and agent instructions are included below.

The order is: **update controls → check startup/status → check the existing
Serial lock → point the running Codex session at this guide → bring back its report**. This round
preserves your teammate's overlays and build inputs. Removing overlays for a
clean baseline is a possible later experiment, after the report; it is not
part of today's update.

## 0. Return with local permission fixes

Use the Codex session already running on Fran. Local changes cannot be pushed
back from Fran, so keep their evidence there and compare them before replacing
any controls. A summary establishes the desired behavior; it does not establish
that every local edit is redundant.

If the workspace copy of this guide is old, fetch the new guide without merging
or replacing any source files. In the saved operator session, where `CONTENT`
and `WORKDIR` are set, run:

```bash
(
  set -e
  : "${CONTENT:?Source the existing Fran activate.sh first}"
  : "${WORKDIR:?Site WORKDIR required}"
  GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false git -C "$CONTENT" \
    -c credential.helper= -c credential.interactive=false \
    fetch https://github.com/ray12514/stack-content.git refs/heads/codex/cse-fast-login
  cse_return_guide="$(mktemp "$WORKDIR/cse-fran-recovery.XXXXXX.md")"
  chmod 600 "$cse_return_guide"
  git -C "$CONTENT" show FETCH_HEAD:pilots/cse-pilot/templates/WORKSPACE-RECOVERY.md \
    > "$cse_return_guide"
  printf 'Tell the running agent to read: %s\n' "$cse_return_guide"
)
```

Paste this sentence into that agent, replacing `GUIDE_PATH` with the printed
path:

> Read GUIDE_PATH, locate the existing Fran CCE workspace from its saved operator session, preserve and compare its local permission-control changes and BUILD-PROGRESS.md against upstream, follow this guide to update only the controls and diagnose Serial, and report issues without changing overlays, specs, existing locks, package versions or installed packages.

The agent should follow these reconciliation rules before step 1 applies a
refresh:

1. Stop writers, locate the actual source checkout and workspace, and inspect
   `git status`, source diffs, generated controls and `BUILD-PROGRESS.md`. Save
   source patches, any locally committed changes, untracked edited controls and
   copies of generated controls outside the workspace's recovery history. Step
   1 creates the initial checkpoint even if its clean-source gate stops.
2. Fetch first and compare; do not run a blind `git pull` on dirty files. Compare
   local source changes with the fetched templates and compare local generated
   controls with a startup-refresh preview rendered for this workspace's saved
   values. Focus on `cse-build`, `env/share-generated-permissions.sh`,
   `scripts/workspace-permissions.py`, `scripts/workspace-build.py`, overlay and
   recovery helpers, and both output-tracker scripts. Check any local generator
   edits too. Rendered shell files must be compared with rendered upstream
   controls, not raw Jinja templates.
3. Use upstream's recorded-output cleanup and selected-snapshot ownership
   preflight for conflicting permission hunks. Preserve any separate useful
   local fix in the checkpoint and report it for upstream integration. Only
   redundant control edits may be discarded after their patch/copy is saved.
   Do not choose `ours` or `theirs` for the entire repository, use
   `reset --hard`, or delete untracked files. Generated controls are updated
   together by the refresh, not by copying a few scripts over an old runtime.
4. For uncommitted redundant source edits, restore only the reviewed source
   paths to their current checked-in version, then fast-forward to fetched
   upstream. If local commits diverge, first save their commit IDs and a Git
   bundle, compare every unique commit, and report the exact integration needed;
   the updater's fast-forward gate will stop. Do not invent a merge conflict
   where the changes exist only in generated workspace files. No push from
   Fran is required. Existing locks, overlays, journals and progress stay on
   Fran throughout.

## 1. Log in and update the existing workspace

On Fran's native login node, let active builds finish and stop other writers,
including manual Spack commands. Exit old prepared shells; detaching tmux does
not exit its shells. Start from a fresh login with no active Spack environment.
Keep the site's `WORKDIR` and module setup. Enter Bash:

```bash
bash
```

Paste the whole block below. Select the **existing Fran trial**, not a new trial.
If its session is stored elsewhere, enter that existing `activate.sh` path.
The block updates Stack Content to **`codex/cse-fast-login`**, previews the
startup refresh and applies it only after a successful preview. It uses the
saved values for this exact workspace and then opens a fresh prepared shell.
A failure stops the subshell and leaves your login open; retain the exact error.

Only Stack Content needs pulling for this controls update. Stack Planning's
matching branch is also `codex/cse-fast-login`, but pulling it is not required
here. Existing Composer and Inspector binaries are sufficient. Keep the
recorded Spack, builtin recipes, compiler/package versions, target and padding.

The checkpoint saves existing manifest/lock checksums and a copy of the live
package repository under a new private directory in `WORKDIR`. It is retained
for inspection, not automatically restored or registered. No environment is
re-rendered. The refresh can update runtime controls, initialize a missing
inventory from current recipe bytes, select the existing per-builder cache and
repair the known grouped-lockfile format gate; existing recipe bytes, specs,
locks, catalog and installed packages are retained.

```bash
(
  set -e
  set -o pipefail
  cse_update_git() {
    GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false GIT_EDITOR=false GIT_MERGE_AUTOEDIT=no \
      command git --no-pager "$@"
  }

  if [ -n "${SPACK_ENV:-}" ]; then
    printf 'Start from a fresh login shell with no active Spack environment.\n' >&2
    exit 1
  fi

  shopt -s nullglob
  cse_session_root="${WORK_ROOT:-$HOME/STACK_TESTING}/operator-sessions"
  cse_sessions=("$cse_session_root"/fran/*/activate.sh)
  case ${#cse_sessions[@]} in
    0)
      read -r -p 'Full path to the existing Fran activate.sh: ' cse_session
      ;;
    1)
      cse_session="${cse_sessions[0]}"
      ;;
    *)
      PS3='Select the existing Fran trial to update: '
      select cse_session in "${cse_sessions[@]}"; do
        [ -n "$cse_session" ] && break
      done
      ;;
  esac
  test -r "$cse_session"
  source "$cse_session"

  printf '\nUpdating workspace: %s\nUsing values: %s\n' "$BUILD_WORKSPACE" "$BUILD_VALUES"
  test -r "$BUILD_WORKSPACE/workspace-manifest.yaml"
  test -r "$BUILD_VALUES"
  test -x "$CSE_PYTHON"
  test -r "$STACK_COMPOSER"
  "$CSE_PYTHON" -c 'import yaml'

  : "${WORKDIR:?The site must supply WORKDIR}"
  export CSE_DIAG_DIR
  CSE_DIAG_DIR="$(mktemp -d "$WORKDIR/cse-fran-diagnosis.XXXXXX")"
  chmod 700 "$CSE_DIAG_DIR"
  cse_update_git -C "$CONTENT" status --short > "$CSE_DIAG_DIR/source-status.before.txt"
  cse_update_git -C "$CONTENT" rev-parse HEAD > "$CSE_DIAG_DIR/source-head.before.txt"
  cse_update_git -C "$CONTENT" diff --binary > "$CSE_DIAG_DIR/source-working.before.patch"
  cse_update_git -C "$CONTENT" diff --cached --binary > "$CSE_DIAG_DIR/source-staged.before.patch"
  cse_controls=(cse-build env scripts)
  for cse_note in BUILD-PROGRESS.md WORKSPACE-RECOVERY.md BUILD-CONTEXT.yaml; do
    [ ! -f "$BUILD_WORKSPACE/$cse_note" ] || cse_controls+=("$cse_note")
  done
  tar -C "$BUILD_WORKSPACE" -cf "$CSE_DIAG_DIR/controls.before.tar" "${cse_controls[@]}"
  cse_inputs=("$BUILD_WORKSPACE"/environments/*/*/spack.yaml "$BUILD_WORKSPACE"/environments/*/*/spack.lock)
  [ "${#cse_inputs[@]}" -gt 0 ]
  sha256sum -- "${cse_inputs[@]}" > "$CSE_DIAG_DIR/environment-inputs.before.sha256"
  tar -C "$BUILD_WORKSPACE" -cf "$CSE_DIAG_DIR/package-repos.before.tar" package-repos
  printf 'Checkpoint: %s\n' "$CSE_DIAG_DIR"

  if ! cse_update_git -C "$CONTENT" diff --quiet || ! cse_update_git -C "$CONTENT" diff --cached --quiet; then
    cse_update_git -C "$CONTENT" status --short
    printf 'Stopped: stack-content has tracked local edits; no refresh was applied.\n' >&2
    exit 1
  fi

  cse_update_git -C "$CONTENT" -c credential.helper= -c credential.interactive=false \
    fetch https://github.com/ray12514/stack-content.git \
    refs/heads/codex/cse-fast-login:refs/remotes/origin/codex/cse-fast-login
  if cse_update_git -C "$CONTENT" show-ref --verify --quiet refs/heads/codex/cse-fast-login; then
    if ! cse_update_git -C "$CONTENT" merge-base --is-ancestor \
      refs/heads/codex/cse-fast-login refs/remotes/origin/codex/cse-fast-login; then
      printf 'Stopped: the local rollout branch contains unpublished commits; preserve/review them before updating.\n' >&2
      exit 1
    fi
    cse_update_git -C "$CONTENT" checkout --no-overwrite-ignore codex/cse-fast-login
  else
    cse_update_git -C "$CONTENT" checkout --no-overwrite-ignore -b codex/cse-fast-login --track origin/codex/cse-fast-login
  fi
  cse_update_git -C "$CONTENT" merge --ff-only --no-edit --no-overwrite-ignore origin/codex/cse-fast-login

  cse_refresh=(
    "$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py"
    --composer "$STACK_COMPOSER"
    --blueprint "$CONTENT/pilots/cse-pilot"
    --values "$BUILD_VALUES"
    --workspace "$BUILD_WORKSPACE"
    --scope startup
  )
  "${cse_refresh[@]}" --dry-run
  "${cse_refresh[@]}"

  cd "$BUILD_WORKSPACE"
  export CSE_PERMISSION_JOBS=4
  printf '\nStartup update complete. Opening the updated CSE session.\n'
  exec ./cse-build login shell
)
```

Continue only after `Startup update complete` appears and the new prepared
shell opens. That shell inherits `CSE_DIAG_DIR`. The guide is now also available
as `WORKSPACE-RECOVERY.md` in the build workspace. If the checkout has local edits
or unpublished rollout commits, the block stops; preserve those edits and
return to section 0's reconciliation rules before retrying the update.

## 2. Check that entry and status are now fast

Run from the newly opened shell. The compiler name comes from its recorded
values; confirm the printed environment is the intended CCE Serial environment.

```bash
export CSE_SERIAL_ENV="${PLATFORM_COMPILER_NAME:?Prepared CSE shell required}/serial"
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

If either command fails, retain its log and proceed to the diagnostic agent.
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
an existing lock. If you want inspection alone, skip the command and go to step 4.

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

## 4. Point the Codex session that is already running at this guide

Keep your existing Codex session. No launcher, container entry, gateway update
or agent-start script is needed.

The source copy of this single file is
`$CONTENT/pilots/cse-pilot/templates/WORKSPACE-RECOVERY.md`. Step 1 also installs
it as `$BUILD_WORKSPACE/WORKSPACE-RECOVERY.md`. The workspace directory comes
from the **existing saved Fran operator session**; do not guess a replacement
path. If Codex was started before that session was activated, give it the
printed workspace and guide paths explicitly because its environment will not
inherit variables exported later in another shell.

From the prepared shell, print the exact paths to paste into your existing
Codex chat:

```bash
printf 'Workspace: %s\nRead: %s\nEvidence: %s\n' \
  "$CSE_BUILD_WORKSPACE" "$CSE_BUILD_WORKSPACE/WORKSPACE-RECOVERY.md" "$CSE_DIAG_DIR"
```

Then paste this one-sentence instruction, replacing `WORKSPACE_PATH` and
`EVIDENCE_PATH` with those printed paths:

> Work in WORKSPACE_PATH, read its WORKSPACE-RECOVERY.md, and diagnose the Fran CCE Serial workspace using EVIDENCE_PATH and the existing configs, overlays, locks and build logs; verify the controls update and fast permission path, then report findings and a proposed baseline plan without changing recipes, specs, locks, packages, permissions, configuration or repository history.

If step 1 stopped before installing the guide, keep using the freshly fetched
guide from section 0 and the retained existing workspace; the source copy may
still be old. Report the failed update step first.
This is an instruction to diagnose, not to restart or complete a build.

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

The controls update, checkpoints and nonforced selected checks above are
authorized. After that, the investigation phase authorizes inspection and a
report. It supersedes any broader finish-the-build wording in older handoff
documents. Read the actual manifests,
configuration, recipes and logs above as evidence; no other Markdown guide is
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
   removal, compiler change, commit or push is authorized in this agent phase.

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
back here without creating or editing a workspace report. Include:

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
