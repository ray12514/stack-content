#!/usr/bin/env bash
# Source only inside the guarded runbook subshell to retain site module functions.
set -eo pipefail
umask 077
stop() { printf 'STOP — %s\n' "$*" >&2; exit 1; }
run=${RAIDER_RUN:?}
content="$run/stack-content"
base=${WORK_ROOT:-$HOME/STACK_TESTING}
[[ ${WORKDIR:-} = /* && -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
  stop 'Use a fresh Raider Bash login with WORKDIR and no active Spack, Conda or virtual environment.'
previous=${RAIDER_SESSION:-}
if [[ -s $run/previous-session ]]; then
  saved=$(cat "$run/previous-session")
  [[ -z $previous || $previous == "$saved" ]] || stop 'This run is tied to a different session.'
  previous=$saved
fi
if [[ -z $previous ]]; then
  choices=()
  for f in "$base"/operator-sessions/raider/*/activate.sh; do
    if [[ -f $f && $f != */raider-trial-002/activate.sh ]]; then choices+=("$f"); fi
  done
  case ${#choices[@]} in
    0) read -r -p 'Full path to the prior Raider activate.sh (Enter to stop): ' previous </dev/tty ;;
    1) previous=${choices[0]} ;;
    *) PS3='Select the retained Raider trial number: '
       select previous in "${choices[@]}"; do
         [[ -n $previous ]] && break
       done </dev/tty ;;
  esac
fi
[[ $previous = /* && -r $previous && -f $previous && -O $previous && ! -L $previous ]] ||
  stop 'Check the retained operator session path and ownership.'
echo "Retained session $previous"
source "$previous"
umask 077
[[ $SYSTEM_NAME == raider && -n $TRIAL_RELEASE && $TRIAL_RELEASE != raider-trial-002 &&
   $CATALOG_RELEASE != raider-catalog-002 && $BUILD_WORKSPACE = /* && -d $BUILD_WORKSPACE &&
   $CSE_TRIAL_ROOT = /* && $STATIC_ROOT == "$CSE_TRIAL_ROOT/restricted/catalogs" &&
   $RAIDER_RUN == "$run" ]] || stop 'Review the saved Raider workspace and restricted roots.'
[[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
  stop 'A prepared environment is active in the saved session.'
paths="$PATH:${MODULEPATH:-}:${LD_LIBRARY_PATH:-}:${PKG_CONFIG_PATH:-}:${CPATH:-}:${LIBRARY_PATH:-}:${CMAKE_PREFIX_PATH:-}:${_LMFILES_:-}"
for root in "$BUILD_WORKSPACE" "${BUILD_RELEASE_ROOT:-}" "${PUBLISH_RELEASE_ROOT:-}"; do
  if [[ -n $root && $paths == *"$root/"* ]]; then stop 'A prior CSE path is active. Use clean site defaults.'; fi
done
if [[ :${LOADEDMODULES:-}: =~ :([Cc][Ss][Ee]([/:.-])|Serial:|MPI:) ]]; then stop 'Unload the previous CSE environment first.'; fi
export RAIDER_CI="${RAIDER_INSPECTOR:-$INSPECTOR/cluster-inspector}"
export STACK_COMPOSER="${RAIDER_COMPOSER:-$STACK_COMPOSER}"
[[ $RAIDER_CI = /* && -x $RAIDER_CI && $STACK_COMPOSER = /* && -r $STACK_COMPOSER ]] ||
  stop 'Missing preparation tool. See Tool recovery in the Raider runbook.'
for action in probe-system merge verify; do
  "$RAIDER_CI" "$action" --help >/dev/null 2>&1 || stop "Inspector needs review for $action."
done
py=
for candidate in "${RAIDER_PYTHON:-}" "${CSE_PYTHON:-}" "${COMPOSER:-}/.venv/bin/python" \
                 "${CSE_BOOTSTRAP_PYTHON:-}" "$(type -P python3.12 || :)" "$(type -P python3.11 || :)" "$(type -P python3 || :)"; do
  [[ $candidate = /* && -x $candidate && -f $candidate ]] || continue
  if "$candidate" -B -c 'import sys,yaml; sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1 &&
     "$candidate" -B "$STACK_COMPOSER" render-static --help >/dev/null 2>&1; then
    py=$candidate
    break
  fi
done
[[ -n $py ]] || stop 'No usable Python 3.9+ with PyYAML and Composer. See Tool recovery.'
echo "Preparation interpreter $py"
export RAIDER_SPACK=review
if [[ ${SPACK_COMMIT:-} == 3e19345b6e12f5ff1b874f4059622fc6a1fd804a ]] &&
   declare -F verify_spack_tool_root >/dev/null && verify_spack_tool_root &&
   [[ -d $SPACK_USER_STATE_ROOT/bootstrap ]]; then export RAIDER_SPACK=pin-checked; fi
if [[ ! -e $run/previous-session ]]; then ( set -C; printf '%s\n' "$previous" > "$run/previous-session" ); fi
"$py" -B "$content/systems/raider/prepare-catalog.py"
