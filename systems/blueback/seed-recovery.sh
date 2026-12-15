#!/usr/bin/env bash
# Run only through the guarded MONDAY.md launcher in a subshell.
set -Ee -o pipefail
umask 077
stop() { echo "STOP — $*" >&2; exit 1; }
stage() { phase=$1; echo "=== $phase ==="; }
phase="Check Trial 002 session"
trap 'echo "STOP — $phase failed at line $LINENO. Preserve both workspaces."' ERR
run=${BB_RUN:?}
driver=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
[[ -d $run/refresh.running && -z ${SPACK_ENV:-} && ! -L $run/new-session &&
   $(git -C "$driver" rev-parse HEAD) == "${BB_DRIVER_COMMIT:?}" &&
   -z $(git -C "$driver" status --porcelain --untracked-files=all) ]] || stop 'Check guard, shell and recovery pin'
sha256sum -c "$run"/{refresh-session,refresh-workspace,old,tools}.sha256 >/dev/null
source "$(cat "$run/new-session")"
[[ $BB_RUN == "$run" && $SYSTEM_NAME == blueback && $TRIAL_RELEASE == blueback-trial-002 &&
   $CATALOG_RELEASE == blueback-catalog-002 && $CSE_HARDENING_SCOPE == closure &&
   $BUILD_WORKSPACE == "$(cat "$run/refresh-created")" &&
   $BUILD_WORKSPACE == "$CSE_TRIAL_ROOT/restricted/workspaces/blueback/initial-conversion-trials/$TRIAL_RELEASE" &&
   $BUILD_EVIDENCE == "$CSE_TRIAL_ROOT/restricted/evidence/blueback/$TRIAL_RELEASE" &&
   $CSE_BUILTIN_REPO_PATH == "$(cat "$run/builtin.path")" &&
   $BUILD_WORKSPACE != "$BASELINE_WORKSPACE" && ! -L $BUILD_WORKSPACE && ! -L $BUILD_EVIDENCE ]] ||
  stop 'Check the original session, release pair and restricted paths'
grep -Fxq "$(sha256sum "$BUILD_VALUES")" "$run/refresh-workspace.sha256"
grep -Fxq "$(sha256sum "$STACK_COMPOSER")" "$run/tools.sha256"
verify_spack_tool_root || stop 'Spack tool verification failed'
export BB_SESSION_COMMIT="$BB_COMMIT" BB_COMMIT="$BB_DRIVER_COMMIT" CONTENT="$driver"
export SYSTEM_DIR="$driver/systems/blueback"
pilot="$driver/pilots/cse-pilot"
helper="$SYSTEM_DIR/refresh-catalog.py"
check="$SYSTEM_DIR/check-restart.py"
repair="$SYSTEM_DIR/seed-recovery.py"
"$CSE_PYTHON" "$helper" recipes
"$CSE_PYTHON" "$check" compare
"$CSE_PYTHON" "$helper" workspace

stage 'Preserve original inputs and check the approved external GCC seed'
export SEED_ORIGINAL="$BUILD_WORKSPACE" SEED_VALUES="$BUILD_VALUES"
parent="$(dirname "$SEED_ORIGINAL")/seed-recovery"
inputs="$BUILD_EVIDENCE/seed-recovery"
export BUILD_WORKSPACE="$parent/$TRIAL_RELEASE" BUILD_VALUES="$inputs/cse-trials-build-values.yaml"
echo "Recovery workspace $BUILD_WORKSPACE"
umask 0007
for dir in "$parent" "$inputs"; do
  if [[ ! -e $dir && ! -L $dir ]]; then install -d -m 2770 -g "$CSE_GROUP" "$dir"; fi
  [[ -d $dir && -O $dir && ! -L $dir && $(stat -c %G "$dir") == "$CSE_GROUP" &&
     $(stat -c %a "$dir") == 2770 ]] || stop 'Review recovery directory permissions'
done
"$CSE_PYTHON" "$repair" prepare
"$CSE_PYTHON" "$check" compare

stage 'Render or reopen the separate corrected workspace'
record="$run/seed-workspace.sha256"
[[ ! -L $record && ! -L $BUILD_WORKSPACE ]] || stop 'Unexpected recovery symlink'
if [[ ! -e $record ]]; then
  [[ ! -e $BUILD_WORKSPACE ]] || stop 'Unrecorded retry workspace. Preserve it for review.'
  "$CSE_PYTHON" "$STACK_COMPOSER" init-workspace --blueprint "$pilot" --catalog "$CATALOG" \
    --values "$BUILD_VALUES" --output "$BUILD_WORKSPACE"
  [[ -z $(find "$BUILD_WORKSPACE/environments" -name spack.lock -print -quit) ]] || stop 'Unexpected existing locks'
  ( umask 077; set -C; sha256sum "$BUILD_VALUES" "$inputs/bootstrap.json" "$BUILD_WORKSPACE/workspace-manifest.yaml" > "$record" )
fi
sha256sum -c "$record"
cd "$BUILD_WORKSPACE"
[[ -x ./cse-build && $(stat -c %G .) == "$CSE_GROUP" && $(stat -c %a .) == 2770 &&
   $(stat -c %a cse-build) == 770 ]] || stop 'Check workspace permissions'
"$CSE_PYTHON" "$helper" workspace
"$CSE_PYTHON" scripts/verify-lockfiles.py --workspace-only
grep -Fx 'CLOSURE_HARDENING = True' scripts/verify-lockfiles.py
logs=$(mktemp -d "$BUILD_EVIDENCE/solve.XXXXXX")
chmod 2770 "$logs"
echo "Evidence $logs"
for tree in modulefiles configs/environments; do
  diff -ru "$BASELINE_WORKSPACE/$tree" "$tree" > "$logs/${tree##*/}.diff" || [[ $? == 1 ]]
done
./cse-build login overlay status
./cse-build login status
stage 'Recheck retained overlays and restricted inputs'
"$CSE_PYTHON" -u "$helper" overlays "$logs"
./cse-build login overlay status
sha256sum -c "$run/old.sha256" "$record" >/dev/null
stage 'Concretize gcc/core first and verify the bootstrap flags'
./cse-build login concretize --environment gcc/core 2>&1 | tee "$logs/core.log"
"$CSE_PYTHON" "$repair" core
stage 'Complete all eight locks and verify the full closure'
./cse-build login concretize 2>&1 | tee "$logs/concretize.log"
./cse-build login verify 2>&1 | tee "$logs/verify.log"
"$CSE_PYTHON" "$repair" all
"$CSE_PYTHON" "$check" finish | tee "$logs/summary.txt"
"$CSE_PYTHON" "$pilot/scripts/compare-trial-workspaces.py" "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" > "$logs/changes.json"
sha256sum environments/*/*/spack.lock > "$logs/locks.sha256"
sha256sum -c "$logs/locks.sha256" "$run"/{old,refresh-session,refresh-workspace,seed-workspace}.sha256
export BB_SEED_RECORD="$inputs/bootstrap.json"
"$CSE_PYTHON" "$helper" finish "$logs/provenance.json" | tee "$logs/external-delta.json"
echo "$TRIAL_RELEASE | $CATALOG_RELEASE | 8/8 verified. Review $logs before source intake. No packages installed."
