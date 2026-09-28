# Update Blueback and continue the CCE build on the login node

Use the existing unfinished trial. This procedure updates the four source
checkouts, rebuilds the preparation tools, and installs the current CSE launcher
and recovery helpers into that workspace. It preserves its recorded Spack and
builtin recipe pins, catalog, environment inputs, locks, installed packages,
install-tree padding, views and modules. Intentional live overlays are retained.

## Branches to use together

| Repository | Branch for this update | Included work |
| --- | --- | --- |
| Stack Content | `codex/cse-fast-login` | Earlier rendering work, recovery/hardening, fast startup, live-overlay reconciliation, login-node resume, Spack 1.2.2 grouped-lockfile repair |
| Stack Planning | `codex/cse-fast-login` | Recovery/hardening, current build and grouped-lockfile contracts, and the later leadership documentation |
| Stack Composer | `codex/recovery-hardening` | Earlier rendering branch plus the recovery and verified-delivery changes |
| Cluster Inspector | `codex/simplified-render-plan` | Current committed profile/probe implementation |

No merge on Blueback is needed: these branches contain the committed work
needed for this procedure. Repository consolidation into `main` is separate
from updating a generated workspace. A branch merge does not include unfinished,
uncommitted edits in a developer's checkout. Do not use the saved session's
single `STACK_BRANCH` value to switch every repository to the same branch;
the table above is the matching set.

Updating only the launcher/recovery controls does not require rebuilding
Composer or Inspector. The complete block below includes both rebuilds because
this is a full source/tool update. The shorter controls-only procedure is in
[Startup permissions](STARTUP-PERMISSIONS.md#copy-and-paste-on-each-system).

## 1. Update sources, rebuild tools, and refresh the existing controls

Let active workspace operations finish and exit old prepared CSE shells before
refreshing. Work from a fresh Blueback login prompt with the site's `WORKDIR`
available. This is the connected checkout procedure: Git and the tool builds
need their usual network/dependency access. For an air-gapped system, use the
verified delivery procedure in [Control refresh](CONTROL-REFRESH.md#2-select-the-maintenance-tools-and-values).

First enter Bash, even if the site's login shell is tcsh:

```bash
bash
```

Then paste the whole block. It locates the saved Blueback session, asks you to
select one if there are several, and asks for its existing path if stored
elsewhere. It checks all four checkouts for tracked local edits and both tool
checkouts for untracked source files. Local untracked site inputs in Content and
Planning are retained; Git stops if switching branches would overwrite them,
including ignored files. It updates each branch with fast-forward-only merging
and never resets or stashes your work. If a later checkout or tool rebuild fails,
earlier source checkouts may already be updated, but the workspace refresh has
not run. Fix the
reported issue and rerun the block. A failure stops the subshell without closing
your login shell.

These commands fetch the public repositories over HTTPS without a GitHub login,
leave configured remote URLs unchanged, and never commit or push. Git's pager
is disabled. The final command opens a fresh prepared shell in this workspace;
it does not reattach an older tmux pane that might still contain an editor.

```bash
(
  set -e
  set -o pipefail
  cse_update_git() {
    GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false GIT_EDITOR=false GIT_MERGE_AUTOEDIT=no \
      command git --no-pager "$@"
  }
  test -z "${SPACK_ENV:-}" || {
    printf 'Start from a fresh login shell with no active Spack environment.\n' >&2
    exit 1
  }
  shopt -s nullglob
  cse_session_root="${WORK_ROOT:-$HOME/STACK_TESTING}/operator-sessions"
  cse_sessions=("$cse_session_root"/blueback/*/activate.sh)
  case ${#cse_sessions[@]} in
    0) read -r -p 'Full path to the existing Blueback activate.sh: ' cse_session ;;
    1) cse_session="${cse_sessions[0]}" ;;
    *)
      PS3='Select the existing Blueback trial: '
      select cse_session in "${cse_sessions[@]}"; do
        [ -n "$cse_session" ] && break
      done
      ;;
  esac
  test -r "$cse_session"
  source "$cse_session"
  test "$SYSTEM_NAME" = blueback || {
    printf 'Selected session is not Blueback; no source update was applied.\n' >&2
    exit 1
  }
  test -r "$BUILD_WORKSPACE/workspace-manifest.yaml"
  cse_recorded_values="$BUILD_WORKSPACE/inputs/cse-trials-build-values.yaml"
  if [ ! -r "$cse_recorded_values" ]; then
    cse_recorded_values="$BUILD_VALUES"
  fi
  test -r "$cse_recorded_values"
  printf 'Existing workspace: %s\nRecorded values: %s\n' "$BUILD_WORKSPACE" "$cse_recorded_values"
  command -v go >/dev/null || {
    printf 'Load your site Go 1.22+ toolchain and rerun; no source update was applied.\n' >&2
    exit 1
  }
  cse_go_version="$(go env GOVERSION)"
  if [[ "$cse_go_version" =~ ^go([0-9]+)\.([0-9]+) ]] &&
     (( BASH_REMATCH[1] > 1 || (BASH_REMATCH[1] == 1 && BASH_REMATCH[2] >= 22) )); then
    printf 'Using Go: %s\n' "$cse_go_version"
  else
    printf 'Go 1.22+ is required; found %s. Load the site toolchain and rerun.\n' "$cse_go_version" >&2
    exit 1
  fi
  "$CSE_BOOTSTRAP_PYTHON" -c 'import sys; assert sys.version_info >= (3, 9), sys.version'

  for cse_repo in "$CONTENT" "$PLANNING" "$COMPOSER" "$INSPECTOR"; do
    cse_untracked=no
    case "$cse_repo" in
      "$COMPOSER"|"$INSPECTOR") cse_untracked=normal ;;
    esac
    cse_dirty=$(cse_update_git -C "$cse_repo" status --porcelain --untracked-files="$cse_untracked")
    if [ -n "$cse_dirty" ]; then
      printf 'Local edits in %s:\n%s\nStop and retain/review these edits before updating.\n' \
        "$cse_repo" "$cse_dirty" >&2
      exit 1
    fi
  done
  cse_update_record=$(mktemp -d "$CSE_OPERATOR_SESSION_ROOT/blueback-update.XXXXXX")
  cp -p "$cse_recorded_values" "$cse_update_record/recorded-build-values.yaml"
  printf 'Retained update inputs: %s\n' "$cse_update_record"

  cse_update_repo() {
    local cse_repo="$1" cse_branch="$2" cse_url="$3"
    cse_update_git -C "$cse_repo" -c credential.helper= -c credential.interactive=false fetch "$cse_url" \
      "refs/heads/$cse_branch:refs/remotes/origin/$cse_branch"
    if cse_update_git -C "$cse_repo" show-ref --verify --quiet "refs/heads/$cse_branch"; then
      if ! cse_update_git -C "$cse_repo" merge-base --is-ancestor \
        "refs/heads/$cse_branch" "refs/remotes/origin/$cse_branch"; then
        printf 'Local commits on %s in %s are not on the published branch; preserve/review them before updating.\n' \
          "$cse_branch" "$cse_repo" >&2
        return 1
      fi
      cse_update_git -C "$cse_repo" checkout --no-overwrite-ignore "$cse_branch"
    else
      cse_update_git -C "$cse_repo" checkout --no-overwrite-ignore -b "$cse_branch" --track "origin/$cse_branch"
    fi
    cse_update_git -C "$cse_repo" merge --ff-only --no-edit --no-overwrite-ignore "origin/$cse_branch"
    cse_update_git -C "$cse_repo" log -1 --format='%h %s'
  }
  cse_update_repo "$CONTENT" codex/cse-fast-login https://github.com/ray12514/stack-content.git
  cse_update_repo "$PLANNING" codex/cse-fast-login https://github.com/ray12514/stack-planning.git
  cse_update_repo "$COMPOSER" codex/recovery-hardening https://github.com/ray12514/stack-composer.git
  cse_update_repo "$INSPECTOR" codex/simplified-render-plan https://github.com/ray12514/cluster-inspector.git

  source "$cse_session"
  unset CSE_STACK_COMPOSER_NATIVE
  cse_rebuild_tools all
  "$CSE_PYTHON" -c 'import yaml'
  cse_refresh=(
    "$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py"
    --composer "$STACK_COMPOSER"
    --blueprint "$CONTENT/pilots/cse-pilot"
    --values "$cse_update_record/recorded-build-values.yaml"
    --workspace "$BUILD_WORKSPACE"
    --scope startup
  )
  "${cse_refresh[@]}" --dry-run
  "${cse_refresh[@]}"
  cd "$BUILD_WORKSPACE"
  ./cse-build --help
  printf '\nUpdate complete. Entering the existing Blueback login build session.\n'
  exec ./cse-build login shell
)
```

The rebuild helper uses the saved bootstrap Python (3.9 or newer); Inspector
requires Go 1.22 or newer. A tool-build failure leaves the workspace controls
unchanged and must be fixed before continuing. Do not reprobe Blueback,
regenerate the catalog or values, or reinitialize the workspace for this update.
The update prefers `inputs/cse-trials-build-values.yaml` inside the existing
workspace, falling back to the saved session's `BUILD_VALUES` path for a workspace
without that snapshot. It retains a copy before switching branches and renders
against that copy; the printed update-record directory keeps it.
The `startup` scope delivers the complete current launcher/recovery runtime and
`BUILDER-HANDOFF.md`. This includes the Spack 1.2.2 version-7 grouped-lockfile
repair in both the recovery reader and the retained full verifier. The verifier's
package policy stays intact. Module-policy and presentation adoption have their
own scopes and are not prerequisites for correcting a package build.

## 2. Continue the CCE build

Inside the prepared session, first inspect the selected surface and overlay
journal:

```bash
./cse-build login status --surface platform
./cse-build login overlay status
```

If Netlib-LAPACK and GSL were intentionally edited or added directly in the live
overlay, register them together. Include any other intentionally changed package
with another `--package NAME`; the command rejects unselected changes. Skip this
block if the current inventory already matches and no registration is needed.

```bash
(
  set -e
  ./cse-build login overlay reconcile --package netlib-lapack --package gsl --dry-run
  ./cse-build login overlay reconcile --package netlib-lapack --package gsl
)
```

For GSL in CCE Core, explicitly solve that environment after a recipe/input
change, inspect the reported graph change, then resume it:

```bash
./cse-build login concretize --environment cce/core --reconcretize
```

```bash
./cse-build login resume --environment cce/core
```

For Netlib-LAPACK in CCE Common, use `cce/common` instead. Select the environment
from the actual failed build; a package can occur in more than one environment.
An unchanged interrupted build can use `resume` without a new solve when its
input/journal checks pass. Successful matching installed hashes are reused;
resume builds only missing hashes in that selected lock and keeps view/module
refresh separate. A recipe correction can change dependency hashes, so review
the solve result before resuming.

Once all pending platform environments have been explicitly solved, the normal
whole-CCE command remains:

```bash
./cse-build login install --surface platform
```

It visits platform Core, Common, Serial and MPI in order, reuses completed
matching installations, installs missing hashes and refreshes their views/modules.
If all four need a managed solve after live-overlay registration, use the complete
[platform solve-and-install block](STARTUP-PERMISSIONS.md#direct-spack-solves-and-pending-cse-records).
`concretize --surface platform --reconcretize` is not a supported command;
forced solves select one environment at a time. Completed GCC locks are retained.

## 3. Give the build agent this handoff

Point it at this guide, [Overlay recovery](OVERLAY-RECOVERY.md), and the refreshed
`BUILDER-HANDOFF.md` in the actual workspace. This prompt states the scope:

> Continue the existing unfinished Blueback CCE trial on the login node. Read
> BLUEBACK-UPDATE.md and OVERLAY-RECOVERY.md from the current Stack Content
> checkout, then the actual workspace's BUILDER-HANDOFF.md. Confirm the saved
> workspace, recorded inputs and active overlay recipe before changing files.
> Preserve install-tree padding, installed prefixes, completed GCC locks and
> pinned Spack/builtin repositories. Diagnose the actual failing package. Use
> cse-build login overlay edit/apply for a new complete correction, or reconcile
> explicitly named intentional changes already in the live tree. Reconcretize
> the selected affected environment with cse-build, inspect the graph change,
> then use cse-build login resume for that environment. Repeat for the next
> failure. Retain logs and recovery records. Do not reinitialize the workspace,
> reconcretize every environment by default, remove the maintenance lock, or
> mark overlay records resolved by hand. Return the tested complete recipe and
> patch files to authored Stack Content after the correction succeeds.

If the workspace reports another finite operation is active, the direct check
from its root is:

```bash
flock -n --verbose .cse-maintenance.lock true
```

Successful acquisition means the lock was free at that instant; the test then
releases it. A lock file may remain empty and present normally. If busy, let the
owning command finish or have its operator cancel it and wait for cleanup.
Run one guarded workspace operation at a time, including between agents/builders.
