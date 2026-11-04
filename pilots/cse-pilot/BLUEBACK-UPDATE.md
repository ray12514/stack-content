# Update Blueback and continue the CCE build on the login node

For the current four-system module/cache pass, use
[SYSTEM-READINESS.md](SYSTEM-READINESS.md). It selects the current Content branch
and adds the module namespace and cache-admission checks. The procedure below
records the earlier CCE recovery update.

Use the existing unfinished trial. This procedure updates the four source
checkouts, rebuilds the preparation tools, and installs the current CSE launcher
and recovery helpers into that workspace. It preserves its recorded Spack and
builtin recipe pins, catalog, environment inputs, locks, installed packages,
install-tree padding, views and modules. Intentional live overlays are retained.

## Branches to use together

| Repository | Branch for this update | Included work |
| --- | --- | --- |
| Stack Content | `codex/cse-fast-login` | Earlier rendering work, recovery/hardening, fast startup, live-overlay reconciliation, login-node resume, grouped-lockfile repair, generated agent handoff and recipe preparation |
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

Section 1 delivers the agent handoff and entry command. Repeat that update
if it predates these files; the shorter
[controls-only update](STARTUP-PERMISSIONS.md#copy-and-paste-on-each-system)
also delivers them and the new `overlay prepare` command.

| File in the build workspace | Purpose |
| --- | --- |
| `cse-agent-workspace` | Native container entry with the recorded CSE group and retained module functions/environment |
| `BUILD-AGENT.md` | Start here: diagnose, prepare complete overlay, apply, selected solve, review, resume, repeat |
| `BUILD-CONTEXT.yaml` | Actual system, ordered environments, roots, retained inputs, recipe paths and recovery/snapshot paths |
| `BUILD-PROGRESS.md` | Agent-maintained checkpoint with failures, corrections, checksums and evidence |

The entry command and navigation use the retained workspace values. The YAML is a
path index, not a new configuration input. Old workspaces may lack the optional
`inputs/cse-trials-build-values.yaml` snapshot; the index explains the fallback.
The agent reads the local entry point instead of needing every source repo in
its context. [Overlay recovery](OVERLAY-RECOVERY.md) remains the detailed source
reference for builders.

For Codex in `hpc-workspace`, use the native prepared CSE shell that section 1
opens, or a fresh native login at the same workspace directory with the site's
`WORKDIR` and `ws` available. Run:

```bash
./cse-agent-workspace
```

The command starts `ws session` with the recorded CSE group as the primary group
and preserves the host's exported module functions and environment. It does
not change memberships or ACLs. The managed container survives detach.

If already inside `ws enter` or `ws session` and CSE's group check passes, use
that workspace. If it fails, exit to the native shell and use the entry command
above. Do not nest `ws session` inside `ws enter`. An existing managed session
retains its original group context: if it was started with the wrong group,
finish/exit its old panes before creating a fresh session with this command.

For the site-provided Codex gateway configuration, the launch below uses
`--native`: the packaged Codex reads ordinary settings, including
`${CODEX_HOME:-$HOME/.codex}/config.toml`, instead of selecting an HPC workspace
managed gateway profile. Keep the working provider and authentication settings
there. The current managed gateway form cannot represent a custom authentication
header. See the [HPC workspace restricted Codex guide](https://github.com/ray12514/hpc-workspace/blob/main/docs/restricted-codex.md)
for the configuration mapping and persistent shell setup. If you intentionally
use a supported managed gateway, replace `--native` with its explicit profile
name instead.

When the gateway needs a private CA, export `CODEX_CA_CERTIFICATE` with the
existing approved PEM bundle path **in this workspace shell before launching
Codex**. Codex falls back to `SSL_CERT_FILE` when that variable is unset.
Setting the CA only in TOML's `[shell_environment_policy.set]` affects commands
Codex launches, not its own initial HTTPS connection. The path must be readable
inside the container. Keep the export in `~/.config/hpc-workspace/bashrc` for
new workspace shells, or export it directly in the current pane. An existing
pane or running client does not acquire later exports from a different shell;
exit the failed Codex client normally and relaunch it from the updated pane.
See [OpenAI custom CA bundles](https://learn.chatgpt.com/docs/auth#custom-ca-bundles)
and [shell environment policy](https://learn.chatgpt.com/docs/config-file/config-advanced#shell-environment-policy).

After supplying the site's existing credential and CA environment, paste inside
the workspace:

```bash
(
  set -e
  test -x ./cse-build
  test -r BUILD-AGENT.md
  test -r BUILD-CONTEXT.yaml
  : "${WORKDIR:?The site WORKDIR must be available inside hpc-workspace}"
  test -z "${SPACK_ENV:-}" || {
    printf 'Deactivate the selected Spack environment before starting the agent.\n' >&2
    exit 1
  }
  printf 'Codex user configuration: %s\n' "${CODEX_HOME:-$HOME/.codex}/config.toml"
  cse_codex_ca="${CODEX_CA_CERTIFICATE:-${SSL_CERT_FILE:-}}"
  if test -n "$cse_codex_ca"; then
    test -f "$cse_codex_ca" && test -r "$cse_codex_ca" || {
      printf 'CA bundle is not readable inside this workspace: %s\n' "$cse_codex_ca" >&2
      exit 1
    }
  fi
  ws agent codex --native -- 'Read ./BUILD-AGENT.md and ./BUILD-CONTEXT.yaml. Continue the existing Blueback CCE/platform build on the login node. You are authorized to diagnose failures, prepare and edit complete package overlays, review and apply them, reconcretize affected platform environments with cse-build, inspect the graph changes, and resume until the platform build completes. Fix the responsible package, justify version/compiler scope, account for affected dependents across all environments, and retain evidence for upstream reuse. Follow the guide without asking for confirmation for each routine package correction. Preserve completed GCC locks, installed prefixes, pins, target, install-tree paths and padding. Keep BUILD-PROGRESS.md current, retain the evidence, and report external blockers. Leave module presentation for the next phase. Do not commit or push from Blueback.'
)
```

These checks establish local file access, not certificate validity or gateway
connectivity. `stream disconnected before completion` alone does not identify
TLS, authentication, or transport as the cause; retain its accompanying error
detail if the corrected launch still fails. Never disable TLS verification to
work around it. If Codex is already connected in the correct workspace, paste
just the quoted instruction into its chat.
Each `cse-build login` operation prepares its own environment; the agent
does not need to drive an interactive shell first. For a human shell check,
`./cse-build login shell` is still supported inside `hpc-workspace`; exit it to
return to the agent workspace.

To check container entry and the CSE shell together directly from the native
host, without starting a managed session:

```bash
./cse-agent-workspace -- ./cse-build login shell
```

The container needs the same host paths, group membership, host Python,
compiler/module setup and `WORKDIR` that a native build uses. It supplies agent
tools while the CSE launcher selects the recorded native Spack/compiler setup.
Non-setuid Apptainer can display supplementary groups as `nogroup` and cannot
change the default group inside the container. `cse-agent-workspace` uses `sg`
when needed and restores the native environment before starting `ws`, so an
intermediate shell cannot drop the module function. It keeps the temporary
environment snapshot private and removes it before `ws` starts. See
[Apptainer's permission model](https://apptainer.org/docs/user/latest/security.html).
Local validation used the real `hpc-workspace` 0.7.2-preview1 image and Apptainer
1.5.3, with synthetic Spack/package operations. It passed CSE shell entry,
module/environment preservation, failure → overlay preparation/application →
selected reconcretization → resume, Codex CLI launch and native/container lock
exclusion. GCC locks, an existing-prefix fixture, install configuration and the
pinned tool checkout remained unchanged. This does not prove Blueback's actual
CCE modules, licenses, Lustre locking or package compilation; the first on-site
status and selected resume exercise those site conditions.

If the workspace reports another finite operation is active, the direct check
from its root is:

```bash
flock -n --verbose .cse-maintenance.lock true
```

Successful acquisition means the lock was free at that instant; the test then
releases it. A lock file may remain empty and present normally. If busy, let the
owning command finish or have its operator cancel it and wait for cleanup.
Run one guarded workspace operation at a time, including between agents/builders.
