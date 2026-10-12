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

  : "${WORKDIR:?The site must supply WORKDIR}"
  export CSE_DIAG_DIR
  CSE_DIAG_DIR="$(mktemp -d "$WORKDIR/cse-fran-diagnosis.XXXXXX")"
  chmod 700 "$CSE_DIAG_DIR"
  find "$BUILD_WORKSPACE/environments" -type f \( -name spack.yaml -o -name spack.lock \) \
    -exec sha256sum {} + > "$CSE_DIAG_DIR/environment-inputs.before.sha256"
  tar -C "$BUILD_WORKSPACE" -cf "$CSE_DIAG_DIR/package-repos.before.tar" package-repos
  printf 'Checkpoint: %s\n' "$CSE_DIAG_DIR"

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
report the error rather than resetting or stashing them.

## 2. Check that entry and status are now fast

Run from the newly opened shell. The compiler name comes from its recorded
values; confirm the printed environment is the intended CCE Serial environment.

```bash
export CSE_SERIAL_ENV="${PLATFORM_COMPILER_NAME:?Prepared CSE shell required}/serial"
printf 'Workspace: %s\nSerial: %s\nEvidence: %s\n' \
  "$CSE_BUILD_WORKSPACE" "$CSE_SERIAL_ENV" "$CSE_DIAG_DIR"
test -r "environments/$CSE_SERIAL_ENV/spack.yaml"
time ./cse-build login status --environment "$CSE_SERIAL_ENV" \
  > "$CSE_DIAG_DIR/serial-status.log" 2>&1
cse_status_rc=$?
cat "$CSE_DIAG_DIR/serial-status.log"
printf 'status exit: %s\n' "$cse_status_rc"
./cse-build login overlay status > "$CSE_DIAG_DIR/overlay-status.log" 2>&1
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
full shared-workspace checks. Live filesystem timing still needs observation.

If either command fails, retain its log and proceed to the diagnostic agent.
A stale/missing overlay inventory is different from a permission failure.
Do not reconcile or remove overlays just to get past the error.

If the error identifies actual owner/group access problems, stop all writers
and have each builder who owns the affected files run this **once**, then retry
status:

```bash
./cse-build login permissions --permission-jobs 4
```

This explicit maintenance can take time. Skip it when there is no access issue
and no builder handoff to repair. It changes group/modes on owned generated
content; it does not repair foreign-owned files or descend through installed
prefixes. Retain the named paths/owners for the report if it fails. Never delete
`.cse-maintenance.lock`; its presence is normal. A lock-in-use error needs the
other operation to finish, not removal of its lock file.

## 3. Check Serial without forcing a new baseline

Run this selected check only if status and overlay inspection are clear. It
keeps an existing lock. If no lock exists, it performs the ordinary selected
solve and may create that missing Serial lock. It never forces replacement of
an existing lock. If you want inspection alone, skip the command and go to step 4.

```bash
time ./cse-build login concretize --environment "$CSE_SERIAL_ENV" \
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

If step 1 stopped before installing the guide, point Codex at the source copy
printed by `printf '%s\n' "$CONTENT/pilots/cse-pilot/templates/WORKSPACE-RECOVERY.md"`
and the retained existing workspace. Report the failed update step first.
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
| Permission-sharing and selected build/recovery implementation | `env/share-generated-permissions.sh`, `scripts/workspace-permissions.py`, `scripts/workspace-output-tracker.py`, `scripts/workspace-build.py` |
| Exact module/provider and host facts retained in the catalog | `catalog/profile.yaml`, `catalog/manifest.yaml` |
| Active Spack, build stage and builder-specific cache in the prepared shell | `SPACK_ROOT`, `CSE_BUILD_STAGE`, `SPACK_MISC_CACHE_PATH`, `SPACK_USER_STATE_ROOT` |
| Logs/checksums and recipe copy from this visit | `$CSE_DIAG_DIR`; if absent, locate the recent `cse-fran-diagnosis.*` directory under `WORKDIR` |

## Agent task and stopping point

This visit authorizes inspection and a report. It supersedes any broader
finish-the-build wording in older handoff documents. Read the actual manifests,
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
