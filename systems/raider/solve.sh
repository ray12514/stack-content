#!/usr/bin/env bash
# Sourced by the isolated, guarded runbook block. Do not source in the login shell.
set -Eeo pipefail
umask 077
phase="Check Step 1"
trap 'echo "HOLD — $phase stopped at line $LINENO. Keep the existing evidence."' ERR
stage() { phase=$1; echo "=== $phase ==="; }
fail() { echo "HOLD — $*" >&2; exit 1; }
run=${RAIDER_RUN:?}
driver="$run/solve-${RAIDER_PIN:?}"
pilot="$driver/pilots/cse-pilot"
helper="$driver/systems/raider/solve.py"
[[ -s $run/catalog.json && -s $run/previous-session && -d $run/catalog.running &&
   ! -L $run/catalog.json && -z ${SPACK_ENV:-} ]] || fail 'Check the completed catalog step.'
# This requires the existing receipt. start.sh rechecks it and does not probe.
source "$driver/systems/raider/start.sh"
[[ $RAIDER_SPACK == pin-checked && -n $CSE_GROUP ]] || fail 'Review the saved Spack pin, solver bootstrap and group.'
export BASELINE_WORKSPACE="$BUILD_WORKSPACE"
export RAIDER_SOLVE_CATALOG=raider-catalog-002
if [[ ${RAIDER_AOCC_RECOVERY:-0} == 1 ]]; then
  stage 'Verify retained AOCC 4.1.0 and prepare the replacement catalog'
  correction="$driver/systems/raider/recover-aocc.py"
  (
    list=$("$py" -B "$correction" modules)
    while IFS= read -r item; do
      if [[ -n $item ]]; then module load "$item"; fi
    done <<< "$list"
    "$py" -B "$correction" render
  )
  export RAIDER_SOLVE_CATALOG=raider-catalog-003
  export RAIDER_RUN="$run/aocc-410"
  run=$RAIDER_RUN
fi
if [[ -n ${RAIDER_RESUME_PIN:-} ]]; then
  [[ $RAIDER_SOLVE_CATALOG == raider-catalog-003 && -f $run/workspace.sha256 &&
     ! -L $run/workspace.sha256 && -f $run/trial-session.json && -f $run/providers.json &&
     -f $run/recipe-selection.json ]] || fail 'Resume requires the original stamped AOCC render.'
  sha256sum -c "$run/workspace.sha256"
fi
stage 'Compare the actual GCC and AOCC edges in the retained locks'
"$py" -B "$helper" preflight
for family in gcc aocc; do
  (
    list=$("$py" -B "$helper" modules "$family")
    while IFS= read -r item; do
      if [[ -n $item ]]; then module load "$item"; fi
    done <<< "$list"
    "$py" -B "$helper" drivers "$family"
  )
done
if [[ ! -s $run/trial-session.json ]]; then
  echo 'Review the selected compiler paths and module chains above against the retained trial.'
  echo 'The old catalog lacks historical digests. Acceptance records a current review only.'
  read -r -p 'If these are your approved Raider compilers, type REVIEWED to continue: ' consent </dev/tty
  [[ $consent == REVIEWED ]] || fail 'Stopped before creating the new session.'
fi
stage 'Verify local Spack recipes and create or reopen the isolated trial session'
export BB_BUILTIN="${RAIDER_BUILTIN:-}"
"$py" -B "$helper" session
session="$WORK_ROOT/operator-sessions/raider/raider-trial-002/activate.sh"
source "$session"
[[ $TRIAL_RELEASE == raider-trial-002 && $CATALOG_RELEASE == "$RAIDER_SOLVE_CATALOG" &&
   $BUILD_WORKSPACE == "$CSE_TRIAL_ROOT/restricted/workspaces/raider/initial-conversion-trials/$TRIAL_RELEASE" &&
   $BUILD_WORKSPACE != "$BASELINE_WORKSPACE" && $CONTENT == "$driver" && $CSE_HARDENING_SCOPE == closure ]] ||
  fail 'Unexpected new session.'
verify_spack_tool_root || fail 'Spack tool identity changed.'
umask 0007
for d in "$BUILD_EVIDENCE" "$BUILD_RELEASE_ROOT" "$BUILDCACHE_ROOT" "$BUILD_EVIDENCE/inputs"; do
  [[ $d == "$CSE_TRIAL_ROOT/restricted/"* && ! -L $d ]] || fail "Review the restricted path $d"
  if [[ ! -e $d ]]; then install -d -m 2770 -g "$CSE_GROUP" "$d"; fi
  [[ -d $d && $(stat -c %G "$d") == "$CSE_GROUP" && $(stat -c %a "$d") == 2770 ]] ||
    fail "Check group and setgid permissions on $d"
done
stage 'Derive closure hardening from all eight retained locks'
logs=$(mktemp -d "$BUILD_EVIDENCE/solve.XXXXXX")
chmod 2770 "$logs"
echo "Evidence $logs"
values_pilot=$pilot
if [[ -n ${RAIDER_PERMISSION_PIN:-} ]]; then
  [[ -n ${RAIDER_RESUME_PIN:-} && -s $run/workspace.sha256 && -s $BUILD_VALUES && ! -L $BUILD_VALUES ]] ||
    fail 'Recheck requires the original stamped values.'
  recovery="${RAIDER_RUN%/aocc-410}/solve-$RAIDER_PERMISSION_PIN"
  values_pilot="$recovery/pilots/cse-pilot"
  for policy in hardening-policy.yaml openmpi-policy.yaml; do
    cmp "$pilot/$policy" "$values_pilot/$policy" || fail "Pinned $policy changed."
  done
  helper="$recovery/systems/raider/solve.py"
fi
BUILD_VALUES="$logs/generated.yaml" "$py" -B "$values_pilot/scripts/create-build-values.py"
"$py" -B "$helper" values "$logs/generated.yaml"
stage 'Render or verify the separate Raider workspace'
stamp="$run/workspace.sha256"
[[ ! -L $BUILD_WORKSPACE && ! -L $stamp ]] || fail 'Unexpected workspace or receipt link.'
if [[ ! -f $stamp ]]; then
  [[ ! -e $BUILD_WORKSPACE ]] || fail 'Workspace exists without a receipt. Preserve it.'
  "$py" -B "$STACK_COMPOSER" init-workspace --blueprint "$pilot" --catalog "$CATALOG" \
    --values "$BUILD_VALUES" --output "$BUILD_WORKSPACE"
  [[ -z $(find "$BUILD_WORKSPACE/environments" -name spack.lock -print -quit) ]] || fail 'Unexpected lock in first render.'
  ( umask 077; set -C; sha256sum "$BUILD_VALUES" "$BUILD_WORKSPACE/workspace-manifest.yaml" \
      "$run"/{catalog.json,providers.json,recipe-selection.json,trial-session.json} > "$stamp" )
fi
sha256sum -c "$stamp"
cd "$BUILD_WORKSPACE"
[[ -x ./cse-build && $(stat -c %G .) == "$CSE_GROUP" && $(stat -c %a .) == 2770 &&
   $(stat -c %a cse-build) == 770 ]] || fail 'Check rendered workspace permissions.'
if [[ -n ${RAIDER_RESUME_PIN:-} ]]; then
  stage 'Verify the saved workspace and any recorded permission transition'
  helper="${RAIDER_RUN%/aocc-410}/solve-${RAIDER_PERMISSION_PIN:-$RAIDER_RESUME_PIN}/systems/raider/solve.py"
fi
"$py" -B "$helper" workspace
"$py" -B scripts/verify-lockfiles.py --workspace-only
grep -Fx 'CLOSURE_HARDENING = True' scripts/verify-lockfiles.py
./cse-build login overlay status
./cse-build login status
stage 'Solve GCC Core and check the seed and hardening first'
./cse-build login concretize --environment gcc/core 2>&1 | tee "$logs/core.log"
"$py" -B "$helper" core
stage 'Concretize missing lanes and verify all eight'
./cse-build login concretize 2>&1 | tee "$logs/concretize.log"
./cse-build login verify 2>&1 | tee "$logs/verify.log"
"$py" -B "$pilot/scripts/compare-trial-workspaces.py" "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" > "$logs/changes.json"
sha256sum environments/*/*/spack.lock > "$logs/locks.sha256"
sha256sum -c "$logs/locks.sha256" "$stamp"
if [[ -n ${RAIDER_RESUME_PIN:-} ]]; then
  cp "$run/render-verification.json" "$logs/render-verification.json"
  if [[ -n ${RAIDER_PERMISSION_PIN:-} ]]; then
    cp "$run"/permission-{repair,verified}.json "$logs/"
  fi
fi
"$py" -B "$helper" finish "$logs"
echo "raider-trial-002 | $RAIDER_SOLVE_CATALOG | 8/8 verified. Review $logs before source intake. No packages installed."
