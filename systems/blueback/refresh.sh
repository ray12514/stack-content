#!/usr/bin/env bash
# Child process only. No profile collection, package fetch, install, or publication.
set -Ee -o pipefail
umask 077
stop() { echo "STOP — $*" >&2; exit 1; }
stage() { phase=$1; echo "=== $phase ==="; }
phase=startup
trap 'echo "STOP — $phase failed at line $LINENO. See the restricted run log." >&2' ERR
: "${BB_RUN:?}" "${BB_NEW:?}" "${BB_COMMIT:?}"
check_pair() {
  [[ $BB_NEW == blueback-trial-002 && ${BB_RELEASE:-} == blueback-catalog-002 ]] ||
    stop 'Use the Trial 002 launcher with blueback-catalog-002'
}
check_pair
[[ -z ${SPACK_ENV:-} ]] || stop "Check active Spack environment"
export PYTHONDONTWRITEBYTECODE=1
# Preserve the candidate content pin in the saved session and values recovery record.
driver=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
[[ $(git -C "$driver" rev-parse HEAD) == "${BB_DRIVER_COMMIT:?}" &&
   -z $(git -C "$driver" status --porcelain --untracked-files=all) ]] || stop 'Unexpected refresh driver'
src=$(cd "$BB_RUN/refresh-$BB_COMMIT" && pwd -P)
git -C "$driver" diff --quiet "$BB_COMMIT" "$BB_DRIVER_COMMIT" -- \
  pilots/cse-pilot/templates pilots/cse-pilot/scripts templates systems/blueback/check-restart.py \
  systems/blueback/review-scope.py || stop 'Driver and content inputs differ'
check="$src/systems/blueback/check-restart.py"
helper="$driver/systems/blueback/refresh-catalog.py"
pilot="$src/pilots/cse-pilot"
run=$BB_RUN
echo "Candidate $BB_NEW | catalog $BB_RELEASE"
stage 'Verify accepted Blueback inputs'
# shellcheck disable=SC1090
source "$(cat "$run/previous-session")"
# shellcheck disable=SC1091
if [[ -r $run/reviewed-tools.sh ]]; then source "$run/reviewed-tools.sh"; fi
umask 077
check_pair
[[ $SYSTEM_NAME == blueback && $TRIAL_RELEASE != "$BB_NEW" && $CATALOG_RELEASE != "$BB_RELEASE" &&
   $STATIC_ROOT == "$CSE_TRIAL_ROOT/restricted/catalogs" ]] || stop 'Check retained session and catalog root'
export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BB_CATALOG_RECEIPT="$run/refresh.json"
BASELINE_VALUES=$(cat "$run/values-path")
BB_REFERENCE_CATALOG=$(cat "$run/catalog-path")
export BASELINE_VALUES BB_REFERENCE_CATALOG
sha256sum -c "$run/old.sha256"
sha256sum -c "$run/tools.sha256"
for tool in "$STACK_COMPOSER" "$INSPECTOR/cluster-inspector"; do
  grep -Fqx "$(sha256sum "$tool")" "$run/tools.sha256" || stop 'Tool paths differ from the accepted baseline'
done
[[ $(git -C "$src" rev-parse HEAD) == "$BB_COMMIT" && -z $(git -C "$src" status --porcelain) ]] ||
  stop 'Unexpected candidate source'
stage 'Verify previous versions and create or reuse the Trial 002 catalog'
"$CSE_PYTHON" -u "$helper" refresh
stage 'Verify local Spack package recipes'
"$CSE_PYTHON" -u "$helper" recipes
builtin=$(cat "$run/builtin.path")
[[ -d $SPACK_USER_STATE_ROOT/bootstrap ]] || stop 'Check approved bootstrap directory'
verify_spack_tool_root || stop 'Check retained Spack tool pin'
session="$WORK_ROOT/operator-sessions/blueback/$BB_NEW"
[[ -n $WORK_ROOT && $session = /* && ! -L $session ]] || stop 'Check session path'
stage 'Verify previous module entrances and prepare session'
export CATALOG="$BB_REFERENCE_CATALOG"
"$CSE_PYTHON" "$check" selections > "$run/refresh-selections.sh"
# shellcheck disable=SC1091
source "$run/refresh-selections.sh"
for name in "$CSE_SHARED_COMPILER_PUBLIC_NAME" "$CSE_PLATFORM_COMPILER_PUBLIC_NAME"; do
  entrances="$BUILD_RELEASE_ROOT/modules/entrances"
  if [[ -f "$entrances/cse/$name" || -f "$entrances/cse/$name.lua" ]]; then
    (
      type module >/dev/null
      module use "$entrances"
      module load "cse/$name"
      module load Serial
      module list
    )
  else
    echo "Previous entrance $name unexposed. No change to public modules."
  fi
done
if [[ ! -e $run/refresh-session.sha256 ]]; then
  [[ ! -e $session && ! -e $run/new-session ]] || stop 'Existing session is not owned by this refresh'
  "$CSE_PYTHON" "$pilot/scripts/create-operator-session.py" \
    --system blueback --trial-root "$CSE_TRIAL_ROOT" --tools-root "$CSE_TOOLS_ROOT" \
    --work-root "$WORK_ROOT" --bootstrap-python "$CSE_BOOTSTRAP_PYTHON" \
    --trial-release "$BB_NEW" --catalog-release "$BB_RELEASE" \
    --branch codex/cse-trial-closure-restart --group "$CSE_GROUP" \
    --spack-mode "$SPACK_RUNTIME_MODE" --spack-source "$SPACK_SOURCE" \
    --spack-version "$SPACK_VERSION" --spack-commit "$SPACK_COMMIT"
  {
    cat "$run/refresh-selections.sh"
    for var in BB_RUN BB_COMMIT BB_NEW BB_RELEASE BASELINE_WORKSPACE BASELINE_VALUES BB_REFERENCE_CATALOG BB_CATALOG_RECEIPT CSE_PYTHON INSPECTOR STACK_COMPOSER; do
      printf 'export %s=%q\n' "$var" "${!var}"
    done
    printf 'export CONTENT=%q\nexport CSE_BUILTIN_REPO_PATH=%q\n' "$src" "$builtin"
    echo 'export SYSTEM_DIR="$CONTENT/systems/blueback"'
    echo 'export CSE_HARDENING_REFERENCE_WORKSPACE="$BASELINE_WORKSPACE"'
    echo 'export CSE_HARDENING_SCOPE=closure'
    echo 'export BUILD_VALUES="$BUILD_EVIDENCE/inputs/cse-trials-build-values.yaml"'
  } > "$session/provider-selections.sh"
  printf '%s\n' "$session/activate.sh" > "$run/new-session"
  sha256sum "$session"/{activate.sh,provider-selections.sh} "$run"/{refresh.json,recipe-selection.json,builtin.path,new-session} > "$run/refresh-session.sha256"
fi
sha256sum -c "$run/refresh-session.sha256"
launcher_commit=$BB_COMMIT
# shellcheck disable=SC1091
source "$session/activate.sh"
check_pair
# The first closure generator failed after session creation, before writing values.
# Keep that verified session intact and use the corrected source in this child only.
export BB_SESSION_COMMIT="$BB_COMMIT"
if [[ $BB_COMMIT != "$launcher_commit" ]]; then
  [[ $BB_COMMIT == 044039888d3579d1b7e9a6eed5e89f9979db2a1b &&
     $BB_RUN == "$run" && ! -L $run/refresh-$BB_COMMIT && $CONTENT -ef "$run/refresh-$BB_COMMIT" &&
     $(git -C "$CONTENT" rev-parse HEAD) == "$BB_COMMIT" ]] &&
    previous_status=$(git -C "$CONTENT" status --porcelain --untracked-files=all) && [[ -z $previous_status ]] ||
    stop 'Unexpected saved session source. Preserve the previous receipt.'
  export BB_COMMIT="$launcher_commit" CONTENT="$src" SYSTEM_DIR="$src/systems/blueback"
  echo "Resuming verified session $BB_SESSION_COMMIT with corrected build values from $BB_COMMIT"
fi
[[ $TRIAL_RELEASE == "$BB_NEW" && $CATALOG_RELEASE == "$BB_RELEASE" && $BUILD_WORKSPACE != "$BASELINE_WORKSPACE" &&
   $CATALOG == "$STATIC_ROOT/blueback/static/$BB_RELEASE" && $CONTENT == "$src" &&
   $CSE_BUILTIN_REPO_PATH == "$builtin" && $CSE_HARDENING_SCOPE == closure ]] || stop 'Incorrect candidate session'
verify_spack_tool_root || stop 'Check new session Spack tool pin'
sha256sum -c "$run/tools.sha256"
umask 0007
stage 'Create and compare closure-hardened build inputs'
for d in "$BUILD_WORKSPACE" "$BUILD_RELEASE_ROOT" "$BUILDCACHE_ROOT" "$BUILD_EVIDENCE"; do
  [[ $d == "$CSE_TRIAL_ROOT/restricted/"*"/$BB_NEW" && ! -L $d ]] || stop "Check new path $d"
  if [[ ! -f $run/refresh-created ]]; then
    [[ ! -e $d ]] || stop "Already exists $d"
  fi
done
if [[ ! -f $run/refresh-created ]]; then
  parent=$(dirname "$BUILD_WORKSPACE")
  [[ -w $parent && -g $parent && $(stat -c %G "$parent") == "$CSE_GROUP" ]] || stop 'Check shared workspace parent permissions'
  install -d -m 2770 -g "$CSE_GROUP" "$BUILD_RELEASE_ROOT" "$BUILDCACHE_ROOT" "$BUILD_EVIDENCE" "$BUILD_EVIDENCE/inputs"
  cp "$run"/{sources.txt,tools.sha256,baseline.txt,old.sha256,refresh.json,recipe-selection.json} "$BUILD_EVIDENCE/"
  for item in "$run"/refresh-hold-*.json "$run/reviewed-baseline.json" "$run"/sources.before-*.txt; do
    if [[ -f $item ]]; then cp "$item" "$BUILD_EVIDENCE/"; fi
  done
  printf 'stack-content %s\ntrial_release %s\ncatalog_release %s\n' "$BB_COMMIT" "$BB_NEW" "$BB_RELEASE" > "$BUILD_EVIDENCE/candidate-source.txt"
  printf '%s\n' "$BUILD_WORKSPACE" > "$run/refresh-created"
fi
[[ $(cat "$run/refresh-created") == "$BUILD_WORKSPACE" ]] || stop 'Workspace path changed'
if [[ $BB_SESSION_COMMIT != "$BB_COMMIT" ]]; then
  record="$BUILD_EVIDENCE/values-recovery.txt"
  recovery_source() {
    printf 'session %s\nstack-content %s\n' "$BB_SESSION_COMMIT" "$BB_COMMIT"
    sha256sum "$pilot/scripts/create-build-values.py" "$run/refresh-session.sha256"
  }
  if [[ ! -e $record && ! -L $record ]]; then
    [[ ! -e $BUILD_VALUES && ! -L $BUILD_VALUES && ! -e $BUILD_WORKSPACE &&
       ! -e $run/refresh-workspace.sha256 ]] || stop 'Recovery requires the original pre-values stop'
    ( set -C; recovery_source > "$record" )
  fi
  if [[ ! -f $record || -L $record ]] || ! recovery_source | cmp -s - "$record"; then
    stop 'Build-values recovery source differs from recorded evidence'
  fi
fi
if [[ ! -e $BUILD_VALUES ]]; then
  "$CSE_PYTHON" "$pilot/scripts/create-build-values.py"
fi
"$CSE_PYTHON" "$check" compare
if [[ ${BB_STOP_AFTER:-} == 4 ]]; then
  echo "Step 4 complete. Verified $TRIAL_RELEASE with $CATALOG_RELEASE."
  exit 0
fi
stage 'Render and check new workspace'
if [[ ! -e $BUILD_WORKSPACE ]]; then
  [[ ! -e $run/refresh-workspace.sha256 ]] || stop 'Previously rendered workspace absent'
  "$CSE_PYTHON" "$STACK_COMPOSER" init-workspace --blueprint "$pilot" --catalog "$CATALOG" \
    --values "$BUILD_VALUES" --output "$BUILD_WORKSPACE"
  [[ -z $(find "$BUILD_WORKSPACE/environments" -name spack.lock -print -quit) ]] || stop 'Unexpected locks in new workspace'
  sha256sum "$BUILD_VALUES" "$BUILD_WORKSPACE/workspace-manifest.yaml" > "$run/refresh-workspace.sha256"
fi
sha256sum -c "$run/refresh-workspace.sha256"
cd "$BUILD_WORKSPACE"
[[ -x ./cse-build && $(stat -c %G .) == "$CSE_GROUP" && $(stat -c %a .) == 2770 &&
   $(stat -c %a cse-build) == 770 ]] || stop 'Review generated permissions'
"$CSE_PYTHON" "$helper" workspace
"$CSE_PYTHON" scripts/verify-lockfiles.py --workspace-only
grep -Fx 'CLOSURE_HARDENING = True' scripts/verify-lockfiles.py
for file in environments/*/*/spack.yaml; do grep -H 'hardening.yaml' "$file"; done
logs=$(mktemp -d "$BUILD_EVIDENCE/solve.XXXXXX")
chmod 2770 "$logs"
echo "Evidence $logs"
for tree in modulefiles configs/environments; do
  diff -ru "$BASELINE_WORKSPACE/$tree" "$tree" > "$logs/${tree##*/}.diff" || [[ $? == 1 ]]
done
./cse-build login overlay status
./cse-build login status
stage 'Verify and carry forward approved Blueback overlays'
sha256sum -c "$run/old.sha256"
"$CSE_PYTHON" -u "$helper" overlays "$logs"
./cse-build login overlay status
if [[ ${BB_STOP_AFTER:-} == 5 ]]; then
  echo "Step 5 complete. Verified $TRIAL_RELEASE with $CATALOG_RELEASE."
  exit 0
fi
stage 'Concretize all eight environments and verify'
sha256sum -c "$run/old.sha256"
./cse-build login concretize 2>&1 | tee "$logs/concretize.log"
./cse-build login verify 2>&1 | tee "$logs/verify.log"
"$CSE_PYTHON" "$check" finish | tee "$logs/summary.txt"
"$CSE_PYTHON" "$pilot/scripts/compare-trial-workspaces.py" "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" > "$logs/changes.json"
sha256sum environments/*/*/spack.lock > "$logs/locks.sha256"
sha256sum -c "$logs/locks.sha256"
sha256sum -c "$run/old.sha256"
"$CSE_PYTHON" "$helper" finish "$logs/provenance.json" | tee "$logs/external-delta.json"
echo "$TRIAL_RELEASE | $CATALOG_RELEASE | 8/8 verified. Review $logs before source intake. No packages installed."
