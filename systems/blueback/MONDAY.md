# Blueback | Monday, December 14, 2026

**Finish with a new restricted workspace and eight verified locks.** Retain the existing release, installed prefixes, catalog, package corrections and local module work. This is a CPU trial. Do not refresh old controls, install packages or publish modules during this procedure.

| Surface | Core | Common | Serial | MPI |
|---|---|---|---|---|
| Built GCC | `gcc/core` | `gcc/common` | `gcc/serial` | `gcc/mpi-cray-mpich` |
| External CCE | `cce/core` | `cce/common` | `cce/serial` | `cce/mpi-cray-mpich` |

Use a fresh **Bash** login on Blueback with site `WORKDIR`, Git, Lmod and no activated Spack environment. Run each block separately in order. Stop at the first failure. [Recovery](#recovery) covers retry paths. Keep all site data and logs on the restricted system. Use only approved intake access for Git and any tool rebuild. The repository owner must complete the public source review and visibility change before anonymous downloads.

## 1. Get clean, separate source checkouts

Paste the full reviewed Stack Content commit ID from GitHub when prompted. The Composer and Inspector pins were checked on December 14. A moved branch requires review. This leaves the existing checkouts, Python environment and tools in place. Use one fresh source directory for this pass.

Only `stack-content`, `stack-composer` and `cluster-inspector` are needed on Blueback for this restart. Keep `stack-planning` private. Open the [pinned planning runbook](https://github.com/ray12514/stack-planning/blob/ccfa3ab4934ae0a1ab259036683f31ff31aa271b/docs/runbook.md) in a signed-in browser for recovery guidance. Skip its four-repository checkout instructions. Do not enter GitHub credentials on Blueback.

```bash
export BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
export BB_NEW=blueback-closure-20261214
(
  set -eo pipefail
  umask 077
  export PYTHONDONTWRITEBYTECODE=1
  test -n "$WORKDIR" && test -z "${SPACK_ENV:-}" || exit 1
  read -r -p 'Reviewed stack-content commit (40 hex characters): ' candidate
  [[ $candidate =~ ^[0-9a-f]{40}$ ]] || exit 1
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false
  names=(stack-content stack-composer cluster-inspector)
  branches=(codex/cse-trial-closure-restart codex/recovery-hardening codex/simplified-render-plan)
  pins=("$candidate" aa8e4ee20ed23f8dcc0a0bd62734c39d15e6c195 244810616d3725321a672bd0376422b54d8c4242)
  for i in "${!names[@]}"; do
    url="https://github.com/ray12514/${names[i]}.git"
    ref="refs/heads/${branches[i]}"
    head=$(git -c credential.helper= ls-remote --exit-code "$url" "$ref")
    printf '%s %s\n' "${names[i]}" "$head"
    test "${head%%[[:space:]]*}" = "${pins[i]}" || exit 1
  done
  mkdir -p "$(dirname "$BB_RUN")"
  mkdir "$BB_RUN"
  for i in "${!names[@]}"; do
    dir="$BB_RUN/${names[i]}"
    git -c credential.helper= clone --single-branch --branch "${branches[i]}" \
      "https://github.com/ray12514/${names[i]}.git" "$dir"
    test "$(git -C "$dir" rev-parse HEAD)" = "${pins[i]}"
    git -C "$dir" status --short --branch
    printf '%s %s\n' "${names[i]}" "${pins[i]}" >> "$BB_RUN/sources.txt"
  done
  test -f "$BB_RUN/stack-content/systems/blueback/check-restart.py"
  echo 'All three source checkouts verified'
)
```

## 2. Find the last working session and verify the baseline

Choose the Blueback release used for the last module pass. A previous installation need not be complete, but all eight previous locks are needed to derive closure hardening. The session helper may ensure private tool-state directories exist. It does not change old locks or installations.

```bash
(
  set -eo pipefail
  umask 077
  shopt -s nullglob
  sessions=("${WORK_ROOT:-$HOME/STACK_TESTING}"/operator-sessions/blueback/*/activate.sh)
  if (( ${#sessions[@]} )); then
    PS3='Choose the old Blueback release: '
    select old in "${sessions[@]}"; do
      if [[ -n $old ]]; then break; fi
    done
  else
    read -r -p 'Absolute path to the previous activate.sh: ' old
  fi
  test -r "$old"
  source "$old"
  test "$SYSTEM_NAME" = blueback
  test "$TRIAL_RELEASE" != "$BB_NEW"
  test -r "$BUILD_WORKSPACE/workspace-manifest.yaml"
  printf '%s\n' "$old" > "$BB_RUN/previous-session"
  export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BASELINE_VALUES="$BUILD_VALUES"
  export CATALOG="$BASELINE_WORKSPACE/catalog"
  "$CSE_PYTHON" -c 'import yaml'
  "$CSE_PYTHON" "$STACK_COMPOSER" init-workspace --help >/dev/null
  verify_spack_tool_root
  "$CSE_PYTHON" "$BB_RUN/stack-content/systems/blueback/check-restart.py" inspect \
    | tee "$BB_RUN/baseline.txt"
  sha256sum "$BUILD_WORKSPACE"/environments/*/*/spack.lock > "$BB_RUN/old.sha256"
  find "$SPACK_USER_STATE_ROOT" -name repo.yaml -path '*/builtin/repo.yaml' -print
  printf 'Recorded bootstrap location %s\n' "$SPACK_USER_STATE_ROOT/bootstrap"
  "$CSE_PYTHON" "$BB_RUN/stack-content/systems/blueback/check-restart.py" process-check
  sha256sum "$STACK_COMPOSER" "$INSPECTOR/cluster-inspector" > "$BB_RUN/tools.sha256"
)
```

The process check observes one short-lived child and starts a Python worker. If either fails, retry on an allowed host with the approved runtime. Do not disable process monitoring. This check does not exercise Spack or the scheduler.

Confirm the saved tool commits in the session status against the approved local versions. Check the bootstrap path against the retained admission record. The printed builtin file locations are candidates only. Use the approved **directory containing `repo.yaml` and `packages/`**, possibly outside this search. Confirm its Git checkout is clean and admitted. The values helper enforces the Spack Packages origin and commit `d4f7c711a6a42f1c4d551c8fd10fce9a11340a81`. Keep Spack 1.2.2. Never reclone Spack, replace the recipe pin or bootstrap a missing solver during a build.

## 3. Check live modules and recover local changes

Use the module chains and exact versions printed in `baseline.txt`. Confirm one coherent CPE with GNU and CCE Cray MPICH flavors, libfabric and cray-pmi. A newly available default alone does not invalidate an existing selection. Do not substitute the newest match. Check the entrance paths printed below against the previous restricted release.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/previous-session")"
  type module
  module list 2>&1 | tee "$BB_RUN/login-modules.txt"
  for m in PrgEnv-gnu PrgEnv-cray cce cray-mpich libfabric cray-pmi; do
    module spider "$m" 2>&1 | tee "$BB_RUN/$m.txt"
  done
  root="$BUILD_RELEASE_ROOT/modules"
  if test -d "$root"; then
    find "$root" -type f -path '*/cse/*' -print | sort > "$BB_RUN/old-modules.txt"
    head -50 "$BB_RUN/old-modules.txt"
  fi
  export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BASELINE_VALUES="$BUILD_VALUES"
  export CATALOG="$BASELINE_WORKSPACE/catalog"
  "$CSE_PYTHON" "$BB_RUN/stack-content/systems/blueback/check-restart.py" selections > "$BB_RUN/modules.env"
  source "$BB_RUN/modules.env"
  for name in "$CSE_SHARED_COMPILER_PUBLIC_NAME" "$CSE_PLATFORM_COMPILER_PUBLIC_NAME"; do
    test -n "$name"
    if test -f "$root/entrances/cse/$name"; then
      (
        module use "$root/entrances"
        module show "cse/$name"
        module load "cse/$name"
        module avail cse/
        module load Serial
        module list
        module avail cse/
      ) 2>&1 | tee "$BB_RUN/old-$name.txt"
    else
      echo "No previous entrance for $name. Record as unexposed."
    fi
  done
)
```

An existing entrance should resolve to the old release, show Core/Common packages, then expose Serial packages. Missing previous exposure is an evidence gap. A load error, conflicting module, different compiler flavor or missing external prefix requires investigation. Check each selected external with `module spider` using its full recorded name. Check its concrete prefix and the login and compute targets against the validated profile. Never accept `cray-mpich-abi*` as native MPI. Preserve the GCC MPI hold until native two-node validation. No MPI execution is required today.

## 4. Create a separate saved session and compare inputs

Use the retained catalog snapshot when its digest matches. If the previous review shows material drift, use [Recovery](#recovery) before continuing. The new operator session keeps the existing work root for the admitted tools and redirects Content to the clean candidate. The current site group and shared parent permissions must already be valid.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/previous-session")"
  export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BASELINE_VALUES="$BUILD_VALUES"
  export CATALOG="$BASELINE_WORKSPACE/catalog"
  candidate="$BB_RUN/stack-content"
  scripts="$candidate/pilots/cse-pilot/scripts"
  check="$candidate/systems/blueback/check-restart.py"
  read -r -p 'Admitted builtin directory containing repo.yaml: ' builtin
  test -r "$builtin/repo.yaml"
  test -d "$builtin/packages"
  test -d "$SPACK_USER_STATE_ROOT/bootstrap"
  session="$WORK_ROOT/operator-sessions/blueback/$BB_NEW"
  test ! -e "$session"
  test ! -L "$session"
  "$CSE_PYTHON" "$check" selections > "$BB_RUN/recovered.sh"
  cat "$BB_RUN/recovered.sh"
  "$CSE_PYTHON" "$scripts/create-operator-session.py" \
    --system blueback --trial-root "$CSE_TRIAL_ROOT" --tools-root "$CSE_TOOLS_ROOT" \
    --work-root "$WORK_ROOT" --bootstrap-python "$CSE_BOOTSTRAP_PYTHON" \
    --trial-release "$BB_NEW" --catalog-release "$CATALOG_RELEASE" \
    --branch codex/cse-trial-closure-restart --group "$CSE_GROUP" \
    --spack-mode "$SPACK_RUNTIME_MODE" --spack-source "$SPACK_SOURCE" \
    --spack-version "$SPACK_VERSION" --spack-commit "$SPACK_COMMIT"
  {
    cat "$BB_RUN/recovered.sh"
    printf 'export BB_RUN=%q\n' "$BB_RUN"
    printf 'export BASELINE_WORKSPACE=%q\n' "$BASELINE_WORKSPACE"
    printf 'export BASELINE_VALUES=%q\n' "$BASELINE_VALUES"
    printf 'export CONTENT=%q\n' "$candidate"
    printf 'export CATALOG=%q\n' "$CATALOG"
    printf 'export CSE_BUILTIN_REPO_PATH=%q\n' "$builtin"
    echo 'export SYSTEM_DIR="$CONTENT/systems/blueback"'
    echo 'export CSE_HARDENING_REFERENCE_WORKSPACE="$BASELINE_WORKSPACE"'
    echo 'export CSE_HARDENING_SCOPE=closure'
    echo 'export BUILD_VALUES="$BUILD_EVIDENCE/inputs/cse-trials-build-values.yaml"'
  } > "$session/provider-selections.sh"
  printf '%s\n' "$session/activate.sh" > "$BB_RUN/new-session"
  echo "Review $session/provider-selections.sh before using the new session"
)
```

Verify the proposed names, node types, target and job count. Resume from this next block if the session exists but the workspace has never been rendered. The new session may report missing tool stamps. Verify the previously accepted binaries and commits, then retain the matching stamps. Never stamp an unverified executable.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/new-session")"
  test "$SYSTEM_NAME" = blueback
  test "$TRIAL_RELEASE" = "$BB_NEW"
  test "$BUILD_WORKSPACE" != "$BASELINE_WORKSPACE"
  test "$CSE_HARDENING_SCOPE" = closure
  sha256sum -c "$BB_RUN/tools.sha256"
  sha256sum -c "$BB_RUN/old.sha256"
  verify_spack_tool_root
  for d in "$BUILD_WORKSPACE" "$BUILD_RELEASE_ROOT" "$BUILDCACHE_ROOT" "$BUILD_EVIDENCE"; do
    test ! -e "$d" && test ! -L "$d" || { echo "Already exists $d"; exit 1; }
  done
  parent="$(dirname "$BUILD_WORKSPACE")"
  test -w "$parent"
  test -g "$parent"
  test "$(stat -c %G "$parent")" = "$CSE_GROUP"
  install -d -m 2770 -g "$CSE_GROUP" "$BUILD_RELEASE_ROOT" "$BUILDCACHE_ROOT" \
    "$BUILD_EVIDENCE" "$BUILD_EVIDENCE/inputs"
  cp "$BB_RUN"/{sources.txt,tools.sha256,baseline.txt,old.sha256} "$BUILD_EVIDENCE/"
  "$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/create-build-values.py"
  "$CSE_PYTHON" "$SYSTEM_DIR/check-restart.py" compare
  echo "Selections verified. Review $BUILD_VALUES"
)
```

The check compares the compiler, seed, MPI, module chains, target, scopes, Spack and builtin pins and the eight reference hashes. Keep changed paths under the new release. Read the stored job count against current site limits. Keep the same reviewed source cache. New path names and closure requirements are expected. Investigate other changes.

## 5. Render once and review before solving

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/new-session")"
  test "$TRIAL_RELEASE" = "$BB_NEW"
  test ! -e "$BUILD_WORKSPACE"
  test ! -L "$BUILD_WORKSPACE"
  "$CSE_PYTHON" "$SYSTEM_DIR/check-restart.py" compare
  pilot="$CONTENT/pilots/cse-pilot"
  "$CSE_PYTHON" "$STACK_COMPOSER" init-workspace \
    --blueprint "$pilot" --catalog "$CATALOG" \
    --values "$BUILD_VALUES" --output "$BUILD_WORKSPACE"
  cd "$BUILD_WORKSPACE"
  test -x ./cse-build
  test "$(stat -c %G .)" = "$CSE_GROUP"
  test "$(stat -c %a .)" = 2770
  test "$(stat -c %a cse-build)" = 770
  test -z "$(find environments -name spack.lock -print -quit)"
  "$CSE_PYTHON" scripts/verify-lockfiles.py --workspace-only
  grep -Fx 'CLOSURE_HARDENING = True' scripts/verify-lockfiles.py
  for file in environments/*/*/spack.yaml; do
    grep -H 'hardening.yaml' "$file"
  done
  "$CSE_PYTHON" "$pilot/scripts/compare-trial-workspaces.py" \
    "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" --overlays-only \
    | tee "$BUILD_EVIDENCE/overlays.json"
  for tree in modulefiles configs/environments; do
    if diff -ru "$BASELINE_WORKSPACE/$tree" "$tree" > "$BUILD_EVIDENCE/$(basename "$tree").diff"; then
      echo "Identical $tree"
    else
      rc=$?
      test "$rc" = 1
      echo "Review $tree differences under $BUILD_EVIDENCE"
    fi
  done
  ./cse-build login overlay status
  ./cse-build login status
)
```

**Pause for review.** Retain changes needed by both compiler surfaces. Review `retained_only`, `changed` and `candidate_only` packages and supporting files. Use [overlay recovery](../../pilots/cse-pilot/OVERLAY-RECOVERY.md) to dry-run and apply accepted corrections. Never copy the entire old recipe tree. Keep the approved Miniforge 26.9.4-1 overlay and verify its installer digest during intake. Check both new compiler entrances, Serial and MPI selectors and `cse/<package>/<version>` naming against local changes. Expected release path differences are harmless after review. Keep actual user exposure disabled.

## 6. Concretize all eight and verify

The unfiltered CSE Build command creates missing locks. In this fresh workspace all eight are missing. Retry the same block after an interruption with unchanged inputs. Each attempt retains its own logs.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/new-session")"
  test "$TRIAL_RELEASE" = "$BB_NEW"
  test "$BUILD_WORKSPACE" != "$BASELINE_WORKSPACE"
  cd "$BUILD_WORKSPACE"
  "$CSE_PYTHON" "$SYSTEM_DIR/check-restart.py" compare
  sha256sum -c "$BB_RUN/old.sha256"
  test "$(git -C "$CONTENT" rev-parse HEAD)" = "$(awk '$1=="stack-content"{print $2}' "$BB_RUN/sources.txt")"
  test -z "$(git -C "$CONTENT" status --porcelain --untracked-files=normal)"
  logs=$(mktemp -d "$BUILD_EVIDENCE/solve.XXXXXX")
  chmod 2770 "$logs"
  echo "Evidence $logs"
  ./cse-build login concretize 2>&1 | tee "$logs/concretize.log"
  ./cse-build login verify 2>&1 | tee "$logs/verify.log"
  "$CSE_PYTHON" "$SYSTEM_DIR/check-restart.py" finish | tee "$logs/summary.txt"
  "$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/compare-trial-workspaces.py" \
    "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" | tee "$logs/changes.json"
  sha256sum environments/*/*/spack.lock > "$logs/locks.sha256"
  sha256sum -c "$logs/locks.sha256"
  sha256sum -c "$BB_RUN/old.sha256"
  echo "Eight locks checked. Review $logs/changes.json before intake."
)
```

Review additions and removals, structure changes and missing compiler edges. A changed hash can follow a flag change alone. A changed source, variant, patch or resource warrants an intake review. Do not infer source completeness from matching package names. Record unresolved decisions and hold affected builds. [Fran uses Blueback for source acquisition](../fran/runbook-notes.md#restricted-network-source-transfer-through-blueback). Confirm the route Monday and use Fran's own locks for its transfer.

## Recovery

**Reconnect** in fresh Bash. Set the same run directory and release as in step 1. The stage determines where to resume. If only `previous-session` exists, return to step 2 or 3. If the new session exists, check its paths and provider file first.

```bash
export BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
export BB_NEW=blueback-closure-20261214
(
  set -e
  source "$(cat "$BB_RUN/new-session")"
  test "$TRIAL_RELEASE" = "$BB_NEW"
  if test -x "$BUILD_WORKSPACE/cse-build"; then
    cd "$BUILD_WORKSPACE"
    ./cse-build login status
  else
    printf 'Values %s\nWorkspace %s\n' "$BUILD_VALUES" "$BUILD_WORKSPACE"
  fi
)
```

| Symptom | What to do next |
|---|---|
| Git asks for credentials, a branch is missing or a pin moved | Check public visibility and branch spelling in GitHub. Compare the full reviewed commit. Never fall back to main. For a partial clone keep the directory, choose a fresh `BB_RUN` and retry step 1. Use approved offline delivery if required. |
| Missing catalog or digest mismatch | Try the original saved `CATALOG` by omitting the snapshot override in steps 2, 3 and 4. Require matching recorded digest. If neither copy matches, restore the exact reviewed archive or start a new catalog review. |
| Missing values or inconsistent baseline | Recover the file matching the original manifest digest. Use `BASELINE_VALUES` to point to the restored copy in steps 2 and 4. Do not use the example file. If the old installation changed after rendering, reconcile the retained values, live module edits and last lock records before adoption. |
| Missing or incomplete old lock | Recover that exact lock from the same release backup into a separate reference copy. Verify its digest against the retained evidence. If no backup exists, recreate a disposable **original-policy** workspace with original inputs and solve there. Review the new reference as a replacement baseline and select its session. Never solve in the retained installation or silently switch to roots-only. |
| New default, but previous modules still resolve | Verify recorded versioned chains, prefixes, MPI flavors, OS, fabric and applicable targets. Document additions. Keep the existing catalog if selected facts are unchanged. |
| Inspector or Composer missing, stale or incompatible | Rebuild only the affected tool from the reviewed checkout using the procedure below. Do not update an approved tool solely because a newer branch exists. |
| Wrong permissions or group | Have the owner check membership and the setgid parent against the [restricted setup](https://github.com/ray12514/stack-planning/blob/ccfa3ab4934ae0a1ab259036683f31ff31aa271b/docs/runbook.md). Stop writers before `./cse-build login permissions` in the new workspace. Rerun verify. Avoid recursive changes to old installations. |
| Bad builtin path, pin, bootstrap or source | Locate the admitted local checkout or restore it and the approved solver state through intake. Correct the **new** session's path before rendering. If a new values file is needed before rendering, preserve the failed attempt and use another fresh release ID for step 4. |
| Shared MPI consumer or module policy differs | Compare the exact differences printed by the check. Preserve any accepted fixes in the candidate source and repeat with reviewed inputs. Never mix Cray MPI flavors, add ABI compatibility modules or bypass a held selector. |
| Solver or hardening failure | Save the first error, environment and lock comparison. Check target, compiler edges, overlays and provider scopes. Correct the owning input. A new compiled coordinate needs reviewed flag coverage and a fresh render if the generated policy changes. Never remove hardening to make the solve pass. |
| Busy workspace, interrupted command or failed process check | Wait for the owning job to finish and confirm no writers remain. Do not delete lock files. Use status, then repeat step 6 if inputs are unchanged. For a changed recipe, follow the focused repair below. |

### Tool recovery and live profile comparison

The pinned Inspector and Composer sources bundle the same profile schema. It does not accept the optional `build_resources` field. If the retained profile contains that field, keep the approved tools that handled it or recover a compatible, reviewed pair before rendering. Never strip fields from the catalog to force acceptance.

Run only for the affected tool in an approved tool-preparation context. Use the fresh clones. Composer rebuilds can fetch Python dependencies and Inspector needs Go 1.22+. Retain build receipts and approve the replacement before use. If rebuilding Composer before step 2, set `COMPOSER`, `CSE_PYTHON` and `STACK_COMPOSER` as below after sourcing the old session in steps 2 and 4. Retain these overrides in the new provider file, then regenerate and verify the tool hashes. Keep the old tool and session stamps intact.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/previous-session")"
  source "$BB_RUN/stack-content/pilots/cse-pilot/scripts/operator-session.sh"
  unset STACK_PLANNING  # Use the schemas bundled with the reviewed tool sources.
  test ! -e "$BB_RUN/stack-planning" || exit 1
  if grep -q 'build_resources' "$BUILD_WORKSPACE/catalog/profile.yaml"; then
    echo "Check build_resources compatibility before replacing any tool." >&2
    exit 1
  else
    test "$?" = 1 || exit 1
  fi
  export CSE_TOOL_STATE_ROOT="$BB_RUN/tool-state"
  mkdir -p "$CSE_TOOL_STATE_ROOT"
  export INSPECTOR="$BB_RUN/cluster-inspector"
  export COMPOSER="$BB_RUN/stack-composer"
  export CSE_PYTHON="$COMPOSER/.venv/bin/python"
  export STACK_COMPOSER="$COMPOSER/dist/stack-composer.pyz"
  read -r -p 'Rebuild inspector or composer? ' tool
  case "$tool" in inspector|composer) cse_rebuild_tools "$tool" ;; *) exit 1 ;; esac
)
```

For uncertain compiler, MPI or fabric facts, collect a **new** system fragment. This example reuses the three previous Blueback node fragments only when they still describe current nodes. Verify filenames and completeness before merging. For missing or changed node facts use the node procedure below first. Inspector `verify` checks profile structure and semantics. A retained profile passing verification alone cannot establish that live facts match.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/previous-session")"
  ci="$INSPECTOR/cluster-inspector"
  work=$(mktemp -d "$BB_RUN/probe.XXXXXX")
  echo "Probe evidence $work"
  "$ci" verify "$BUILD_WORKSPACE/catalog/profile.yaml"
  "$ci" probe-system --system blueback \
    --hints "$BB_RUN/stack-content/systems/blueback/inspector-hints.yaml" \
    --record "$work/transcript.yaml" --output "$work/system.frag.yaml"
  "$ci" merge --system-fragment "$work/system.frag.yaml" \
    --node "$PROBE_DIR/login.frag.yaml" --node "$PROBE_DIR/compute.frag.yaml" \
    --node "$PROBE_DIR/apu.frag.yaml" --output "$work/profile.yaml"
  "$ci" verify "$work/profile.yaml"
  if grep -n 'cray-mpich-abi' "$work/profile.yaml"; then exit 1; fi
  "$CSE_PYTHON" "$BB_RUN/stack-content/pilots/cse-pilot/scripts/compare-platform-profile.py" \
    "$BUILD_WORKSPACE/catalog/profile.yaml" "$work/profile.yaml" | tee "$work/delta.json"
)
```

A comparison exit of 1 requests review. Inspect `CHANGED`, `MISSING`, `ADDED` and `UNVERIFIED` sections. Record whether each affects selected inputs. For node drift run this on each affected physical node in the appropriate allocation and replace only that fragment argument in the merge. For widespread OS, CPE or topology drift, recollect every affected type and the system fragment. If the tool was rebuilt, select the reviewed replacement path for `ci` in both blocks.

```bash
(
  set -e
  source "$(cat "$BB_RUN/previous-session")"
  ci="$INSPECTOR/cluster-inspector"
  read -r -p 'Recorded node type on this host: ' node
  read -r -p 'Recorded role (runtime, build_host or both): ' role
  [[ $node =~ ^[a-zA-Z0-9_-]+$ ]] || exit 1
  case "$role" in runtime|build_host|both) ;; *) exit 1 ;; esac
  work=$(mktemp -d "$BB_RUN/node.XXXXXX")
  "$ci" probe-node --node-type "$node" --role "$role" --runner this \
    --output "$work/$node.frag.yaml"
  echo "$work/$node.frag.yaml"
)
```

If selected inputs changed, stop the unchanged-baseline path. Follow [the profile and render-static steps](https://github.com/ray12514/stack-planning/blob/ccfa3ab4934ae0a1ab259036683f31ff31aa271b/docs/runbook.md) with a new catalog ID and a new trial ID, then review provider selection and the new reference. Never edit the old catalog or waive a failed comparison.

### Focused repair

After a reviewed overlay change, obtain the affected environments from `overlay status` and the overlay transaction. Run this once per affected environment and then repeat **step 6**. If a shared correction touches both surfaces, include both. Do not apply `--reconcretize` to an unfiltered command.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/new-session")"
  test "$TRIAL_RELEASE" = "$BB_NEW"
  cd "$BUILD_WORKSPACE"
  ./cse-build login overlay status
  read -r -p 'Affected compiler/lane from the table: ' lane
  [[ $lane =~ ^(gcc|cce)/(core|common|serial|mpi-cray-mpich)$ ]] || exit 1
  ./cse-build login concretize --environment "$lane" --reconcretize
)
```

## Handoff

Save the module comparison, selected profile decision, tool pins, overlay dispositions and eight lock digests with restricted evidence. Record gaps explicitly. Pass Monday's milestone only when the launcher and the independent summary both pass, previous lock checksums still match, and unexplained changes have been resolved.

After approval of the source list, run `./cse-build login fetch` in the candidate workspace in the approved intake context. Review the eight intake receipts, archive verification and scans separately. Build later with `./cse-build compute install` inside a real compute allocation. This is a prefetch procedure with site restrictions. It supplies no guarantee of outbound denial. Send missing inputs back through intake.

The [hardening policy](../../pilots/cse-pilot/hardening-policy.yaml) applies to eligible builds across the dependency graph. Verify effective compiler and linker flags and output-specific PIE/PIC on actual builds. Record CCE Fortran limitations and inspect packages lacking language edges. Verify Miniforge as an approved binary. Defer parallel HDF5, NetCDF and FFTW checks until private modules and two physical nodes are available. Complete SBOM, validation, release membership, review and signing separately under the [seven checkpoints](../../pilots/cse-pilot/TRIAL-RESTART-DRAFT.md).

Command references include [Git clone](https://git-scm.com/docs/git-clone), [Git ls-remote](https://git-scm.com/docs/git-ls-remote), [Lmod](https://lmod.readthedocs.io/en/latest/010_user.html) and [Spack environments](https://spack.readthedocs.io/en/v1.2.0/environments.html). CSE commands follow the launcher in this branch.
