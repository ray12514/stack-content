# Update Blueback for CSE Builds and Modules

**[Start the Blueback closure trial](MONDAY.md)** for a new workspace and eight fresh locks. Keep the existing release intact.

Use this page on Blueback. It finds this system's existing saved session, updates the CSE launcher and recovery files, and checks the retained builds. The system name is already filled in. You only choose the existing trial when more than one is available.

If you only need the SBOM from an existing build, go to [Download the SBOMs for one environment](#download-the-sboms-for-one-environment).

Work from a fresh login prompt after builds and maintenance have stopped. Exit old prepared CSE shells, including shells inside tmux. Run one block at a time and stop at a failure.

## Where to start

Run the first update block from a fresh login prompt in Bash. Your current
folder does not matter. The block finds the saved operator session, reads its
BUILD_WORKSPACE path, updates that existing workspace, then enters its prepared
shell. Run the later blocks in that shell.

WORK_ROOT is the operator area containing source checkouts and saved sessions;
BUILD_WORKSPACE is the existing CSE build workspace. The block reads these
values from the saved activation file. It asks for the file's path if it cannot
find it. It does not create a new session or choose new deployment roots.

A workspace made by init-workspace should already contain
workspace-manifest.yaml. This is the workspace's identity/input record, not
an environment's spack.yaml or spack.lock. The optional older-workspace gap is
inputs/cse-trials-build-values.yaml; the update already falls back to the
recorded BUILD_VALUES file when that snapshot is absent.

To check the manifest now, go to the workspace you normally build from and run:

```bash
pwd
ls -l ./cse-build ./workspace-manifest.yaml
```

If the manifest is missing or unreadable, stop before the update and retain the
workspace path and command output. Check the saved session's workspace path
and any retained copy/backup first. Do not create a guessed manifest or rerun
init-workspace over an existing build to make this check pass.

## 1 Update the existing workspace

Enter Bash first:

```bash
bash
```

Copy this entire block. It fetches the public Stack Content update over HTTPS, preserves local edits, and stops if the rollout branch has unpublished commits. The refresh previews its changes before applying them. It keeps the existing package requests, locks, recipes, catalog and installed packages.

The preparation Python and Composer artifact from the original setup must already be present. This launcher update needs no Inspector or Composer rebuild. If they are missing, use the [preparation-tool instructions](../../pilots/cse-pilot/CONTROL-REFRESH.md#2-select-the-maintenance-tools-and-values) before continuing.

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
  cse_sessions=("$cse_session_root"/blueback/*/activate.sh)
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
  test "$SYSTEM_NAME" = blueback || {
    printf 'Stopped: the selected session is not Blueback.\n' >&2
    exit 1
  }

  printf '\nUpdating workspace: %s\nUsing values: %s\n' "$BUILD_WORKSPACE" "$BUILD_VALUES"
  if [ ! -r "$BUILD_WORKSPACE/workspace-manifest.yaml" ]; then
    printf 'Stopped: workspace manifest is missing or unreadable: %s\n' \
      "$BUILD_WORKSPACE/workspace-manifest.yaml" >&2
    printf 'Check the saved session path or retained workspace records. No controls were refreshed.\n' >&2
    printf 'Do not reinitialize this existing build or create a guessed manifest.\n' >&2
    exit 1
  fi
  test -x "$CSE_PYTHON"
  test -r "$STACK_COMPOSER"
  "$CSE_PYTHON" -c 'import yaml'

  cse_recorded_values="$BUILD_WORKSPACE/inputs/cse-trials-build-values.yaml"
  if [ ! -r "$cse_recorded_values" ]; then
    cse_recorded_values="$BUILD_VALUES"
  fi
  test -r "$cse_recorded_values"
  export CSE_ROLLOUT_RECORD="$BUILD_EVIDENCE/readiness-$(date -u +%Y%m%dT%H%M%SZ)"
  install -d -m 2770 -g "$CSE_GROUP" "$CSE_ROLLOUT_RECORD"
  cp -p "$cse_recorded_values" "$CSE_ROLLOUT_RECORD/recorded-build-values.yaml"
  export REFRESH_VALUES="$CSE_ROLLOUT_RECORD/recorded-build-values.yaml"
  find "$BUILD_WORKSPACE/environments" -name spack.lock -type f \
    -exec sha256sum {} + > "$CSE_ROLLOUT_RECORD/locks.before.sha256"
  sha256sum "$STACK_COMPOSER" "$BUILD_WORKSPACE/cse-build" \
    > "$CSE_ROLLOUT_RECORD/tools.before.sha256"
  printf 'Update records: %s\n' "$CSE_ROLLOUT_RECORD"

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
    --values "$REFRESH_VALUES"
    --workspace "$BUILD_WORKSPACE"
    --scope startup
  )
  "${cse_refresh[@]}" --dry-run
  "${cse_refresh[@]}"

  git -C "$CONTENT" rev-parse HEAD > "$CSE_ROLLOUT_RECORD/content.commit"
  cd "$BUILD_WORKSPACE"
  export CSE_PERMISSION_JOBS=4
  printf '\nStartup update complete. Opening the updated CSE session.\n'
  exec ./cse-build login shell
)
```

The block opens the updated prepared shell. Run the next blocks there. It prints the record directory and workspace path; keep them for this visit. A nonstandard saved-session location is requested interactively.

## 2 Check shared access and the locks

```bash
(
  set -e
  set -o pipefail
  ./cse-build login permissions 2>&1 | tee "$CSE_ROLLOUT_RECORD/permissions.log"
  ./cse-build login status 2>&1 | tee "$CSE_ROLLOUT_RECORD/status.log"
  ./cse-build login verify 2>&1 | tee "$CSE_ROLLOUT_RECORD/verify.log"
  sha256sum --check "$CSE_ROLLOUT_RECORD/locks.before.sha256"
)
```

Each owner of shared output runs the permissions pass with writers stopped. If verification reports recipe changes, inspect them before registering or rebuilding anything. A passing verification checks the inputs and locks; it does not establish that every package is installed.

## 3 Check installation in all eight environments

This check uses Spack's selected Python. You do not need to load or activate
trial Miniforge. Check the selected interpreter from this prepared shell:

```bash
spack python --path
spack python -V
```

If an earlier copy failed with `multiple statements found while compiling a
single statement`, use the corrected block below. That error occurs before
packages are inspected; it is not evidence that they need rebuilding. If you
completed step one before this correction, repeat it from a fresh login so the
launcher's module check receives the same fix, then return here. See
[preparation Python and Spack Python](../../pilots/cse-pilot/SYSTEM-READINESS.md#preparation-python-and-spack-python)
if you need to select a different interpreter.

```bash
(
  set -e
  cse_missing_environments=0
  for cse_environment in \
    "$SHARED_COMPILER_NAME/core" \
    "$SHARED_COMPILER_NAME/common" \
    "$SHARED_COMPILER_NAME/serial" \
    "$SHARED_COMPILER_NAME/mpi-$SHARED_MPI_NAME" \
    "$PLATFORM_COMPILER_NAME/core" \
    "$PLATFORM_COMPILER_NAME/common" \
    "$PLATFORM_COMPILER_NAME/serial" \
    "$PLATFORM_COMPILER_NAME/mpi-$PLATFORM_MPI_NAME"; do
    printf '\nChecking installed packages: %s\n' "$cse_environment"
    if ! spack -e "$CSE_BUILD_WORKSPACE/environments/$cse_environment" python -c 'exec("""
import os, sys
import spack.environment as ev
missing = [s for s in ev.active_environment().all_specs()
           if not s.external and (not s.installed or not os.path.isdir(str(s.prefix)))]
for spec in missing:
    print("MISSING", spec, spec.dag_hash())
if not missing:
    print("All non-external locked prefixes are installed.")
sys.exit(1 if missing else 0)
""")'; then
      printf 'Check failed for %s; inspect the error above before deciding on a rebuild.\n' "$cse_environment" >&2
      cse_missing_environments=$((cse_missing_environments + 1))
    fi
  done
  printf '\nEnvironments needing installation or inspection: %s\n' "$cse_missing_environments"
  test "$cse_missing_environments" -eq 0
)
```

This checks the retained locks. Step 5A checks whether those locks also
incorporate the earlier shared recipe changes; complete both checks.

A zero count means all non-external locked prefixes were found. External compiler/MPI paths and actual consumer behavior still need their recorded system checks. If a package is missing, resume only its named environment from its accepted lock, in a site-permitted build context.

## 4 Review Blueback's existing module changes

Blueback has local module changes. Treat the cse/ package prefix as pending until the effective configuration below confirms it. Both CCE and GCC need those names. Before adopting new module policy, compare it with the Blueback-local work and retain any accepted changes that are absent from source. Keep the native Cray MPI checks and any held MPI selector in place.

```bash
spack -e "$CSE_BUILD_WORKSPACE/environments/$SHARED_COMPILER_NAME/core" config get modules
spack -e "$CSE_BUILD_WORKSPACE/environments/$PLATFORM_COMPILER_NAME/core" config get modules
find "$CSE_MODULES_ROOT" -maxdepth 6 -type f -path '*/cse/*' -print
```

Keep the output with the update records. Review the [system notes](runbook-notes.md) for the package/runtime checks that apply here.

## 5 Update Miniforge in both Core environments

Use the existing [Miniforge overlay procedure](../../pilots/cse-pilot/templates/MINIFORGE-CERTIFICATE-UPDATE.md).
This branch includes the reviewed recipe for Miniforge 26.9.4-1 and the existing
root-update helper. Pulling Content makes those files available; it does not
replace the Miniforge already installed in the shared store.

In this prepared shell, select the shared Core environment and preview the
overlay once for the workspace:

```bash
export UPDATE_SCRIPTS="$CONTENT/pilots/cse-pilot/templates/scripts"
export MINIFORGE_SOURCE="$CONTENT/pilots/cse-pilot/templates/package-repos/spack_repo/cse_trials/packages/miniforge3"
export ENVIRONMENT="$SHARED_COMPILER_NAME/core"
export ENV_DIR="$CSE_BUILD_WORKSPACE/environments/$ENVIRONMENT"
spack -e "$ENV_DIR" find -c -d -L -N -v miniforge3
spack python "$UPDATE_SCRIPTS/workspace-overlay.py" apply \
  --workspace "$CSE_BUILD_WORKSPACE" --environment "$ENVIRONMENT" \
  --package miniforge3 --from "$MINIFORGE_SOURCE" --dry-run
```

Review the recipe diff and any existing local Miniforge changes. If the exact
overlay is already admitted, retain its existing record and continue with the
root checks. Otherwise apply that reviewed overlay, then preview both Core pins:

```bash
(
  set -e
  spack python "$UPDATE_SCRIPTS/workspace-overlay.py" apply \
    --workspace "$CSE_BUILD_WORKSPACE" --environment "$ENVIRONMENT" \
    --package miniforge3 --from "$MINIFORGE_SOURCE"
  spack -e "$ENV_DIR" location --package-dir miniforge3
  for core in "$SHARED_COMPILER_NAME/core" "$PLATFORM_COMPILER_NAME/core"; do
    spack python "$UPDATE_SCRIPTS/update-miniforge-roots.py" \
      --workspace "$CSE_BUILD_WORKSPACE" --environment "$core"
  done
)
```

The following block updates the Miniforge roots and solves the two Core
environments. Earlier shared overlays can require a broader pass in step 5A.
Review each graph comparison before proceeding to installation:

```bash
(
  set -e
  for core in "$SHARED_COMPILER_NAME/core" "$PLATFORM_COMPILER_NAME/core"; do
    spack python "$UPDATE_SCRIPTS/update-miniforge-roots.py" \
      --workspace "$CSE_BUILD_WORKSPACE" --environment "$core" --apply
    ./cse-build login concretize --environment "$core" --reconcretize
  done
)
```

Stage the newly locked installer through the existing source-fetch/transfer
procedure before an offline build. Fran uses its retained source-mirror
transfer route. In the permitted compute allocation, enter this same
workspace's prepared compute shell and resume these Core locks:

```bash
(
  set -e
  ./cse-build compute resume --environment "$SHARED_COMPILER_NAME/core"
  ./cse-build compute resume --environment "$PLATFORM_COMPILER_NAME/core"
)
```

The installer runs as part of Spack installation. Do not activate or run the
installed Miniforge, Conda, Mamba, pip or trial Python for this update. Complete
the [static installed-payload check](../../pilots/cse-pilot/templates/MINIFORGE-CERTIFICATE-UPDATE.md#5-inspect-build-records-and-retire-the-old-installation)
with the maintenance interpreter. Record the new hashes, package versions and
CA bundle checks before module/cache acceptance. Keep the old prefix until its
live workspace, module, view and workflow references have been checked.

## 5A Check earlier overlays across all environments

Earlier recipe corrections made during CCE work can also change GCC package
and dependent hashes. Include all four GCC environments in the review/build
pass, even if their earlier builds completed. Check all four CCE environments
as well. The reported CCE run rebuilt only Miniforge; confirm each remaining
graph rather than extending that observation to the whole workspace.

The Miniforge version edit above covers two Core manifests. It does not finish
the review of other overlays. In this prepared shell, report pending overlay
solves for all eight environments:

```bash
./cse-build login overlay status
./cse-build login overlay check --action concretize \
  --environment "$SHARED_COMPILER_NAME/core" \
  --environment "$SHARED_COMPILER_NAME/common" \
  --environment "$SHARED_COMPILER_NAME/serial" \
  --environment "$SHARED_COMPILER_NAME/mpi-$SHARED_MPI_NAME" \
  --environment "$PLATFORM_COMPILER_NAME/core" \
  --environment "$PLATFORM_COMPILER_NAME/common" \
  --environment "$PLATFORM_COMPILER_NAME/serial" \
  --environment "$PLATFORM_COMPILER_NAME/mpi-$PLATFORM_MPI_NAME"
```

Follow the [all-eight overlay review and selected rebuild procedure](../../pilots/cse-pilot/SYSTEM-READINESS.md#check-earlier-overlays-in-all-eight-environments).
Review earlier edits and retained graph comparisons, explicitly solve each
affected or uncertain environment, then resume its reviewed lock in an allowed
build context. Keep recent successful solves that already include the complete
overlay set. Matching installed hashes are reused; changed hashes build as
needed. Keep original locks, recovery records and installed prefixes.

Stage sources for every changed package, including additional transfers to
Fran. Before continuing, repeat the overlay check with `--action build`, repeat
step three's installed-prefix check, and run `./cse-build login verify`. Record
the new reviewed lock checksums. Every environment needs a recorded result;
modules and private-cache uploads wait for its recipe, graph and build checks.

## 6 Adopt and emit the module names

The launcher update does not change package-module policy. Follow [module policy review and adoption](../../pilots/cse-pilot/SYSTEM-READINESS.md#6-review-and-adopt-the-cse-module-names) to adopt the matching cse/ package names and provider loads. Review any existing local presentation changes first.

After that adoption and the installation checks pass, generate modules from the existing packages. These commands use the login context for module work. If the site requires an allocation for this work, enter it first and use compute in place of login.

```bash
(
  set -e
  ./cse-build login modules --surface shared
  ./cse-build login modules --surface platform
  ./cse-build login verify
  ./cse-build login publish-modules
)
```

This copies entrances only to the restricted module root recorded by the build values. It does not publish the software release to users. Keep held MPI selectors held. Run the [clean consumer module checks](../../pilots/cse-pilot/SYSTEM-READINESS.md#7-emit-modules-and-check-the-user-experience) before accepting the result.

## 7 Push accepted environments to the private cache

Use the [signed cache-upload steps](../../pilots/cse-pilot/SYSTEM-READINESS.md#8-push-only-accepted-environments-to-the-private-build-cache) only for environments that passed their package, flags, module and runtime checks. The consumer test command and signing identity must be the ones accepted for this system. A generic command cannot replace those checks.

Record passed, failed or held for each environment, with its logs and next command. Public publication, release selection and rollback are later steps.

## Download the SBOMs for one environment

Spack 1.2.2 writes an SPDX 2.3 JSON document after installing each non-external
package. The original file is `<package-prefix>/.spack/sbom/spdx-2.3.json`.
Each document describes that package and its dependency graph. A CSE
environment can have many roots, so collect its package documents together
when you need the whole environment. [Spack SBOM documentation](https://spack.readthedocs.io/en/v1.2.0/advanced_topics.html#software-bill-of-materials-sbom)

From a fresh Blueback login prompt in Bash, paste this whole block as one
command. Change `gcc/core` on the first line to the one environment you built.
The command restores your saved Blueback trial, fetches the exporter from the
readiness branch using the same HTTPS source as the CSE update, and runs it in
that trial's `cse-build login shell`. It fetches into your existing Stack Content
checkout and reads the exporter from the fetched commit. You can skip the
workspace update and build steps above.

```bash
bash -s -- gcc/core <<'BLUEBACK_SBOM'
  set -e
  set -o pipefail
  cse_update_git() {
    GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false \
      command git --no-pager -c credential.helper= -c credential.interactive=false "$@"
  }

  if [ -n "${SPACK_ENV:-}" ]; then
    printf 'Start from a fresh login shell with no active Spack environment.\n' >&2
    exit 1
  fi

  shopt -s nullglob
  cse_session_root="${WORK_ROOT:-$HOME/STACK_TESTING}/operator-sessions"
  cse_sessions=("$cse_session_root"/blueback/*/activate.sh)
  case ${#cse_sessions[@]} in
    0) read -r -p 'Full path to your existing activate.sh: ' cse_session </dev/tty ;;
    1) cse_session="${cse_sessions[0]}" ;;
    *)
      PS3='Select the Blueback trial to export: '
      select cse_session in "${cse_sessions[@]}"; do
        [ -n "$cse_session" ] && break
      done </dev/tty
      ;;
  esac
  test -r "$cse_session"
  source "$cse_session"
  test "$SYSTEM_NAME" = blueback || {
    printf 'Stopped: the selected session is not Blueback.\n' >&2
    exit 1
  }

  cse_sbom_ref=refs/remotes/origin/codex/cse-system-readiness
  cse_update_git -C "$CONTENT" fetch https://github.com/ray12514/stack-content.git \
    "refs/heads/codex/cse-system-readiness:$cse_sbom_ref"
  cse_sbom_helper_dir=$(mktemp -d "$WORKDIR/blueback-sbom-helper.XXXXXX")
  trap 'rm -f -- "$cse_sbom_helper_dir/export-sbom.sh"; rmdir -- "$cse_sbom_helper_dir"' EXIT
  export CSE_SBOM_HELPER="$cse_sbom_helper_dir/export-sbom.sh"
  export CSE_SBOM_ENVIRONMENT="$1" CSE_SBOM_HASH="${2:-}"
  cse_update_git -C "$CONTENT" show "$cse_sbom_ref:systems/blueback/export-sbom.sh" \
    > "$CSE_SBOM_HELPER"

  cd "$BUILD_WORKSPACE"
  ./cse-build login shell <<'CSE_EXPORT'
exec bash "$CSE_SBOM_HELPER" "$CSE_SBOM_ENVIRONMENT" "$CSE_SBOM_HASH"
CSE_EXPORT
BLUEBACK_SBOM
```

The command prints the archive path and its checksum. The archive contains the
available SPDX JSONs from the selected environment and a collection log listing
external or uninstalled specs and installed packages with missing SBOMs.
Build-only dependencies may be absent after a cache install. For an installed
package with a missing JSON, check the producer prefix and its Spack version.

For a single raw package JSON, add its full Spack hash after `gcc/core` on the
first line. The selected environment's collection log lists the hashes.

From your own machine, use the same account and login host you normally use for
Blueback. Substitute the full path printed by the command above. The file lives
on Blueback, so download it over the site's approved transfer route.

```bash
scp 'USER@BLUEBACK_LOGIN:/absolute/path/printed/above' .
```
