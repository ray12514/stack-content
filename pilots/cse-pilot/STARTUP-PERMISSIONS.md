# Fast startup and permission maintenance

Interactive `./cse-build login`, `compute`, and `shell` check declared roots
without recursively repairing generated content. Finite Spack actions retain
Spack checkout/input/scope validation. Status performs no recursive maintenance.
Routine actions record the paths they write, including writes in child Spack
processes, and repair only those entries and their ancestors. A moved recipe/view
subtree is bounded to that action's destination. Failed preflight and unchanged
retained-lock checks have no output receipt and no recursive permission pass.
Partial action failures share only their recorded outputs, preserving the
original error status. Historical recovery snapshots and unrelated cache,
recipe, view and module entries are not discovered or repaired by routine work.
The finite-operation lock stays held during output sharing. Stop writers and
run explicit `permissions` before a builder handoff; final `verify` checks the
complete shared surfaces without repairing them. Umask/setgid cannot fix files
explicitly created as 0600/0700.

```bash
./cse-build login permissions                     # default: 4 workers
./cse-build login permissions --permission-jobs 16 # tune against Lustre results
./cse-build login status
```

The startup refresh also delivers `AGENTS.md`, `BUILD-AGENT.md` and
`BUILD-CONTEXT.yaml` to the existing workspace, on Fran as well as Blueback.
Agents load the operator's selected surface/context and preserve the shared
root specs. This update changes controls, not live recipes or environment specs.

Workers traverse disjoint subtrees once, change only differing owned entries,
preserve executable modes, skip symlinks and filesystem boundaries, and leave
installed prefixes under Spack's policy. The install root is checked without
descending into its database, locks or prefixes, including when it is nested
inside the workspace. Permissions are Unix group/mode maintenance, not a
recursive POSIX ACL migration. The operation reports visited/changed counts and
failures. A bad foreign-owned entry fails handoff with its path and owner UID.

`--permission-jobs` accepts 1–32; `CSE_PERMISSION_JOBS` sets the inherited default.
This budget is independent of `BUILD_JOBS`. More workers are not necessarily
faster on Lustre. Four is a starting point, not a promised optimum.

## Copy and paste on each system

This rollout also delivers `WORKSPACE-RECOVERY.md` alongside `BUILD-AGENT.md`
and `BUILD-CONTEXT.yaml`. Use that recovery guide to inspect setup failures,
resume the assigned unfinished environments and account for earlier manual
Spack changes. It does not change the workspace's recorded versions.

Let active builds finish and exit the old CSE shells, including their tmux
shells, before applying the update. Detaching tmux does not exit its shell.
From a fresh login prompt, enter Bash:

```bash
bash
```

Paste this complete block. It selects an existing saved session (asks which
one when several exist), checks out and fast-forwards `codex/cse-system-readiness`,
previews the startup refresh, applies it only if the preview succeeds, and opens
the updated session. Permission handoff remains a separate maintenance command. All commands
run in a subshell so an error stops the update without closing your login shell.
Use it once per workspace/system with writers stopped. The preparation tools
and original values must already be present from this trial's setup.

This update fetches public Stack Content over HTTPS without a GitHub login,
leaves the configured remote URLs unchanged, and never commits or pushes.
Git's pager is disabled, and the last command opens a fresh prepared shell
instead of reattaching an older tmux pane.

If a previous attempt stopped with `missing-value at values.package_repo.commit`
or `cse-build requires scripts/verify-overlay-inputs.py`, rerun this complete
block. It fetches the fix and installs the launcher with its runtime helpers in
one update. No separate candidate-preparation step or package-repo commit is
needed. Keep your recorded values and repository pin as they are. Those failed
checks stopped before any workspace controls were replaced.

The same update fixes `expected Spack 1.2.2 lockfile version 6` when
reconcretization reports a path under `.cse-build-recovery/` ending in
`spack.lock.before`. Spack 1.2.2 legitimately writes version 7 for grouped
environments. The previous recovery reader rejected that saved lock during the
graph comparison after the solve and restored the original manifest/lock. This
update accepts both supported formats in the recovery reader and repairs the
same format check in the retained full verifier. Keep the recovery records and
lock headers as they are. After updating, retry the original selected command
as shown under [Retry the grouped-lockfile failure](#retry-the-grouped-lockfile-failure).

For `overlay input changed`, `overlay input missing`, or `could not select a cache
for the reviewed overlay inputs`, this block installs the repair entry while
preserving the current recipe files and inventory. You can enter the shell even
while that inventory is stale. If Netlib-LAPACK and GSL were intentionally added
or edited, follow the registration block immediately below the update block.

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
  cse_sessions=("$cse_session_root"/*/*/activate.sh)
  case ${#cse_sessions[@]} in
    0)
      read -r -p 'Full path to your existing activate.sh: ' cse_session
      ;;
    1)
      cse_session="${cse_sessions[0]}"
      ;;
    *)
      PS3='Select the system/trial to update: '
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
    refs/heads/codex/cse-system-readiness:refs/remotes/origin/codex/cse-system-readiness
  if cse_update_git -C "$CONTENT" show-ref --verify --quiet refs/heads/codex/cse-system-readiness; then
    if ! cse_update_git -C "$CONTENT" merge-base --is-ancestor \
      refs/heads/codex/cse-system-readiness refs/remotes/origin/codex/cse-system-readiness; then
      printf 'Stopped: the local rollout branch contains unpublished commits; preserve/review them before updating.\n' >&2
      exit 1
    fi
    cse_update_git -C "$CONTENT" checkout --no-overwrite-ignore codex/cse-system-readiness
  else
    cse_update_git -C "$CONTENT" checkout --no-overwrite-ignore -b codex/cse-system-readiness --track origin/codex/cse-system-readiness
  fi
  cse_update_git -C "$CONTENT" merge --ff-only --no-edit --no-overwrite-ignore origin/codex/cse-system-readiness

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

A failed preview stops before replacing controls. The update supplies missing
recovery/overlay helpers, preserves padding, environment YAML, locks and
installed packages, and prepares the cache selector when necessary. Existing
Composer and Inspector binaries need no update for this fix.

If both builders own private-mode output, each owner must run `permissions`
after writers stop; it reports any remaining foreign-owned paths instead of
changing another owner's files. The receiving builder then runs `status`.

## Retry the grouped-lockfile failure

After the update block opens the prepared shell, retry the original selected
command and continue that environment:

```bash
(
  set -e
  ./cse-build login concretize --environment cce/core --reconcretize
  ./cse-build login resume --environment cce/core
)
```

The timestamped `spack.lock.before` is a saved recovery copy, not an active
workspace lock. Keep it; no journal deletion or lock-header edit is needed.
The startup update preserves every environment's manifest and lock. Only the
selected CCE lock can change during the explicit solve. The update itself does
not require solving other environments. Use the existing `install --surface
platform` workflow when the platform's other environments are ready.

## Register the intentional Netlib-LAPACK and GSL overlays

After the update block opens the prepared shell, paste this complete block:

```bash
(
  set -e
  ./cse-build login overlay reconcile \
    --package netlib-lapack --package gsl --dry-run
  ./cse-build login overlay reconcile \
    --package netlib-lapack --package gsl
  ./cse-build login status
)
```

The preview names the exact inventory changes and reports each package as `new`,
`changed`, or `already-recorded`. This resolves both intentional changes in one
inventory update, including the case where GSL was already recorded and therefore
produced no error. If a named recipe is absent from the active workspace, or a
recipe still references a missing patch, the command names that path and stops
without registering anything. Changes outside the two named packages also stop
registration. Supply the complete intended files or explicitly select the other
intentional packages; do not invent placeholder patches.

`changed`/`missing` compare files with the previous inventory; they do not by
themselves diagnose a permissions failure. A new recipe normally appears as
`unrecorded`. No GSL error alone does not prove which GSL recipe Spack selects.

Registration preserves recipe bytes, install-tree padding, installed packages,
and every existing lock. Because the old inventory contains hashes without the
old recipe contents, it conservatively flags existing locks for selected
reconcretization before a future build. It does not reconcretize completed GCC
environments. Use the [selected CCE recovery commands](OVERLAY-RECOVERY.md#2-reconcretize-only-the-environment-being-repaired)
before resuming the environment you are repairing. `overlay restore --record ID`
undoes only this registration; it cannot undo recipe edits made beforehand.

Until registration succeeds, interactive entry and `permissions` use a separate
inspection cache. Run build work through `cse-build`; raw Spack commands typed
inside that shell do not run the launcher's preflight checks.

## Fran HDF5 and NetCDF live edits

If the inventory reports changed HDF5 plus unrecorded `netcdf-c`, `netcdf-cxx`
and `netcdf-fortran`, selecting only HDF5 for reconciliation must fail. Inspect
all four complete recipe directories against retained original sources. Restore
unintended edits; when all four corrections are reviewed, preview their
registration together:

```bash
./cse-build login overlay reconcile --package hdf5 --package netcdf-c \
  --package netcdf-cxx --package netcdf-fortran --dry-run
```

Review the affected-lock report, then repeat without `--dry-run` only for those
reviewed edits. Reconciliation records recipe bytes, not successful builds.
Retain the original failure log and validate the correction with the same
compiler after a selected solve. Every environment using this repository can
be affected; a selected Serial solve does not clear other locks' pending impact.

Keep the shared root specs in `environments/cce/serial/spack.yaml`. Recorded
includes carry machine configuration. Adding `^zlib` constrains a dependency;
it does not request embedding zlib inside HDF5 or guarantee a fresh build.
Diagnose the first HDF5 configure/link error and the concrete compression
provider before changing recipes or dependency policy. See
[Spack's dependency syntax](https://spack.readthedocs.io/en/latest/spec_syntax.html#dependencies).

## Direct Spack solves and pending CSE records

`spack -e ... concretize` can successfully solve an environment without clearing
CSE's pending overlay record. The CSE command records successful completion as
well as the current lock hash. Matching hashes alone do not clear that record.
`Workspace overlay inventory passed` only confirms that the recipe files match
the recorded inventory; it does not confirm that affected locks were reconciled.

Use `cse-build login concretize --environment COMPILER/LANE --reconcretize` for
each environment listed in `Recipe changes require explicit selected
reconcretization before build`. An `install --surface platform` checks every
environment on the recorded platform compiler surface, including ones that
already have installed packages. Running a direct Spack solve for all eight
environments does not satisfy that CSE record check.

For a complete CCE/platform pass, the following block reconcretizes the four
platform environments in order and starts the familiar platform installation.
It preserves GCC locks and installed prefixes; the selected CCE locks can change,
and any newly selected hashes will need building. Existing matching installations
are reused. For a focused retry, `resume --environment COMPILER/LANE` also accepts
login context and leaves view/module refresh separate.

Coordinate with the other builder so one finite CSE command runs in this workspace
at a time. From its root on the login node, enter the prepared Bash shell:

```bash
./cse-build login shell
```

Then paste this complete block. Compiler and MPI names come from the workspace:

```bash
(
  set -e
  : "${CSE_BUILD_WORKSPACE:?Enter the prepared CSE shell first}"
  : "${PLATFORM_COMPILER_NAME:?The prepared shell must select the platform compiler}"
  : "${PLATFORM_MPI_NAME:?The prepared shell must select the platform MPI}"
  cd "$CSE_BUILD_WORKSPACE"

  ./cse-build login status --surface platform

  for cse_environment in \
    "$PLATFORM_COMPILER_NAME/core" \
    "$PLATFORM_COMPILER_NAME/common" \
    "$PLATFORM_COMPILER_NAME/serial" \
    "$PLATFORM_COMPILER_NAME/mpi-$PLATFORM_MPI_NAME"
  do
    ./cse-build login concretize \
      --environment "$cse_environment" --reconcretize
  done

  ./cse-build login install --surface platform
)
```

`another finite workspace operation is active` is a separate lock-acquisition
failure. The block stops at `status` if another operation still holds that lock.
Let the active operation finish, or have its operator cancel it from its original
session and wait for cleanup, before retrying. Do not delete
`.cse-maintenance.lock`: its continued existence is normal, and removing the file
can let two operations use different lock files at the same path. Do not mark
overlay records resolved by hand just to suppress the reconcretization check.

If the lock message persists when both builders have finished their commands,
retain the complete output of one failed invocation, in order. A failure before
input verification and one inside a later helper need different diagnosis.

## Update an existing workspace

The same update applies before concretization, with partial locks/installations,
or after all packages are installed. Perform it **between commands**: stop
writers and exit old prepared shells/tmux build shells first. Detaching tmux is
not enough. Old shells retain their original exit hook until they exit. Stop
writers in other workspaces that share these caches during permission handoff.
The finite-operation lock blocks concurrent guarded builds and refreshes; it
cannot detect direct Spack commands inside a shell or older unguarded launchers.

Use the saved operator session to restore `CONTENT`, `STACK_COMPOSER`,
`CSE_PYTHON`, `BUILD_VALUES`, and `BUILD_WORKSPACE`, following
[Control refresh](CONTROL-REFRESH.md#1-restore-this-systems-operator-session).
Select a clean `stack-content` checkout at `codex/cse-system-readiness` (built on the
committed recovery controls). Existing Composer/Inspector binaries need no
change for this fix. Use the original values for this exact workspace, including
its existing paths, runtime and group; do not create a new trial or re-render
over the workspace.

In Bash, preview first:

```bash
"$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py" \
  --composer "$STACK_COMPOSER" \
  --blueprint "$CONTENT/pilots/cse-pilot" \
  --values "$BUILD_VALUES" --workspace "$BUILD_WORKSPACE" \
  --scope startup --dry-run
```

This stages `cse-build`, the shell setup/RC, permission helpers, the overlay
verifier, workspace-input preflight, recovery/build/overlay/module-preview
helpers, and `BUILDER-HANDOFF.md` together. Only their templates and input
requirements are passed to Composer. Repository configuration is not rendered,
and no tag is resolved or replaced with a different builtin commit.

When `overlay-inventory.json` is absent, the update records the **existing local
recipe bytes** for subsequent change detection. It does not copy newer recipes
or claim that the captured bytes prove a past review. Existing inventories are
checked and preserved; a mismatch is reported without blocking delivery of repair
controls and still blocks finite build work until explicit registration. The
workspace's original full lock verifier retains its package policy. If it has
the known version-6-only lock reader, the update changes only that format gate
to accept Spack 1.2.2 versions 6 and 7; all other verifier bytes stay intact.
An already repaired or custom verifier is preserved. Status uses a separate
input preflight so an older verifier cannot accidentally require all eight locks.

If the old configuration uses a literal misc-cache path, the update changes only
that line to `misc_cache: ${SPACK_MISC_CACHE_PATH}`. This selects a per-builder
partition beneath the same recorded cache root. Every other configuration byte,
including **install-tree root and padding**, stays intact, as do environment
YAML, locks, catalog, recipes and installed packages. A single rollback record
in `.cse-control-refresh/` covers the complete bundle, optional inventory,
cache-selector change and lock-format repair. The preview reports every
selected file.

After a successful preview, apply the same command without `--dry-run`:

```bash
"$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py" \
  --composer "$STACK_COMPOSER" \
  --blueprint "$CONTENT/pilots/cse-pilot" \
  --values "$BUILD_VALUES" --workspace "$BUILD_WORKSPACE" \
  --scope startup
cd "$BUILD_WORKSPACE"
./cse-build login permissions
./cse-build login status
./cse-build login
```

Run the one-time repair as each builder who owns outstanding private-mode output,
then have the receiving builder run `status`. No solve or package rebuild is
required. Repeat per system with that system's saved session and workspace.
A source checkout update alone does not update already-rendered workspaces.

## Validation

The regression tests exercise real prepared-shell entry/exit, single-pass repair
with 1/4/16/32 workers, executable preservation, symlink isolation, nested-root
handling, protected install prefixes, and unchanged-entry repeats. Refresh tests
cover empty, partially built and completed workspaces, preserving the bytes,
modes and timestamps of protected inputs. The real Composer CLI test also starts
with missing runtime helpers, a literal cache path and an older full lock
verifier, then runs permissions, status and shell entry through the updated
launcher using a pinned Git fixture and a Spack command stub that executes the
real Python helpers. It checks rollback and retention of existing recipe bytes.
They also check mutual exclusion between refresh and guarded finite operations.
Runtime helper syntax remains Python 3.6-compatible and uses only the standard
library. Local macOS results do not predict Lustre latency; measure on an
isolated scratch fixture before selecting 16 or 32 workers for site maintenance.

The production helper's local 500-package run used 50,000 files and 2,501
directories, plus an outside-target symlink. Times include process startup;
fixture creation, reset and independent verification are outside the timer.
Each row is one run on local macOS storage; other local tests ran concurrently.

| Workers | Repair required | Already correct |
|---:|---:|---:|
| 1 | 4.141 s | 1.101 s |
| 4 | 2.842 s | 0.603 s |
| 16 | 1.784 s | 0.646 s |
| 32 | 1.979 s | 0.746 s |

Every already-correct run made zero permission updates. Root-only checks
visited one directory in 0.197–0.307 seconds including Python startup. This is
a helper measurement, not an end-to-end login timing. See the
[raw results](benchmarks/permissions-500-local.json).

To repeat safely on Lustre (creates and removes its own temporary fixture):

```bash
python3 "$CONTENT/pilots/cse-pilot/scripts/benchmark-workspace-permissions.py" \
  --temporary-parent "$WORKDIR" --packages 500 --files-per-package 100 \
  --jobs 1 4 16 32 > "$BUILD_EVIDENCE/permission-benchmark.json"
```

The benchmark accepts a helper path via `--helper`, never an existing tree to
repair. Runtime validation here covered macOS Python 3.9 and 3.14, plus Python
3.6 syntax checks. Linux/Lustre timing and the site's ACL behavior remain site
acceptance checks.
