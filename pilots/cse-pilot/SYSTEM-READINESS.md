# Update CSE Systems Through Module and Build Cache Checks

Run this procedure on Blueback, Raider, Wheat and Fran. Use each system's
existing workspace and recorded inputs. The sequence is:

**Update `cse-build` → check the builds → finish only the affected work →
update Miniforge through its overlay → generate and review modules → push accepted binaries to the private build cache.**

The package-module naming policy is `cse/<package>/<version>`, including CSE-built
compiler and MPI provider modules. Compiler entrances remain `cse/init-GCC`,
`cse/init-CCE` or that system's recorded name. `Serial` and `MPI` remain the lane
selectors. Site-provided compiler/MPI module names stay as recorded by the site.

This pass ends at the private build cache. A separate publication workspace,
public release, release selection/rollback and ReFrame rollout follow later.
Changing compiler flags is a separate package-input change; first assess what
the existing locks and build logs contain.

For the copy-and-paste starting block, open the page for the current machine:

| System | Starting instructions |
|---|---|
| Blueback | [Update Blueback](../../systems/blueback/UPDATE.md) |
| Raider | [Update Raider](../../systems/raider/UPDATE.md) |
| Wheat | [Update Wheat](../../systems/wheat/UPDATE.md) |
| Fran | [Update Fran](../../systems/fran/UPDATE.md) |

Each page includes the Miniforge overlay update before module and cache
acceptance. Keep the current system's own catalog, values, locks and store.

## 1 Use the matching source branches

| Repository | Branch for this procedure | Use |
|---|---|---|
| Stack Content | `codex/cse-system-readiness` | Current launcher/recovery controls, `cse/` module policy and this procedure |
| Stack Planning | `codex/cse-system-readiness` | Manual workspace setup and the operating references |
| Stack Composer | `codex/recovery-hardening` | Workspace/control renderer used by the existing update procedure |
| Cluster Inspector | Keep the system's recorded executable | No probe or catalog regeneration is needed for this update |

Start in Bash at a fresh login prompt. Let builds and maintenance finish, and
exit old prepared build shells before refreshing their controls. Detaching
tmux leaves its shell running.

The first per-system block can start in any folder at a fresh Bash login.
It reads the saved session and enters its BUILD_WORKSPACE at the end. Later
blocks run in that prepared workspace shell. A missing workspace-manifest.yaml
stops the update; check the selected path and retained records instead of
reinitializing a built workspace. Missing optional retained values snapshots
already have the BUILD_VALUES fallback described below.

Source this system's existing session:

```bash
source "$HOME/STACK_TESTING/operator-sessions/<system>/<trial-release>/activate.sh"
cse_session_status
printf 'System: %s\nWorkspace: %s\n' "$SYSTEM_NAME" "$BUILD_WORKSPACE"
```

Use the saved absolute path if it differs from this example. Confirm that it
selects the intended system/release. Do not create a replacement session or
regenerate `BUILD_VALUES` for this maintenance pass.

Inspect local source changes before pulling:

```bash
git -C "$CONTENT" status --short --branch
git -C "$PLANNING" status --short --branch
git -C "$COMPOSER" status --short --branch
```

Keep local site inputs. Stop and retain/review any tracked edits or unpublished
source commits before changing branches; do not reset or stash them blindly.
Then update Content and Planning:

```bash
git -C "$CONTENT" fetch origin
git -C "$CONTENT" checkout --no-overwrite-ignore codex/cse-system-readiness
git -C "$CONTENT" pull --ff-only origin codex/cse-system-readiness

git -C "$PLANNING" fetch origin
git -C "$PLANNING" checkout --no-overwrite-ignore codex/cse-system-readiness
git -C "$PLANNING" pull --ff-only origin codex/cse-system-readiness
```

Git normally creates the local branch from the matching `origin` branch on the
first checkout. If several remotes make that ambiguous, explicitly create the
local tracking branch from `origin/codex/cse-system-readiness`. A checkout or
fast-forward failure stops this update; preserve the reported local changes.

The startup refresh can use the existing approved Composer artifact. If its
implementation must be updated, use the Composer branch above and
[the Composer update procedure](STACK-COMPOSER-UPDATE.md). Rebuild only the
changed preparation tool. No Inspector rebuild is required here.

Fran needs the same reviewed source/tools delivered through its existing
transfer path if direct Git access is unavailable. Retain the pinned Spack,
builtin recipes and source cache already delivered to Fran. A tool transfer
does not require repeating a completed package-source transfer.

## 2 Keep a record before changing workspace files

```bash
export CSE_ROLLOUT_RECORD="$BUILD_EVIDENCE/readiness-$(date -u +%Y%m%dT%H%M%SZ)"
install -d -m 2770 -g "$CSE_GROUP" "$CSE_ROLLOUT_RECORD"
git -C "$CONTENT" rev-parse HEAD > "$CSE_ROLLOUT_RECORD/content.commit"
git -C "$COMPOSER" rev-parse HEAD > "$CSE_ROLLOUT_RECORD/composer-source.commit"
sha256sum "$STACK_COMPOSER" "$BUILD_WORKSPACE/cse-build" \
  > "$CSE_ROLLOUT_RECORD/tools.before.sha256"
find "$BUILD_WORKSPACE/environments" -name spack.lock -type f -print0 \
  | sort -z | xargs -0 sha256sum > "$CSE_ROLLOUT_RECORD/locks.before.sha256"

export REFRESH_VALUES="$BUILD_WORKSPACE/inputs/cse-trials-build-values.yaml"
if [ ! -r "$REFRESH_VALUES" ]; then
  export REFRESH_VALUES="$BUILD_VALUES"
fi
test -r "$REFRESH_VALUES"
cp -p "$REFRESH_VALUES" "$CSE_ROLLOUT_RECORD/recorded-build-values.yaml"
export REFRESH_VALUES="$CSE_ROLLOUT_RECORD/recorded-build-values.yaml"
```

Record the workspace/catalog identities, current holds, active builders and last
build results alongside these files. The Composer source commit and executable
checksum are separate records: pulling source does not rebuild an executable.

## 3 Install the current launcher and recovery controls

Use `startup` to update the complete launcher runtime without replacing the
environment requests, locks, recipe edits, padding or installed packages:

```bash
"$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py" \
  --composer "$STACK_COMPOSER" --blueprint "$CONTENT/pilots/cse-pilot" \
  --values "$REFRESH_VALUES" --workspace "$BUILD_WORKSPACE" \
  --scope startup --dry-run
```

Review the selected files. After a successful preview, repeat without
`--dry-run`. Stop if the helper reports changed runtime identities or roots;
use the existing workspace's actual recorded inputs. Keep the printed refresh
record for recovery. See [startup maintenance](STARTUP-PERMISSIONS.md) for
setup errors and intentional-overlay registration.

With writers stopped, run the permission pass from each account that owns
shared output, then check the workspace:

```bash
cd "$BUILD_WORKSPACE"
./cse-build --help
./cse-build login permissions
./cse-build login status
./cse-build login verify
sha256sum --check "$CSE_ROLLOUT_RECORD/locks.before.sha256"
```

`status` shows installation state. `verify` checks inputs, scopes, locks and
shared access. A passing `verify` does not mean every package is installed.
Do not register unexplained recipe changes merely to clear a check.

## 4 Check installed packages and the existing flags

### Preparation Python and Spack Python

`CSE_PYTHON` is the saved preparation interpreter for Composer and maintenance
scripts. `spack python` uses `SPACK_PYTHON`. Spack's shell setup selects and
exports that interpreter; loading another Python module later does not
automatically change it. Check the actual selection inside the prepared shell:

```bash
printf 'CSE_PYTHON=%s\nSPACK_PYTHON=%s\n' "${CSE_PYTHON:-}" "${SPACK_PYTHON:-}"
spack python --path
spack python -V
```

A path containing Python 3.6 does not by itself explain the error
`multiple statements found while compiling a single statement`. Spack 1.2.2
compiles its `python -c` argument as one statement. The installation checks
below use one `exec(...)` statement around the script to meet that requirement.
Changing the interpreter alone does not fix an older copy of these commands.
See [Spack's command implementation](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/cmd/python.py).

If you intentionally want Spack to use the existing working preparation
interpreter, check it and select it explicitly in this shell:

```bash
test -x "$CSE_PYTHON"
"$CSE_PYTHON" -c 'import sys; print(sys.executable); print(sys.version)'
export SPACK_PYTHON="$CSE_PYTHON"
spack python --path
spack python -V
```

Stop if those checks fail. This selection does not replace `python3` elsewhere
in the launcher. Do not load or activate the installed trial Miniforge to run
these maintenance checks; use the existing preparation runtime. A syntax or
interpreter error means the installation check failed, not that a package needs
rebuilding.

### Check the retained installations

Enter the prepared shell, select one environment, and inspect its locked graph:

```bash
./cse-build login shell
export ENV_DIR="$CSE_BUILD_WORKSPACE/environments/<compiler>/<environment>"
spack -e "$ENV_DIR" find -c -d -l -v
spack -e "$ENV_DIR" config get packages
spack -e "$ENV_DIR" python -c 'exec("""
import os, sys
import spack.environment as ev
missing = [s for s in ev.active_environment().all_specs()
           if not s.external and (not s.installed or not os.path.isdir(str(s.prefix)))]
for spec in missing:
    print("MISSING", spec, spec.dag_hash())
sys.exit(1 if missing else 0)
""")'
```

Repeat for Core, Common, Serial and MPI on both compiler surfaces. Retain the
result for every environment. External packages also need their recorded paths,
modules and runtime checks. Resolve those against this system's catalog.

Record the target and compiler flags from the locks and the actual build
logs/environment files for representative packages. Compiler wrappers can add
flags that are not obvious in a root request. Decide whether the current build
is an acceptable baseline or needs a separate flags candidate. Do not add new
flags to existing accepted locks or label a control refresh as a package rebuild.
An unresolved package or flags decision stays held from cache admission.

To continue missing packages without changing an accepted lock, use an allowed
build context and select only that environment:

```bash
./cse-build compute resume --environment "<compiler>/<environment>"
```

Enter the compute allocation first. `compute` selects the recorded context; it
does not obtain a node. Use `login` only where the site permits compilation.

### Check earlier overlays in all eight environments

The operator reported shared recipe changes made during CCE builds on Blueback
and Fran after GCC had already built. Those corrections can also change GCC
package hashes and dependent hashes. A successful older build, or a passing
installation check against its older lock, does not complete this catch-up pass.
The two-Core Miniforge update is only one part of the work.

On Blueback and Fran, include **all four GCC environments** in the review and
build pass: Core, Common, Serial and MPI. Check all four CCE environments too.
The reported CCE run rebuilt only Miniforge; retain that observation and confirm
the remaining graphs. Raider and Wheat need the same all-eight review rather
than an assumption that only Core can be affected.

After reviewing/admitting the intended recipe changes and updating the
Miniforge roots, inspect the existing overlay records in the prepared shell:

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

This check reports pending solves without changing locks or installing packages.
An overlay's `--environment` selects the suggested next step; its recipe files
are shared across the workspace. The affected list can include both compiler
surfaces. If earlier edits were made outside the helper, inspect their actual
files and history through the [existing-correction procedure](templates/PACKAGE-OVERLAY-QUICKSTART.md#inspect-an-existing-correction-with-the-installed-tools).
An empty pending list is not proof that unrecorded historical edits were built.
Register only reviewed changes; reconciliation conservatively flags all locks
when the previous recipe bytes are unavailable.

Work through each affected environment, including one whose old packages are
all installed. If the earlier recipe/lock history is uncertain, explicitly
reconcretize that environment for comparison as well. For example, start with
GCC Common, then repeat with each remaining environment in the review:

```bash
export CSE_RECHECK_ENVIRONMENT="$SHARED_COMPILER_NAME/common"
./cse-build login concretize --environment "$CSE_RECHECK_ENVIRONMENT" --reconcretize
```

Open `record.json` in the printed `Recovery record` directory. Review
`graph_delta`: roots before/after, added and removed hashes, and retained hashes.
Explain changes to versions, variants, compilers, providers and dependencies
before installation. Keep a record for each of the eight environments. A
successful selected solve with the complete current overlay set can be reused
for this review; do not solve it again simply to repeat the Miniforge step.

Stage sources for every changed package through the system's existing route.
Fran may need additional sources beyond the Miniforge installer. In the allowed
compute allocation, resume each reviewed environment using its exact name:

```bash
export CSE_RECHECK_ENVIRONMENT="$SHARED_COMPILER_NAME/common"
./cse-build compute resume --environment "$CSE_RECHECK_ENVIRONMENT"
```

For Blueback and Fran this includes the complete four-environment GCC build
pass, plus affected CCE environments. Spack reuses installed matching hashes
and builds missing changed hashes and their affected dependents. A whole-surface
pass does not require deleting prefixes or forcing identical hashes to rebuild.
An unchanged graph can finish without new compilation.

After the pass, rerun the all-eight overlay check with `--action build` instead
of `--action concretize`, the installed-prefix check, and workspace verification.
The build check must pass with no pending overlay solves. Retain the new lock
checksums as the reviewed build baseline; expected graph changes must not be
treated as a failed controls-only checksum comparison. Complete this step
before module generation or private build-cache acceptance.

After the overlay and installation checks pass, verify and record that baseline:

```bash
(
  set -e
  ./cse-build login verify
  find "$CSE_BUILD_WORKSPACE/environments" -name spack.lock -type f \
    -exec sha256sum {} + > "$CSE_ROLLOUT_RECORD/locks.after-overlay-review.sha256"
)
```

## 5 Inspect Fran CCE Serial before deciding on a rebuild

The reported discrepancy is **`cce/serial` on Fran**. In Fran's prepared shell:

```bash
export FRAN_SERIAL="$CSE_BUILD_WORKSPACE/environments/cce/serial"
test -r "$FRAN_SERIAL/spack.lock"
spack -e "$FRAN_SERIAL" find -c -r -l -v hdf5
spack -e "$FRAN_SERIAL" find -c -d -l -v hdf5
spack -e "$FRAN_SERIAL" config blame packages
sed -n '1,260p' "$FRAN_SERIAL/spack.yaml"
./cse-build login overlay status
```

The trial intentionally requests **HDF5 1.10.6 and 2.1.0**, both without MPI in
Serial. Two versions alone are expected. Check for an additional concrete HDF5
build, inconsistent variants, or NetCDF dependencies that use a different hash
from their intended HDF5 root. Compare the teammate's actual recipe/manifest
changes with the retained inputs before choosing a correction.

If the lock is correct and packages are missing, resume `cce/serial` from that
lock. If inputs or recipes must change, follow the
[selected-environment correction procedure](OVERLAY-RECOVERY.md). After the
reviewed correction, explicitly reconcretize only `cce/serial` and resume it:

```bash
./cse-build login concretize --environment cce/serial --reconcretize
./cse-build compute resume --environment cce/serial
```

These two commands address the demonstrated Serial correction. Retain the
before/after records and rerun whole-workspace verification. The HDF5 inspection
does not replace the [all-eight overlay review](#check-earlier-overlays-in-all-eight-environments),
including Fran's earlier GCC builds. Use each affected environment's own solve
and build record. Add newly required sources through Fran's existing
connected-system transfer procedure.

## 6 Review and adopt the cse module names

Exit prepared build shells and return to the operator shell. Keep the existing
package inputs. Render a new comparison workspace using a reviewed render-only
values copy and the existing catalog snapshot:

```bash
export MODULE_REVIEW="$CSE_ROLLOUT_RECORD/module-review"
mkdir -p "$MODULE_REVIEW"
export MODULE_POLICY_CANDIDATE="$MODULE_REVIEW/candidate"
"$CSE_PYTHON" "$STACK_COMPOSER" init-workspace \
  --blueprint "$CONTENT/pilots/cse-pilot" \
  --catalog "$BUILD_WORKSPACE/catalog" --values "$REFRESH_VALUES" \
  --output "$MODULE_POLICY_CANDIDATE"
```

If the recorded values lack fields required for a full comparison render,
prepare a separate values copy with
[the existing values procedure](CONTROL-REFRESH.md#prepare-a-separate-values-copy).
Keep the active values file and pins unchanged. The comparison workspace uses
the active destinations in its values: **do not run its launcher**.

Review the proposed `modules.yaml` files and compiler/lane modulefiles. Keep any
accepted Blueback-local presentation changes that are absent from source;
compare and bring them into authored policy rather than overwriting them.

Use [private module previews](MODULE-PRESENTATION.md) with the candidate's
`configs/environments` as `--policy-tree` and its `modulefiles` as
`--presentation-tree`. This tests the proposed names using existing hashes.
Select only completed environments for a partial review and record that scope.

```bash
export MODULE_PREVIEW_HELPER="$CONTENT/pilots/cse-pilot/scripts/module-preview.py"
cd "$BUILD_WORKSPACE"
./cse-build compute shell
# In the prepared shell:
python3 "$MODULE_PREVIEW_HELPER" \
  --policy-tree "$MODULE_POLICY_CANDIDATE/configs/environments" \
  --presentation-tree "$MODULE_POLICY_CANDIDATE/modulefiles" \
  --output "$MODULE_REVIEW/preview-01"
```

If a required named view is missing, adopt the reviewed module policy and run
the selected `modules` action below to create it, then repeat the private
preview. Missing views do not require rebuilding packages. Exit the prepared
shell before applying the operator-side refresh below.

After review, preview module-policy adoption for each completed environment:

```bash
"$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py" \
  --workspace "$BUILD_WORKSPACE" --candidate "$MODULE_POLICY_CANDIDATE" \
  --scope module-policy --environment "<compiler>/<environment>" --dry-run
```

Repeat `--environment` to select several. When ready, stop selected writers and
repeat without `--dry-run`. This adopts module policy and named views while
preserving specs, includes, provider choices and locks. Adopt the matching
compiler/lane references from the same candidate:

```bash
"$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/refresh-workspace-controls.py" \
  --composer "$STACK_COMPOSER" --blueprint "$CONTENT/pilots/cse-pilot" \
  --values "$REFRESH_VALUES" --workspace "$BUILD_WORKSPACE" \
  --scope presentation --dry-run
```

Review and repeat without `--dry-run`. Old unprefixed provider filenames are no
longer the target policy; regenerate package modules before copying entrances.

## 7 Emit modules and check the user experience

From the actual permitted build context, regenerate one completed environment:

```bash
cd "$BUILD_WORKSPACE"
./cse-build compute modules --environment "<compiler>/<environment>"
```

Repeat for all eight environments that will be included. The action checks that
the selected locked packages are installed, then rebuilds their views and module
sets. It does not fetch, solve or compile packages. It updates the selected
environment's configured module trees, so stop their readers/writers first.

When the required presentation prerequisites are complete, copy the entrances
and ready lane selectors to the **restricted** module root:

```bash
./cse-build login verify
./cse-build login publish-modules
```

Despite its name, `publish-modules` here is a team-review copy using restricted
build values. It does not publish the software release to site users. It also
keeps unresolved GCC/external-Cray-MPI selectors held until their native
multi-node checks pass.

In a clean consumer shell, use the recorded restricted entrance root:

```bash
module use "<restricted-module-root>/entrances"
module avail
module show cse/init-GCC
module load cse/init-GCC
module avail
module load Serial
module show cse/hdf5/2.1.0
module load cse/hdf5/2.1.0
module list
```

Use the system's actual compiler entrance. Repeat for each surface and supported
lane, using separate clean shells. Check `module show` paths, dependency loads,
commands, includes/libraries, unload/swap behavior and version/lane conflicts.
Run a representative consumer build/run. MPI needs its native launcher and
multi-node acceptance; module availability alone does not pass it. Refine names
and help text through another private preview, then repeat the selected checks.

Verify retained lock checksums after module-only changes. A deliberate Fran or Miniforge
graph correction gets its own before/after record and a new accepted checksum
record; do not compare it to the old record and call the expected difference
a module defect.

## 8 Push only accepted environments to the private build cache

Carry all existing holds forward, including unresolved package corrections,
flags decisions and runtime checks. Complete the [Miniforge overlay update](templates/MINIFORGE-CERTIFICATE-UPDATE.md)
and installed-payload checks before the affected Core build is accepted.
Complete the [all-eight overlay review](#check-earlier-overlays-in-all-eight-environments)
as well; older GCC build completion does not clear shared recipe changes.
An environment can pass while another remains held.

Use the system's configured cache endpoint and authorized signing key. From a
prepared shell with no builds or input edits running, select one accepted
environment and a new evidence path:

```bash
python3 "$CONTENT/pilots/cse-pilot/scripts/accept-and-push-buildcache.py" \
  --spack "$SPACK_ROOT/bin/spack" \
  --environment "$CSE_BUILD_WORKSPACE/environments/<compiler>/<environment>" \
  --destination "$CSE_BUILDCACHE_URL" \
  --evidence "$CSE_ROLLOUT_RECORD/cache-<compiler>-<environment>-01" \
  --timeout 3600 \
  -- "<absolute-consumer-acceptance-program>" "<its-argument>"
```

Use the real tested acceptance command; `true`, `echo` or a status listing is
not a consumer test. The helper runs acceptance first, checks unchanged
manifest/lock bytes, then signs and pushes the exact roots and their required
non-external dependencies, including build dependencies. A failure can leave a
partial cache; retain its report and finish the missing exact hashes before
marking that environment complete. See
[build-cache acceptance](BUILDCACHE-ACCEPTANCE.md) for signing and timeout details.

After the selected pushes, verify the configured index:

```bash
spack buildcache update-index --keys "$CSE_BUILDCACHE_URL"
spack buildcache check-index --verify all "$CSE_BUILDCACHE_URL"
```

Retain successful push reports and index output. The later cache-only
publication installation is the end-to-end check that the accepted destination
can be reconstructed. Do not start public publication as part of this pass.

## 9 Record the result on each system

Use one row per environment, with evidence paths and the next command. Valid
states are `pending`, `passed`, `failed` and `held`.

| System | Focus before cache admission | Starting state |
|---|---|---|
| Blueback | Capture existing local module changes; check both compiler surfaces and native Cray MPI | Pending live checks |
| Raider | Preserve AOCC/GCC package corrections; check both surfaces and the built MPI provider | Pending live checks |
| Wheat | Check Intel/GCC identities, recorded module chains and the built MPI provider | Pending live checks |
| Fran | Inspect `cce/serial` HDF5 identities first; retain disconnected source preparation | Pending live checks |

For each environment record the Content/Composer and launcher identities, lock
digest, installed-prefix result, flags decision, module/consumer result, cache
destination, push report, holds and next action. A successful pull or control
refresh alone does not establish any machine's build or module readiness.
