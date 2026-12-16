#!/usr/bin/env bash
# Sourced by the isolated, guarded runbook block. Do not source in the login shell.
set -Eeo pipefail
umask 077
phase="Check Step 1"
trap 'echo "HOLD — $phase stopped at line $LINENO. Keep the existing evidence."' ERR
stage() { phase=$1; echo "=== $phase ==="; }
fail() { echo "HOLD — $*" >&2; exit 1; }
run=${FRAN_RUN:?}
driver="$run/solve-${FRAN_PIN:?}"
pilot="$driver/pilots/cse-pilot"
helper="$driver/systems/fran/solve.py"
[[ -s $run/catalog.json && -s $run/previous-session && -d $run/catalog.running &&
   ! -L $run/catalog.json && -z ${SPACK_ENV:-} ]] || fail 'Check the completed catalog step.'
# This requires the existing receipt. start.sh rechecks it and does not probe.
source "$driver/systems/fran/start.sh"
[[ $FRAN_SPACK == pin-checked && -n $CSE_GROUP ]] || fail 'Review the saved Spack pin, solver bootstrap and group.'
export BASELINE_WORKSPACE="$BUILD_WORKSPACE"
export FRAN_SOLVE_CATALOG=fran-catalog-002
stage 'Compare the actual GCC and CCE edges in the retained locks'
"$py" -B "$helper" preflight
for family in gcc cce; do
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
  echo 'Review also covers the displayed Cray MPICH, fabric and PMI selections. Historical gaps remain recorded.'
  read -r -p 'If these are your approved Fran compilers, type REVIEWED to continue: ' consent </dev/tty
  [[ $consent == REVIEWED ]] || fail 'Stopped before creating the new session.'
fi
stage 'Verify local Spack recipes and create or reopen the isolated trial session'
export BB_BUILTIN="${FRAN_BUILTIN:-}"
"$py" -B "$helper" session
session="$WORK_ROOT/operator-sessions/fran/fran-trial-002/activate.sh"
source "$session"
[[ $TRIAL_RELEASE == fran-trial-002 && $CATALOG_RELEASE == "$FRAN_SOLVE_CATALOG" &&
   $BUILD_WORKSPACE == "$CSE_TRIAL_ROOT/restricted/workspaces/fran/initial-conversion-trials/$TRIAL_RELEASE" &&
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
export BB_DRIVER_COMMIT="$FRAN_PIN"
BUILD_VALUES="$logs/generated.yaml" "$py" -B "$pilot/scripts/create-build-values.py"
"$py" -B "$helper" values "$logs/generated.yaml"
stage 'Render or verify the separate Fran workspace'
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
if [[ -n ${FRAN_REVIEW_PIN:-} ]]; then
  review="$run/solve-$FRAN_REVIEW_PIN"
  [[ -s $run/trial-session.json && -s $run/render-verification.json && -f $stamp &&
     $(git -C "$review" rev-parse HEAD) == "$FRAN_REVIEW_PIN" ]] || fail 'Check the original Fran render and review revision.'
  git -C "$driver" diff --quiet "$FRAN_PIN" "$FRAN_REVIEW_PIN" -- pilots/cse-pilot/blueprint.yaml \
    pilots/cse-pilot/templates pilots/cse-pilot/scripts systems/fran/prepare-catalog.py ||
    fail 'Review code must preserve original render inputs.'
  helper="$review/systems/fran/solve.py"
fi
stage 'Verify original render and reconcile Fran site overlays'
"$py" -B "$helper" workspace
"$py" -B scripts/verify-lockfiles.py --workspace-only
grep -Fx 'CLOSURE_HARDENING = True' scripts/verify-lockfiles.py
./cse-build login overlay status
./cse-build login status
if [[ ! -e $run/verified-locks.json ]]; then
  stage 'Solve GCC Core and check the seed and hardening first'
  ./cse-build login concretize --environment gcc/core 2>&1 | tee "$logs/core.log"
  "$py" -B "$helper" core
  stage 'Concretize missing lanes and verify all eight'
  ./cse-build login concretize 2>&1 | tee "$logs/concretize.log"
  stage 'Reconcile owned shared outputs with writers stopped'
  ./cse-build login permissions 2>&1 | tee "$logs/permissions.log"
  ./cse-build login verify 2>&1 | tee "$logs/verify.log"
  "$py" -B "$pilot/scripts/compare-trial-workspaces.py" "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" > "$logs/changes.json"
  sha256sum environments/*/*/spack.lock > "$logs/locks.sha256"
  sha256sum -c "$logs/locks.sha256" "$stamp"
  cp "$run/render-verification.json" "$run/overlay-review/overlays.json" "$logs/"
  "$py" -B "$helper" finish "$logs"
else
  stage 'Recheck saved locks without another solve'
  ./cse-build login verify 2>&1 | tee "$logs/verify.log"
fi
stage 'Verify Fran evidence before source intake'
"$py" -B "$helper" intake "$logs"
echo "fran-trial-002 | fran-catalog-002 | 8/8 verified. Starting login fetch only."
stage 'Fetch all locked sources into the shared source cache'
./cse-build login fetch 2>&1 | tee "$logs/fetch.log"
"$py" -B "$helper" fetched "$logs"
echo "SUMMARY fran-trial-002 locks=8/8 fetch_receipts=8/8 installed=no"
