#!/usr/bin/env bash
# Run as a child Bash. Never activate a saved session in the parent login.
if [[ ${BASH_SOURCE[0]} != "$0" ]]; then
  echo 'Run with bash, do not source this file.' >&2
  return 2
fi
set -eo pipefail
umask 077
stop() { echo "STOP — $*" >&2; exit 1; }
phase='checking the saved session'
trap 'echo "STOP — $phase failed at line $LINENO. Correct it and retry this step." >&2' ERR
: "${BB_RUN:?Start at Blueback step 1}" "${BB_NEW:?Start at Blueback step 1}"
[[ -z ${SPACK_ENV:-} && ${WORKDIR:-} = /* ]] || stop 'Use a fresh Blueback Bash login with WORKDIR.'
[[ -d $BB_RUN && ! -L $BB_RUN ]] || stop 'Check BB_RUN.'
content="$BB_RUN/stack-content"
check="$content/systems/blueback/check-restart.py"
mode=${1:-}
case "$mode" in
  baseline) old=${BB_OLD:?Select the previous session in step 1} ;;
  probe) old=$(cat "$BB_RUN/previous-session") ;;
  *) stop 'Choose baseline or probe.' ;;
esac
[[ $old = /* && -r $old ]] || stop 'Missing previous activate.sh. Repeat step 1.'
if [[ -e $BB_RUN/previous-session && $(cat "$BB_RUN/previous-session") != "$old" ]]; then
  stop 'This run belongs to another baseline. Use a fresh run directory.'
fi
[[ ! -e $BB_RUN/new-session ]] || stop 'New session exists. Use Reconnect.'
source "$old"
if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
umask 077
[[ $SYSTEM_NAME = blueback && $TRIAL_RELEASE != "$BB_NEW" && -r $BUILD_WORKSPACE/workspace-manifest.yaml ]] ||
  stop 'Select the previous Blueback release containing the workspace manifest.'
export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BASELINE_VALUES="${BB_VALUES:-$BUILD_VALUES}"
export CATALOG="${BB_CATALOG:-$BUILD_WORKSPACE/catalog}"
ci="$INSPECTOR/cluster-inspector"
[[ -x $ci && -x $CSE_PYTHON && -r $STACK_COMPOSER ]] ||
  stop 'Existing tools are incomplete. See Tool recovery.'
if [[ $mode = baseline ]]; then
  phase='checking Spack and Composer'
  verify_spack_tool_root || stop 'Spack checkout failed verification. Check the saved tool root and pin.'
  "$CSE_PYTHON" -c 'import yaml'
  "$CSE_PYTHON" "$STACK_COMPOSER" init-workspace --help >/dev/null
  phase='verifying retained inputs and eight locks'
  "$CSE_PYTHON" "$check" inspect | tee "$BB_RUN/baseline.txt"
  phase='checking process support'
  "$CSE_PYTHON" "$check" process-check
  if [[ ! -e $BB_RUN/previous-session ]]; then
    sha256sum "$BUILD_WORKSPACE"/environments/*/*/spack.lock > "$BB_RUN/old.sha256"
    sha256sum "$STACK_COMPOSER" "$ci" > "$BB_RUN/tools.sha256"
    printf '%s\n' "$BASELINE_VALUES" > "$BB_RUN/values-path"
    printf '%s\n' "$CATALOG" > "$BB_RUN/catalog-path"
    printf '%s\n' "$old" > "$BB_RUN/previous-session"
  fi
  [[ $(cat "$BB_RUN/catalog-path") = "$CATALOG" && $(cat "$BB_RUN/values-path") = "$BASELINE_VALUES" ]] || stop 'Catalog path changed. Review baseline.'
  sha256sum -c "$BB_RUN/old.sha256"
  sha256sum -c "$BB_RUN/tools.sha256"
  echo "Retained bootstrap: $SPACK_USER_STATE_ROOT/bootstrap"
  echo 'Possible recipe files (check admission before step 4):'
  find "$SPACK_USER_STATE_ROOT" -name repo.yaml -path '*/builtin/repo.yaml' -print
  echo 'Baseline verified. No packages installed. Continue with step 3.'
  exit 0
fi

phase='checking baseline before the live probe'
BASELINE_VALUES=$(cat "$BB_RUN/values-path")
CATALOG=$(cat "$BB_RUN/catalog-path")
sha256sum -c "$BB_RUN/tools.sha256"
sha256sum -c "$BB_RUN/old.sha256"
"$CSE_PYTHON" "$check" inspect >/dev/null
retained="$CATALOG/profile.yaml"
[[ -r $retained ]] || stop 'Missing profile.yaml. Locate the original catalog snapshot.'
"$ci" verify "$retained"
work=$(mktemp -d "$BB_RUN/probe.XXXXXX")
echo "Private comparison directory: $work"
phase='running Cluster Inspector probe-system'
"$ci" probe-system --system blueback --hints "$content/systems/blueback/inspector-hints.yaml" \
  --record "$work/transcript.yaml" --output "$work/system.frag.yaml"
phase='reusing the reviewed node facts'
# Reconstruct node fragments from the exact verified snapshot. Do not depend on
# the old scratch probe directory surviving or on a guessed list of node names.
"$CSE_PYTHON" - "$retained" "$work" <<'PY'
import sys
from pathlib import Path
import yaml
nodes = yaml.safe_load(Path(sys.argv[1]).read_text())["node_types"]
if not nodes:
    sys.exit("No retained node types. Review the catalog.")
for i, (name, facts) in enumerate(nodes.items()):
    if set(facts) - {"description", "role", "cpu", "gpu", "build_stage"}:
        sys.exit("Node fields require a compatible Inspector. Do not drop fields.")
    print("REUSED node facts (not probed):", name)
    path = Path(sys.argv[2]) / f"node-{i}.frag.yaml"
    path.write_text(yaml.safe_dump(dict(facts, name=name)))
PY
args=()
for f in "$work"/node-*.frag.yaml; do args+=(--node "$f"); done
phase='merging and verifying the observed profile'
"$ci" merge --system-fragment "$work/system.frag.yaml" "${args[@]}" --output "$work/profile.yaml"
"$ci" verify "$work/profile.yaml"
if grep -n 'cray-mpich-abi' "$work/profile.yaml"; then stop 'Review native MPI selection.'; fi
phase='comparing system facts'
rc=0
"$CSE_PYTHON" "$content/pilots/cse-pilot/scripts/compare-platform-profile.py" \
  "$retained" "$work/profile.yaml" > "$work/delta.json" || rc=$?
cat "$work/delta.json"
(( rc <= 1 )) || stop 'Profile comparison failed.'
"$CSE_PYTHON" - "$retained" "$work/profile.yaml" <<'PY'
import sys, yaml
from pathlib import Path
a, b = [yaml.safe_load(Path(p).read_text()) for p in sys.argv[1:]]
for key in ("compiler_providers", "mpi_providers", "system_externals"):
    old, new = a.get(key) or [], b.get(key) or []
    if not old:
        print(key, "no retained entries to compare")
        continue
    missing = sum(row not in new for row in old)
    added = sum(row not in old for row in new)
    print(f"{key}: {len(old)-missing}/{len(old)} retained entries identical, "
          f"{missing} missing or changed, {added} new or changed")
PY
echo "Review $work/delta.json and the selected module chains. Node hardware was not re-probed."
if (( rc == 1 )); then
  echo 'REVIEW — check affected inputs before step 4. Additions alone do not require a new catalog.'
  exit 1
fi
echo 'System comparison matched. Continue with the module checks.'
