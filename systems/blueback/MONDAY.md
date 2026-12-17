# Blueback Trial 002 | Monday, December 14, 2026

**After 8/8 verification in the seed recovery workspace**, use [Trial 002 fetch and builder handoff](../../pilots/cse-pilot/TRIAL-002-HANDOFF.md). Enter `blueback` in Section 1 to check shared recipes and generate the builder email. The original activation alone points at the failed render.

| Release | ID | Used for |
|---|---|---|
| Hardened trial | `blueback-trial-002` | Operator session, workspace, installation, build cache and evidence |
| Platform catalog | `blueback-catalog-002` | Separate restricted static catalog and the new workspace snapshot |

**Finish with a new restricted workspace and eight verified locks.** Retain the existing release, installed prefixes, catalog, package corrections and local module work. This is a CPU trial. Do not refresh old controls, install packages or publish modules during this procedure.

| Surface | Core | Common | Serial | MPI |
|---|---|---|---|---|
| Built GCC | `gcc/core` | `gcc/common` | `gcc/serial` | `gcc/mpi-cray-mpich` |
| External CCE | `cce/core` | `cce/common` | `cce/serial` | `cce/mpi-cray-mpich` |

**Already diagnosed seven affected GCC bootstrap nodes?** [Run the GCC recovery block](#recover-gcc-bootstrap-flags).

**Missing hardening flags after solving?** [Run this read-only check](#diagnose-missing-hardening-flags) before resuming.

**Disconnected during concretization?** [Find the existing session](#find-the-existing-trial-002-session) or [check the saved results](#check-how-far-the-solve-got). The refresh stops at lock verification. It does not start package builds.

**On a different login node or unsure which host you used?** [Start a new tmux session here](#resume-from-a-different-login-node).

**Logged back in after the clean probe?** [Reconnect in tmux](#reconnect-in-tmux) and continue directly from the saved run.

**Already completed the clean Step 3 probe?** [Run the Trial 002 block](#refresh-the-catalog-and-concretize). It uses the saved comparison and runs through Step 6.

**Was old CSE or Miniforge active during the probe?** [Restart at Step 3 from a fresh login](#clean-login-rerun). Leave the accepted baseline in place.

**Step 3 stopped at `helper digest mismatch`?** [Retry just the corrected second block](#check-the-selected-providers). Keep the existing login, completed probe and saved workspace. No cleanup or separate pull is needed.

**Step 3 reported changes?** [Check the selected providers](#check-the-selected-providers) without repeating the probe.

**Stopped at `input_digests` or a missing `commit` in step 2?** [Start at retained input recovery](#retained-input-recovery).

**Already cloned and stopped at `import yaml`?** Go directly to [Python recovery](#python-recovery). Keep the checked-out commits.

**Start here in a fresh Blueback Bash login.** Keep the site login defaults and site `WORKDIR`. Leave Spack and operator sessions inactive. Start without Conda and use your existing Miniforge setup only if needed in [Python recovery B](#b-use-the-existing-miniforge-environment). Do not update the old checkouts. Each block restores the saved settings in a child shell. Run the blocks in order in the same terminal. Stop on an error. Keep site data, transcripts and logs on the restricted system.

**The date identifies the preparation directory only.** The launcher keeps your current `BB_RUN` and reuses the earlier dated directory after reconnecting if it holds the accepted baseline and no new preparation directory exists. Leave it in place. New runs default to `$HOME/STACK_TESTING/blueback-trial-002`. Previous trial and catalog IDs come from the retained inputs.

## 1. Find the previous Blueback workspace

No Git downloads, workspace creation or package installation here. The session helper may ensure private cache and tool-state directories exist. One saved session is selected automatically. If several appear, enter the number for the previous module trial. Check the printed paths.

```bash
export BB_NEW=blueback-trial-002
export BB_RELEASE=blueback-catalog-002
if [[ -z ${BB_RUN:-} && ! -e $HOME/STACK_TESTING/$BB_NEW &&
      -s $HOME/STACK_TESTING/blueback-closure-20261214/previous-session ]]; then
  BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
fi
export BB_RUN="${BB_RUN:-$HOME/STACK_TESTING/$BB_NEW}"
unset BB_OLD
bb_locate_previous() {
  local f chosen base="${WORK_ROOT:-$HOME/STACK_TESTING}"
  local -a candidates=()
  [[ ${WORKDIR:-} = /* && -z ${SPACK_ENV:-} ]] || {
    echo 'STOP — start a fresh Blueback Bash login with site WORKDIR and no active Spack environment.'
    return 1
  }
  if [[ -n ${BB_SESSION:-} ]]; then
    candidates=("$BB_SESSION")
  else
    for f in "$base"/operator-sessions/blueback/*/activate.sh; do
      [[ -r $f && $f != */"$BB_NEW"/activate.sh ]] && candidates+=("$f")
    done
  fi
  case ${#candidates[@]} in
    0) echo "STOP — no previous session under $base/operator-sessions/blueback. See Find a saved session below."; return 1 ;;
    1) chosen=${candidates[0]} ;;
    *) local PS3='Number of the previous Blueback module trial: '
       select chosen in "${candidates[@]}"; do
         [[ -n $chosen ]] && break
         echo 'Enter a listed number.'
       done </dev/tty ;;
  esac
  [[ $chosen = /* && -r $chosen ]] || { echo 'STOP — check the selected activate.sh path.'; return 1; }
  export BB_OLD="$chosen"
  echo "Previous session: $BB_OLD"
}
bb_locate_previous && (
  set -eo pipefail
  source "$BB_OLD"
  [[ $SYSTEM_NAME = blueback && $TRIAL_RELEASE != "$BB_NEW" && -r $BUILD_WORKSPACE/workspace-manifest.yaml ]] ||
    { echo 'STOP — choose the old Blueback session with a saved workspace manifest.'; exit 1; }
  printf 'Previous release: %s\nOld workspace: %s\nCatalog snapshot: %s\n' \
    "$TRIAL_RELEASE" "$BUILD_WORKSPACE" "$BUILD_WORKSPACE/catalog"
  printf 'Inspector: %s\nComposer: %s\nSpack: %s\n' "$INSPECTOR/cluster-inspector" "$STACK_COMPOSER" "$SPACK_ROOT"
  shopt -s nullglob
  locks=("$BUILD_WORKSPACE"/environments/*/*/spack.lock)
  echo "Previous locks found: ${#locks[@]}/8"
  [[ ${#locks[@]} = 8 ]] || { echo "STOP — see Missing or incomplete old lock in Recovery."; exit 1; }
  echo "Proposed trial $BB_NEW | catalog $BB_RELEASE"
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
  printf 'Saved Composer Python: %s\n' "$CSE_PYTHON"
  if ! "$CSE_PYTHON" -B -c 'import sys; print(sys.version); import yaml; print("PyYAML", yaml.__version__); sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo 'Python needs review. See Python recovery A and B before step 2.'
    exit 1
  fi
  echo 'Inventory only. Confirm the old paths before step 2.'
)
```

**Expected** — your previous release, tool paths and 8/8 previous locks. An incomplete installation is fine. Stop for a wrong release or missing locks. Confirm that the existing tools match the approved records. Missing tool stamps warrant checking the old receipts before deciding to rebuild.

### Find a saved session

Skip this if step 1 found the right session. For a nonstandard location, set `BB_SESSION` to the absolute path of the approved previous `activate.sh` and repeat step 1. Use the existing operator directory or your prior session records. Never guess the release or source an unfamiliar script. Run `unset BB_SESSION` to return to discovery.

## 2. Get the reviewed sources and verify the old workspace

Use approved Git intake access. This creates separate source checkouts under `BB_RUN` and reuses them on retry. The Inspector and Composer clones are recovery sources. The commands run the existing tools. No packages or tools are installed. Keep [planning guidance](https://github.com/ray12514/stack-planning/blob/ccfa3ab4934ae0a1ab259036683f31ff31aa271b/docs/runbook.md) in a signed-in browser. Do not clone the private repo or enter credentials here.

The three pins are filled in. Content may have one additional commit updating this runbook alone. For a recorded December 14 checkout that stopped at `input_digests` or a missing `commit`, use [retained input recovery](#retained-input-recovery) instead of repeating this block.

```bash
(
  set -eo pipefail
  umask 077
  : "${BB_OLD:?Complete step 1 first}" "${BB_RUN:?Complete step 1 first}"
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false
  names=(stack-content stack-composer cluster-inspector)
  branches=(codex/cse-trial-closure-restart codex/recovery-hardening codex/simplified-render-plan)
  pins=(7212e81baba876ab48bf92bb178755d9cf13ece6 aa8e4ee20ed23f8dcc0a0bd62734c39d15e6c195 244810616d3725321a672bd0376422b54d8c4242)
  mkdir -p "$(dirname "$BB_RUN")"
  if [[ ! -e $BB_RUN ]]; then mkdir "$BB_RUN"; fi
  [[ -d $BB_RUN && -O $BB_RUN && ! -L $BB_RUN && ! -e $BB_RUN/new-session ]] ||
    { echo 'STOP — check run directory or see Reconnect.'; exit 1; }
  record=$(mktemp "$BB_RUN/sources.XXXXXX")
  for i in "${!names[@]}"; do
    dir="$BB_RUN/${names[i]}"
    url="https://github.com/ray12514/${names[i]}.git"
    if [[ ! -e $dir ]]; then
      git -c credential.helper= clone --single-branch --branch "${branches[i]}" "$url" "$dir"
    fi
    [[ -d $dir/.git && ! -L $dir && $(git -C "$dir" remote get-url origin) = "$url" ]] ||
      { echo "STOP — unexpected checkout $dir. See Recovery."; exit 1; }
    head=$(git -C "$dir" rev-parse HEAD)
    pin=${pins[i]}
    if [[ $i = 0 && -s $BB_RUN/sources.txt ]]; then
      case "$head" in
        044039888d3579d1b7e9a6eed5e89f9979db2a1b|cf188fbc837b0b791d348246d8b919f8811c54c6|ab862d95995f2cac97e3b97d7871ba4031aadcc9|c73717b2c18ee9325e2d504223fdf8d7d6f44114|6e91212c96ac21d4aecd3b25420e45fdf99d1b9d|10c3edc215c30e80886f8b9f07851f4f1e6d8028|a7460b919399654086e84b1158907d90a2224264|215fc922894cbc03a03d6a9b98d123276f7b72b2|1992976617ea8af23518fb36458a7734da007e57|de5c573f28090e5dc74fbc09207d9ad2f75cd74a) pin="$head" ;;
      esac
    fi
    if [[ $i = 0 && -f $BB_RUN/sources.txt ]]; then
      case "$head" in
        20733b49efed1dad002995951e8da1daf01bd2f3|8c87e9e97ec03de3fe19d913cd76f83fdf76edd9|fdd7b12d47c8df97e5035b82d6f7812674838c5c|5f2caf788289f8330f9580f1bb52bfa7e0e55c52|41c64ecdbc6007799bf0b7d129ac6da5ca22724c)
          echo "Earlier checkout. Use Retained input recovery below."
          exit 1 ;;
      esac
    fi
    if [[ $head != "$pin" ]]; then
      [[ $i = 0 && $(git -C "$dir" rev-parse HEAD^) = "$pin" &&
         $(git -C "$dir" diff --name-only "$pin" HEAD) = systems/blueback/MONDAY.md ]] ||
        { echo "STOP — unexpected revision $head in $dir. See Recovery."; exit 1; }
    fi
    dirty=$(git -C "$dir" status --porcelain)
    [[ -z $dirty ]] || { echo "STOP — local changes in $dir. See Recovery."; exit 1; }
    printf '%s %s\n' "${names[i]}" "$head" | tee -a "$record"
  done
  if [[ -e $BB_RUN/sources.txt ]]; then
    cmp "$record" "$BB_RUN/sources.txt" || { echo 'STOP — source record changed.'; exit 1; }
    rm "$record"
  else
    mv "$record" "$BB_RUN/sources.txt"
  fi
  echo 'All three source checkouts verified'
  bash "$BB_RUN/stack-content/systems/blueback/restart.sh" baseline
)
```

**Expected** — `All three source checkouts verified`, then `Baseline verified`. This checks the catalog digest, recorded values, eight locks, Spack and child process support. A baseline failure leaves the previous workspace in place. For `import yaml` failures use [Python recovery](#python-recovery). For `input_digests` or a missing `commit` see [retained input recovery](#retained-input-recovery). For other failures, fix the reported issue and repeat this block.

Confirm the saved tool commits in the session status against the approved local versions. Check the bootstrap path against the retained admission record. The printed builtin file locations are candidates only. Use the approved **directory containing `repo.yaml` and `packages/`**, possibly outside this search. Confirm its Git checkout is clean and admitted. The values helper enforces the Spack Packages origin and commit `d4f7c711a6a42f1c4d551c8fd10fce9a11340a81`. Keep Spack 1.2.2. Never reclone Spack, replace the recipe pin or bootstrap a missing solver during a build.

### Retained input recovery

**Stopped at missing field `'commit'` while reviewing the locks? Run the first block below again from this updated page.** It recognizes both previous recovery revisions. No separate pull or checkout is needed. If you are still logged in, skip steps 1 and 2.

The earlier [values writer](https://github.com/ray12514/stack-content/blob/a916e8b35ad54dd48fefc3b1d71d07c3920fdb97/pilots/cse-pilot/scripts/create-build-values.py) recorded the Spack Packages origin and tag. The [September 19 change](https://github.com/ray12514/stack-content/commit/c0ebb0e7c818ca0a5653bcef4959b05105c36ad9) added the recipe commit. If the reviewed previous values contain only the expected origin and `v2026.06.0`, expect **RECIPE TAG ONLY** and `package_repo.commit: null`. Leave the old record as it is. The tag identifies the intended release. It cannot establish the previous checkout's exact commit. Step 4 still requires the clean admitted local Spack Packages checkout at `d4f7c711a6a42f1c4d551c8fd10fce9a11340a81`.

**For the earlier `input_digests` failure, use the same block.** After reconnecting, repeat step 1 first. Stay in the login shell with the previous trial selected. Keep the existing Miniforge selection and all three checkouts. Do not rerun the Python recovery if the import already passed.

This block updates only the clean candidate Content checkout if necessary. It preserves the prior source record, checks the manifest type and tries the normal baseline again. It never edits the old workspace, solves locks or installs anything. Use the approved Git intake connection for the first run. Keep using this GitHub page for the instructions.

- **PRESENT** means the original digests are checked. A mismatch or incomplete digest is a stop. Recover the exact approved inputs or original manifest. Never remove a digest field to take the older path.
- **LEGACY** means the manifest lacks that field. The checker compares the retained catalog with the original static catalog, looks for matching retained build values and checks all eight lock structures. Read the paths, selected compilers, MPI, target and lock hashes. Compare them with the approved previous trial records. Two identical files alone cannot prove historical approval.
- Type **REVIEWED** only if the displayed reference is the approved previous trial and your process allows a current review. Enter alone cancels. This records the review in the private run directory as `reviewed-baseline.json`. Original input digests remain unavailable. If the evidence is insufficient, stop and use the recovery table below.

```bash
(
  set -eo pipefail
  umask 077
  : "${BB_RUN:?Repeat step 1}" "${BB_OLD:?Repeat step 1}" "${BB_NEW:?Repeat step 1}"
  stop_bb() { echo "STOP — $*" >&2; exit 1; }
  [[ -z ${SPACK_ENV:-} && ! -e $BB_RUN/new-session && ! -e $BB_RUN/previous-session ]] ||
    stop_bb 'Use the failed baseline run only. For an accepted baseline see Reconnect.'
  dir="$BB_RUN/stack-content"
  record="$BB_RUN/sources.txt"
  branch=codex/cse-trial-closure-restart
  pin=7212e81baba876ab48bf92bb178755d9cf13ece6
  url=https://github.com/ray12514/stack-content.git
  [[ -s $record && ! -L $record && ! -L $dir && -d $dir/.git &&
     $(git -C "$dir" remote get-url origin) = "$url" &&
     $(git -C "$dir" symbolic-ref --short HEAD) = "$branch" ]] ||
    stop_bb 'Check the three verified source directories and sources.txt.'
  dirty=$(git -C "$dir" status --porcelain)
  [[ -z $dirty ]] || stop_bb 'Preserve local changes and review the candidate checkout.'
  head=$(git -C "$dir" rev-parse HEAD)
  saved=$(awk '$1=="stack-content" {print $2}' "$record")
  case "$saved" in
    044039888d3579d1b7e9a6eed5e89f9979db2a1b|cf188fbc837b0b791d348246d8b919f8811c54c6|ab862d95995f2cac97e3b97d7871ba4031aadcc9|c73717b2c18ee9325e2d504223fdf8d7d6f44114|6e91212c96ac21d4aecd3b25420e45fdf99d1b9d|10c3edc215c30e80886f8b9f07851f4f1e6d8028|1992976617ea8af23518fb36458a7734da007e57|de5c573f28090e5dc74fbc09207d9ad2f75cd74a|a7460b919399654086e84b1158907d90a2224264|215fc922894cbc03a03d6a9b98d123276f7b72b2|20733b49efed1dad002995951e8da1daf01bd2f3|8c87e9e97ec03de3fe19d913cd76f83fdf76edd9|fdd7b12d47c8df97e5035b82d6f7812674838c5c|5f2caf788289f8330f9580f1bb52bfa7e0e55c52|41c64ecdbc6007799bf0b7d129ac6da5ca22724c)
      [[ $head = "$saved" || $head = "$pin" ]] || stop_bb 'Content differs from the recorded commit.'
      if [[ $head != "$pin" ]]; then
        export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false
        git -C "$dir" -c credential.helper= fetch --no-tags "$url" "refs/heads/$branch"
        git -C "$dir" merge-base --is-ancestor "$pin" FETCH_HEAD
        git -C "$dir" merge-base --is-ancestor "$head" "$pin"
        git -C "$dir" merge --ff-only "$pin"
      fi
      [[ $(git -C "$dir" rev-parse HEAD) = "$pin" ]] || stop_bb 'Unexpected update result.'
      if [[ ! -e $BB_RUN/sources.before-$saved.txt ]]; then
        cp "$record" "$BB_RUN/sources.before-$saved.txt"
      fi
      if [[ ! -e $BB_RUN/sources.before-review.txt ]]; then
        cp "$record" "$BB_RUN/sources.before-review.txt"
      fi
      tmp=$(mktemp "$BB_RUN/review-sources.XXXXXX")
      awk -v id="$pin" '$1=="stack-content" {$2=id} {print}' "$record" > "$tmp"
      mv "$tmp" "$record"
      ;;
    *)
      [[ $saved = "$head" ]] || stop_bb 'Content differs from the source record.'
      if [[ $head != "$pin" ]]; then
        [[ $(git -C "$dir" rev-parse HEAD^) = "$pin" &&
           $(git -C "$dir" diff --name-only "$pin" HEAD) = systems/blueback/MONDAY.md ]] ||
          stop_bb 'Unrecognized candidate commit.'
      fi ;;
  esac
  (
    source "$BB_OLD"
    if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
    umask 077
    [[ $SYSTEM_NAME = blueback && $TRIAL_RELEASE != "$BB_NEW" ]] || stop_bb 'Wrong baseline session.'
    export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BASELINE_VALUES="${BB_VALUES:-$BUILD_VALUES}"
    export CATALOG="${BB_CATALOG:-$BUILD_WORKSPACE/catalog}"
    "$CSE_PYTHON" "$dir/systems/blueback/check-restart.py" review-legacy
  )
  bash "$dir/systems/blueback/restart.sh" baseline
)
```

**Continue to [step 3](#3-check-live-system-facts-and-modules) only after `Baseline verified`.** A clean restart uses the same receipt and rechecks the catalog, manifest, selected values and eight lock hashes. The candidate workspace still needs its own original input digests.

| If the check stops | Next action |
|---|---|
| Missing `spack.commit` | This refers to Spack itself. Confirm the original trial selection and recover the matching approved values. Never substitute the recipe commit here. |
| Unexpected `package_repo.git`, `package_repo.tag` or `package_repo.commit` | Check the retained values against the original recipe admission record. Stop for a different origin, a different tag, a blank or conflicting commit, or a missing commit on a closure build. Never backfill a guessed hash. |
| Separate catalog missing | Locate the independently retained static catalog for the exact catalog release. Use the optional block below to supply its directory. |
| Catalog copies differ | Inspect the two copies against approved records. Restore an exact reviewed archive separately. Avoid overwriting the snapshot or probing a replacement into the old catalog. |
| Missing or conflicting build values | Inspect the printed candidates. Check the original operator session's `blueback-update.*` directories and the previous release evidence for `recorded-build-values.yaml`. Select an approved matching copy below. Do not copy a file just to create a match. |
| No corroborating record, wrong system or missing lock | Stop. Recover the previous evidence or create a separately reviewed reference under the original policy. Leave the old installation intact. |
| Error after review, before `Baseline verified` | If the receipt is saved and the inputs are unchanged, use [the baseline retry](#c-retry-the-baseline). A changed receipt or input requires review. |

**Optional, only for separately recovered evidence.** Paste absolute paths when prompted. Enter skips a field. Rerun the recovery block above. These paths are used for comparison only.

```bash
read -r -p 'Approved static catalog directory, or Enter: ' BB_VERIFIED_CATALOG </dev/tty
read -r -p 'Approved retained values file, or Enter: ' BB_VERIFIED_VALUES </dev/tty
export BB_VERIFIED_CATALOG BB_VERIFIED_VALUES
```

### Python recovery

**Already saw `All three source checkouts verified` and then `No module named 'yaml'`? Start here.** Stay in the same login. If you reconnected, repeat step 1 to restore the session variables, then return here. Leave the three checkouts in place. No Git pull, pip install or tool rebuild is needed to run these checks.

If step 1 caught this before the first download, use A and B, then run step 2 instead of C.

#### A. Check the saved interpreter

Copy the whole block. This prints the saved paths, the actual Python version and the PyYAML location. It also checks for interference from the login environment. Keep the output on Blueback.

```bash
(
  set -eo pipefail
  : "${BB_OLD:?Repeat step 1}" "${BB_RUN:?Repeat step 1}"
  source "$BB_OLD"
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
  printf 'Bootstrap Python: %s\nComposer Python: %s\n' "$CSE_BOOTSTRAP_PYTHON" "$CSE_PYTHON"
  for cmd in python3 python3.11 python3.12; do
    printf '%s on PATH: ' "$cmd"
    command -v "$cmd" || echo 'unavailable'
  done
  module list 2>&1
  [[ -x $CSE_PYTHON ]] || { echo 'STOP — saved interpreter unavailable. Continue to B to check Miniforge.'; exit 1; }
  "$CSE_PYTHON" -B -c 'import sys; print("Executable:",sys.executable); print("Version:",sys.version); print("Environment:",sys.prefix); print("Base:",sys.base_prefix)'
  check='import sys, yaml; print("PyYAML:", yaml.__version__, yaml.__file__); sys.exit(0 if sys.version_info >= (3, 9) else "Python 3.9+ required")'
  if "$CSE_PYTHON" -B -c "$check"; then
    echo 'PASS — confirm the approved Python and PyYAML paths, then run C.'
  elif "$CSE_PYTHON" -I -B -c "$check"; then
    echo 'STOP — isolated mode worked. Check login Python settings and the current directory for overrides.'
    exit 1
  else
    echo 'STOP — the saved interpreter cannot use PyYAML. Continue to B to check Miniforge.'
    exit 1
  fi
)
```

#### B. Use the existing Miniforge environment

**If A just failed, start here.** Use your usual Blueback procedure to access the approved Miniforge environment that supplies your preparation Python. Stay in the same Bash login. There is no standalone Python module to load in this procedure. Use an existing approved environment outside the trial being replaced. Do not activate a trial installation under review.

Copy this block once. It compares the saved interpreter with Miniforge, tests PyYAML and the existing Composer archive, and prints the selected paths. If the saved interpreter works, keep it. Otherwise, type `USE` only if the displayed Miniforge interpreter and PyYAML version are approved for this work. Enter alone cancels. The only change on confirmation is a private `reviewed-tools.sh` in the new run directory. The old session, Python environments, Spack and checkouts stay intact.

```bash
(
  set -eo pipefail
  : "${BB_RUN:?Repeat step 1}" "${BB_OLD:?Repeat step 1}" "${BB_NEW:?Repeat step 1}"
  prefix=${CONDA_PREFIX:-}
  from_path=$(type -P python || true)
  source "$BB_OLD"
  umask 077
  [[ $SYSTEM_NAME = blueback && $TRIAL_RELEASE != "$BB_NEW" ]] || { echo 'STOP — check previous session.'; exit 1; }
  file="$BB_RUN/reviewed-tools.sh"
  if [[ -r $file ]]; then source "$file"; fi
  printf 'Saved preparation Python: %s\nActive Conda prefix: %s\n' "$CSE_PYTHON" "${prefix:-unset}"
  if [[ -x $CSE_PYTHON ]] && "$CSE_PYTHON" -B -c 'import sys,yaml; print(sys.version, yaml.__version__, yaml.__file__); sys.exit(int(sys.version_info < (3,9)))' &&
     "$CSE_PYTHON" -B "$STACK_COMPOSER" init-workspace --help >/dev/null; then
    echo 'PASS — saved interpreter works. Keep it and continue to C if already cloned.'
    exit 0
  fi
  echo 'Saved interpreter failed. Checking Miniforge separately.'
  if [[ -z $prefix && $from_path = /*/bin/python ]]; then prefix=${from_path%/bin/python}; fi
  if [[ $prefix != /* || ! -d $prefix/conda-meta ]]; then
    read -r -p 'Absolute path of the approved existing Miniforge environment (Enter cancels): ' prefix </dev/tty
  fi
  [[ $prefix = /* && -d $prefix/conda-meta ]] || { echo 'STOP — no confirmed Conda environment.'; exit 1; }
  py="$prefix/bin/python"
  [[ -x $py && -r $STACK_COMPOSER ]] || { echo 'STOP — check Miniforge Python and the saved Composer archive.'; exit 1; }
  check='import sys, pathlib, yaml
p = pathlib.Path(sys.prefix).resolve()
y = pathlib.Path(yaml.__file__).resolve()
print("Python:", sys.executable, sys.version.split()[0])
print("PyYAML:", yaml.__version__, y)
if sys.version_info < (3, 9) or p != pathlib.Path(sys.argv[1]).resolve() or p not in y.parents:
    sys.exit("STOP — need Python 3.9+ and PyYAML from the selected environment.")'
  "$py" -I -B -c "$check" "$prefix"
  "$py" -B -c "$check" "$prefix"
  "$py" -B "$STACK_COMPOSER" init-workspace --help >/dev/null
  [[ ! -e $file && ! -L $file && ! -e $BB_RUN/new-session && ! -e $BB_RUN/previous-session ]] ||
    { echo 'STOP — existing override or accepted session. Preserve it and review the recorded tools.'; exit 1; }
  printf 'Proposed preparation Python: %s\nRun-only file: %s\n' "$py" "$file"
  read -r -p 'Type USE to save this approved interpreter for this run: ' answer </dev/tty
  [[ $answer = USE ]] || { echo 'Cancelled. No override saved.'; exit 1; }
  mkdir -p "$BB_RUN"
  [[ -O $BB_RUN && ! -L $BB_RUN ]] || { echo 'STOP — check run directory owner and path.'; exit 1; }
  ( set -C; printf 'export CSE_PYTHON=%q\n' "$py" > "$file" )
  echo 'Saved the run-only selection. Return to the clean login environment and run A again.'
)
```

Return to the site login environment using your usual Miniforge deactivation procedure. If you reconnect, repeat step 1. Run A again to verify that the absolute interpreter works without changing the login module inventory. If the checkouts were already verified, go to C. Otherwise run step 2. The saved selection is read by the baseline and probe and carried into the new session in step 4.

If Miniforge itself reports missing PyYAML or a different prefix, stop. Select the correct approved preparation environment and repeat B. The reviewed Composer project specifies PyYAML 6.0.3. Check any version difference against the approved tool record. Do not install into the retained environment. If no approved environment works, see [Tool recovery](#tool-recovery-and-live-profile-comparison). Rebuilding Composer uses pip and belongs in tool preparation.

#### C. Retry the baseline

After A passes, copy this block. This uses the previously verified local sources. If the checkouts have changed, return to step 2 for source verification instead.

```bash
(
  set -eo pipefail
  : "${BB_RUN:?Repeat step 1}" "${BB_OLD:?Repeat step 1}" "${BB_NEW:?Repeat step 1}"
  [[ -s $BB_RUN/sources.txt ]] || { echo 'STOP — complete step 2 source verification first.'; exit 1; }
  dir="$BB_RUN/stack-content"
  pin=$(awk '$1=="stack-content" {print $2}' "$BB_RUN/sources.txt")
  head=$(git -C "$dir" rev-parse HEAD)
  dirty=$(git -C "$dir" status --porcelain)
  [[ $pin = "$head" && -z $dirty ]] || { echo 'STOP — review changed checkout in step 2.'; exit 1; }
  bash "$dir/systems/blueback/restart.sh" baseline
)
```

Continue to step 3 only after `Baseline verified`. If another check fails, follow the reported step in [Recovery](#recovery).

## 3. Check live system facts and modules

### Clean login rerun

**Start here after the baseline passed.** Keep the old tmux session. You can leave it open and use another terminal, or detach with the default **Ctrl+B**, then **D**. Open a new SSH connection to Blueback and use a fresh Bash login outside tmux. Keep the site defaults. Leave the old CSE stack, Conda and Spack environments inactive. No repeat of steps 1 or 2, manual activation, Git pull or compute job is needed.

**First block** — copy the whole block below. It restores the run variables and uses the saved absolute preparation Python. If you originally chose a different run directory, set that same `BB_RUN` before pasting. Check the displayed module list, module roots and executable paths. Type **CLEAN** only if they reflect the intended site login. An unexpected path for OpenSSL or curl is a reason to stop. Do not purge the site programming environment or edit the retained catalog.

```bash
export BB_NEW=blueback-trial-002
export BB_RELEASE=blueback-catalog-002
if [[ -z ${BB_RUN:-} && ! -e $HOME/STACK_TESTING/$BB_NEW &&
      -s $HOME/STACK_TESTING/blueback-closure-20261214/previous-session ]]; then
  BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
fi
export BB_RUN="${BB_RUN:-$HOME/STACK_TESTING/$BB_NEW}"
(
  set -eo pipefail
  umask 077
  [[ -s $BB_RUN/previous-session && ! -e $BB_RUN/new-session ]] ||
    { echo 'STOP — check BB_RUN and the accepted pre-render session.'; exit 1; }
  for mark in scope-review.path clean-probe.path; do
    if [[ -f $BB_RUN/$mark ]]; then
      mv "$BB_RUN/$mark" "$(mktemp "$BB_RUN/prior-$mark.XXXXXX")"
    fi
  done
  echo 'Pending clean login check' > "$BB_RUN/clean-probe.path"
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    { echo 'STOP — use a fresh Bash login outside active Spack, Conda and virtual environments.'; exit 1; }
  source "$(cat "$BB_RUN/previous-session")"
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
  umask 077
  [[ $SYSTEM_NAME = blueback && $TRIAL_RELEASE != "$BB_NEW" ]] || exit 1
  [[ -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} && -z ${SPACK_ENV:-} ]] ||
    { echo 'STOP — check the saved session for an active environment.'; exit 1; }
  dir="$BB_RUN/stack-content"
  saved=$(awk '$1=="stack-content" {print $2}' "$BB_RUN/sources.txt")
  head=$(git -C "$dir" rev-parse HEAD)
  dirty=$(git -C "$dir" status --porcelain)
  [[ $head = "$saved" && -z $dirty ]] || { echo 'STOP — candidate checkout changed.'; exit 1; }
  sha256sum -c "$BB_RUN/tools.sha256"
  log=$(mktemp "$BB_RUN/login-check.XXXXXX")
  {
    echo "Previous release $TRIAL_RELEASE"
    echo "Inspector binary $INSPECTOR/cluster-inspector"
    if [[ -r $CSE_TOOL_STATE_ROOT/cluster-inspector.commit ]]; then
      printf 'Recorded Inspector revision: '; cat "$CSE_TOOL_STATE_ROOT/cluster-inspector.commit"
    fi
    module list 2>&1
    for tool in openssl curl gcc cc mpicc; do
      printf '%s: ' "$tool"
      type -P "$tool" || echo 'not currently on PATH'
    done
    printf 'Visible module roots:\n'
    printf '%s\n' "${MODULEPATH:-}" | tr ':' '\n'
  } | tee "$log"
  paths="${PATH:-}:${MODULEPATH:-}:${LD_LIBRARY_PATH:-}:${PKG_CONFIG_PATH:-}:${CPATH:-}:${LIBRARY_PATH:-}:${CMAKE_PREFIX_PATH:-}:${_LMFILES_:-}"
  for root in "$BUILD_WORKSPACE" "${BUILD_RELEASE_ROOT:-}" "${PUBLISH_RELEASE_ROOT:-}"; do
    if [[ -n $root && $paths = *"$root/"* ]]; then
      echo 'STOP — previous release paths are still active. Check login startup settings.'
      exit 1
    fi
  done
  if [[ :${LOADEDMODULES:-}: =~ :([Cc][Ss][Ee]([/:.-])|Serial:|MPI:) ]]; then
    echo 'STOP — a trial module is still active. Check the login module list.'
    exit 1
  fi
  read -r -p 'Site defaults only and expected OpenSSL/curl paths? Type CLEAN to probe: ' ok </dev/tty
  [[ $ok = CLEAN ]] || { echo 'Stopped before probing.'; exit 1; }
  "$CSE_PYTHON" -B -c 'import yaml'
  output=$(mktemp "$BB_RUN/clean-probe-log.XXXXXX")
  rc=0
  echo "Running system probe. Private log: $output"
  bash "$dir/systems/blueback/restart.sh" probe > "$output" 2>&1 || rc=$?
  probe=$(sed -n 's/^Private comparison directory: //p' "$output")
  if [[ $probe != "$BB_RUN"/probe.* || ! -s $probe/delta.json || ! -s $probe/profile.yaml ]] ||
     { [[ $rc != 0 ]] && ! grep -q '^REVIEW ' "$output"; }; then
    tail -20 "$output"
    echo "STOP — incomplete probe. See $output"
    exit 1
  fi
  cp "$log" "$probe/login-check.txt"
  printf '%s\n' "$probe" > "$BB_RUN/clean-probe.path"
  echo "Fresh probe complete: $probe"
  echo "Inventory differences are in $output. Run Check the selected providers next."
)
```

The previous probes and reports remain available. A completed rerun selects its own fresh directory for the next block. The probe checks system facts on the login node. The saved login, compute and APU node definitions are reused.

**Why other providers can appear.** The pinned Inspector checks [commands visible in the current environment](https://github.com/ray12514/cluster-inspector/blob/244810616d3725321a672bd0376422b54d8c4242/internal/probes/system_externals.go#L61-L85), [visible module trees and module hierarchies](https://github.com/ray12514/cluster-inspector/blob/244810616d3725321a672bd0376422b54d8c4242/internal/probes/modules.go#L52-L114) and [Cray PE products](https://github.com/ray12514/cluster-inspector/blob/244810616d3725321a672bd0376422b54d8c4242/internal/probes/cray.go). Availability alone does not make another group's compiler or MPI a trial dependency. Leave unrelated records in the private probe. To investigate origin, compare `login-check.txt` with `module_paths`, `modules`, `prefix` and `evidence` in that probe's `system.frag.yaml`. The retained binary can be older than the pinned recovery sources. Check its recorded revision before attributing a discovery change.

### Check the selected providers

**Second block** — run in the same login. If you saw `helper digest mismatch`, copy this entire corrected block once. The earlier block used the wrong helper revision. Leave the failed temporary file alone. This retry verifies the helper before running it. After a clean rerun this automatically uses the new probe. If no clean rerun was requested, pick the correct completed comparison when prompted. Never use a probe taken under the old CSE stack for this decision.

**Did Blueback keep the externals the old environments used?** Run the block below once. It reads the eight previous `spack.lock` files and compares the external installations with the clean Step 3 observation and visible directories. You do not need to select compilers, pick a new catalog or run Inspector again. The [Spack manifest and lock](https://spack.readthedocs.io/en/latest/environments.html) serve different purposes. An external offered through `spack.yaml` or an included `packages.yaml` might never have been used.

- **Locked externals** show the exact version, prefix and modules where recorded, followed by the environments that used each installation. Different Cray MPICH prefixes stay separate even at the same version.
- **Toolchain and Cray MPI runtime** show the built GCC, its seed, external CCE and both MPI selections. The saved build values and retained scopes cover required setup that may be absent from the locks. Cray MPICH can be a leaf in Spack, so we also check its PMI and libfabric runtime.
- **Miniforge** shows what the two old Core locks selected. If both report `26.9.4-1`, the approved version is already in the reference. Step 6 checks both new Core locks again.

The block retrieves a pinned helper through approved Git intake if needed. It leaves all checkouts, the old workspace and the catalog unchanged. Keep all output private.

```bash
(
  set -eo pipefail
  umask 077
  export BB_NEW=blueback-trial-002
  export BB_RELEASE=blueback-catalog-002
  if [[ -z ${BB_RUN:-} && ! -e $HOME/STACK_TESTING/$BB_NEW &&
        -s $HOME/STACK_TESTING/blueback-closure-20261214/previous-session ]]; then
    BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
  fi
  export BB_RUN="${BB_RUN:-$HOME/STACK_TESTING/$BB_NEW}"
  [[ -s $BB_RUN/previous-session ]] || { echo 'STOP — check the run directory and accepted baseline.'; exit 1; }
  source "$(cat "$BB_RUN/previous-session")"
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
  umask 077
  export PYTHONDONTWRITEBYTECODE=1 GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false
  dir="$BB_RUN/stack-content"
  saved=$(awk '$1=="stack-content" {print $2}' "$BB_RUN/sources.txt")
  head=$(git -C "$dir" rev-parse HEAD)
  dirty=$(git -C "$dir" status --porcelain)
  [[ $SYSTEM_NAME = blueback && $head = "$saved" && -z $dirty ]] ||
    { echo 'STOP — check the retained session and source record.'; exit 1; }
  sha256sum -c "$BB_RUN/old.sha256"
  sha256sum -c "$BB_RUN/tools.sha256"
  shopt -s nullglob
  probes=()
  for p in "$BB_RUN"/probe.*; do
    if [[ -s $p/delta.json && -s $p/profile.yaml ]]; then probes+=("$p"); fi
  done
  if [[ -s $BB_RUN/clean-probe.path ]]; then
    probe=$(cat "$BB_RUN/clean-probe.path")
    [[ $probe = "$BB_RUN"/probe.* && -s $probe/delta.json && -s $probe/login-check.txt ]] ||
      { echo "STOP — finish the clean Step 3 probe before reviewing."; exit 1; }
    probes=("$probe")
  fi
  case ${#probes[@]} in
    0) echo 'STOP — no complete comparison. Check BB_RUN and the original step 3 result.'; exit 1 ;;
    1) probe=${probes[0]} ;;
    *) PS3='Number of the completed Step 3 probe to review: '
       select probe in "${probes[@]}"; do
         [[ -n $probe ]] && break
       done </dev/tty ;;
  esac
  [[ -n ${probe:-} ]] || { echo 'No probe selected.'; exit 1; }
  echo "Reviewing $probe"
  "$INSPECTOR/cluster-inspector" verify "$probe/profile.yaml"
  id=7212e81baba876ab48bf92bb178755d9cf13ece6
  blob=76a91d6bdfe698fdc3e44579f7fe486ff89737b9
  helper="$BB_RUN/review-scope-$blob.py"
  if [[ ! -f $helper ]]; then
    if ! git -C "$dir" cat-file -e "$id^{commit}" 2>/dev/null; then
      git -C "$dir" -c credential.helper= fetch --no-tags \
        https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
    fi
    actual=$(git -C "$dir" rev-parse --verify "$id:systems/blueback/review-scope.py")
    [[ $actual = "$blob" ]] ||
      { echo "STOP — helper revision $id gives $actual, expected $blob. Check the published block."; exit 1; }
    tmp=$(mktemp "$BB_RUN/helper.XXXXXX")
    git -C "$dir" cat-file blob "$blob" > "$tmp"
    [[ $(git hash-object --no-filters "$tmp") = "$blob" ]] || { echo 'STOP — helper digest mismatch.'; exit 1; }
    mv "$tmp" "$helper"
  fi
  [[ ! -L $helper && $(git hash-object --no-filters "$helper") = "$blob" ]] ||
    { echo 'STOP — check the saved helper.'; exit 1; }
  echo "Verified review helper $blob"
  if [[ -f $BB_RUN/scope-review.path ]]; then
    mv "$BB_RUN/scope-review.path" "$(mktemp "$BB_RUN/prior-review.XXXXXX")"
  fi
  "$CSE_PYTHON" -B "$helper" "$probe"
)
```

**Read the first status heading.**

- **SELECTED RECORDS MATCH** — use [the Trial 002 block](#refresh-the-catalog-and-concretize) after the clean probe. It checks the previous module entrances and creates `blueback-catalog-002` separately.
- **HOLD** — check only the printed hold reasons and any rows marked **REVIEW**. A missing or changed selected entry, a prefix unavailable on the login node or an external the helper cannot map needs investigation. An unmapped external is not proof of removal. Compare its exact name, version, prefix and modules with the lane's retained lock and scope. Resolve module hierarchy issues in the recorded programming environment first. If a selected provider has actually changed, use [Recovery](#recovery) and review a new catalog revision. Preserve the old one.
- The node records were reused. No compute or APU probe is needed just to identify provider changes. Recheck a node class if hardware or node-specific paths are in doubt. This comparison cannot certify execution, MPI transport or a future dependency graph. Check new externals after concretization in step 6.

The private directory printed at the end contains `catalog-addendum.md` and `scope.json`. It records the scope, evidence hashes, retained matches, exceptions and unresolved items. Add your module-check outcome and any review decisions to the trial record. Step 4 copies the matching report into restricted evidence. It documents reuse of the older catalog for these specific environments. It makes no claim that every current system offering is represented.

### Find the existing Trial 002 session

**On Blueback 6, use this from a fresh Bash prompt outside tmux.** This checks the two [named tmux sockets](https://man.openbsd.org/tmux.1) used in this runbook, starting with the most recent restart. It only attaches to an existing session. It cannot create a new session, start a solve or install anything.

```bash
(
  printf 'Current host %s\n' "$HOSTNAME"
  [[ -z ${TMUX:-} ]] || { echo 'Already in tmux. Use a separate login for attachment.'; exit 1; }
  command -v tmux >/dev/null || { echo 'tmux unavailable here. Run Check how far the solve got below.'; exit 1; }
  for socket in blueback-trial-002-restart blueback-trial-002; do
    if tmux -L "$socket" has-session -t '=blueback-trial-002' 2>/dev/null; then
      printf 'Found %s on %s\n' "$socket" "$HOSTNAME"
      exec tmux -L "$socket" attach-session -t '=blueback-trial-002'
    fi
  done
  echo 'Neither named session is reachable here. Run Check how far the solve got below.'
)
```

If attached, leave any active command alone. With default bindings, press **Ctrl+B**, release, then **D** to detach. You can [check how far the solve got](#check-how-far-the-solve-got) from another login. The absence of a reachable socket on one host does not establish where the run stopped.

### Check how far the solve got

**Run from any Blueback Bash login that can see the same files.** This read-only check needs only Python 3 and the standard library. It does not activate an environment, start tmux, run Spack, change a lock or fetch anything. The refresh stops after solving and verifying. The install phase is separate.

```bash
(
  py=$(type -P python3 || type -P python3.11 || type -P python3.12) ||
    { echo 'No Python 3 available in this shell.'; exit 1; }
  "$py" -I -B -S - <<'PY'
import hashlib, json, os, socket, sys
from pathlib import Path

trial, catalog = "blueback-trial-002", "blueback-catalog-002"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def status():
    home = Path.home() / "STACK_TESTING"
    runs = [Path(os.environ["BB_RUN"])] if os.environ.get("BB_RUN") else [
        home / trial, home / "blueback-closure-20261214"]
    runs = [r for r in runs if (r / "previous-session").is_file() and not r.is_symlink()]
    if len(runs) != 1:
        sys.exit("HOLD — expected one saved run. Check shared HOME or the original BB_RUN.")
    run = runs[0]
    print("Current host", socket.gethostname(), "| Run", run)
    guard = run / "refresh.running"
    busy = guard.exists() or guard.is_symlink()
    print("Refresh guard", "PRESENT — do not restart" if busy else "absent")
    logs = [p for p in run.glob("catalog-run.*") if p.is_file() and not p.is_symlink()]
    if not logs:
        sys.exit("No refresh log visible here. Check the original run path.")
    log = max(logs, key=lambda p: p.stat().st_mtime_ns)
    lines = log.read_text(errors="replace").splitlines()
    print("Latest log", log)
    for prefix in ("Refresh host ", "=== ", "Concretized ", "STOP"):
        matches = [s for s in lines if s.startswith(prefix)]
        if matches:
            print(matches[0] if prefix == "STOP" else matches[-1])
    saved = run / "refresh-created"
    if not saved.is_file():
        sys.exit("No candidate workspace path recorded. Inspect the latest log.")
    ws = Path(saved.read_text().strip())
    retry = "GCC bootstrap recovery" in lines
    if retry:
        paths = [line[len("Recovery workspace "):] for line in lines if line.startswith("Recovery workspace ")]
        if not paths or Path(paths[-1]) != ws.parent / "seed-recovery" / trial:
            sys.exit("HOLD — recovery workspace not yet confirmed. Check the last stage and private log.")
        ws = Path(paths[-1])
        print("GCC recovery attempt. Resume only through the GCC recovery block.")
    if not ws.is_absolute() or ws.name != trial or not ws.is_dir() or ws.is_symlink():
        sys.exit("Candidate workspace unavailable. Check shared storage and the last stage.")
    print("Candidate", ws)
    records = {}
    uncertain = False
    for path in (ws / ".cse-build-recovery").glob("*/recovery.json"):
        record = json.loads(path.read_bytes())
        if record.get("action") != "concretize":
            continue
        key = record["environment"]
        if key not in records or record["created"] > records[key]["created"]:
            records[key] = record
    hashes = {}
    for compiler in ("gcc", "cce"):
        for lane in ("core", "common", "serial", "mpi-cray-mpich"):
            name = compiler + "/" + lane
            rel = "environments/" + name + "/spack.lock"
            lock = ws / rel
            state = "missing"
            if lock.is_file() and not lock.is_symlink():
                state = "empty"
                if lock.stat().st_size:
                    hashes[rel] = sha(lock)
                    state = "present"
            record = records.get(name, {})
            result = record.get("status", "no solve record")
            if result == "concretized" and record.get("lock_after_sha256") != hashes.get(rel):
                result = "record and lock differ"
            if record and result != "concretized":
                uncertain = True
            print("{:<22} {:<8} {}".format(name, state, result))
    print("Candidate locks present {}/8".format(len(hashes)))
    folders = [line[9:] for line in lines if line.startswith("Evidence ")]
    if not folders:
        sys.exit("No solve directory recorded for this attempt. Check the last stage above.")
    evidence = Path(folders[-1])
    if not evidence.is_absolute() or evidence.parent.name != trial or not evidence.name.startswith("solve.") or not evidence.is_dir():
        sys.exit("Check the recorded solve directory on shared storage.")
    print("Solve evidence", evidence)
    for filename in ("overlays.json", "core.log", "concretize.log", "verify.log", "summary.txt", "external-delta.json", "provenance.json"):
        path = evidence / filename
        if path.is_file():
            print("Reached", filename)
    banner = trial + " | " + catalog + " | 8/8 verified. Review " + folders[-1] + " before source intake. No packages installed."
    receipt = evidence / "provenance.json"
    if receipt.is_file():
        p = json.loads(receipt.read_bytes())
        if not (p.get("trial_release") == trial and p.get("catalog_release") == catalog
                and p.get("stage") == "verified-locks" and len(hashes) == 8 and p.get("locks") == hashes
                and p.get("refresh_sha256") == sha(run / "refresh.json")
                and p.get("workspace_manifest_sha256") == sha(ws / "workspace-manifest.yaml")):
            sys.exit("HOLD — saved provenance and current inputs or locks differ.")
        if retry and (p.get("workspace") != str(ws) or
                      p.get("bootstrap_record_sha256") != sha(evidence.parent / "seed-recovery/bootstrap.json")):
            sys.exit("HOLD — bootstrap retry evidence differs from the completed solve.")
        if p.get("overlays_sha256") and (p["overlays_sha256"] != sha(evidence / "overlays.json")
                or p.get("overlay_inventory_sha256") != sha(ws / "package-repos/overlay-inventory.json")):
            sys.exit("HOLD — overlay evidence differs from the recorded solve.")
        if banner in lines and not uncertain:
            print("VERIFIED — 8/8 current locks match the completed run. No package builds in this launcher.")
            if busy:
                print("Guard still present. Do not start another run.")
            return
        print("Matching provenance found. Check the missing final banner or conflicting solve record.")
    print("UNCONFIRMED — final verification is not established for this attempt.")
    if busy or uncertain:
        print("HOLD — inspect the guard and solve records before retrying.")
    print("Last log lines")
    for line in lines[-8:]:
        print(line[:320])

try:
    status()
except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
    sys.exit("HOLD — cannot read a complete run record: " + str(error))
PY
)
```

| Result | What to do |
| --- | --- |
| `VERIFIED — 8/8` | The last refresh recorded success and all eight lock hashes still match its provenance. Review the printed solve directory before source intake. Leave the locks in place. |
| `UNCONFIRMED` and fewer than eight present | Check the named environment, last stage and first stop message. `concretizing` records the last known state. It cannot prove a live process. |
| Eight present but `UNCONFIRMED` | Check `concretize.log`, then `verify.log` if present, and the last lines of the run log. Verification or provenance collection may have stopped. Preserve the files. |
| Guard present, interrupted record, conflicting evidence or any `HOLD` | Do not start a second solve or remove the guard. Check the recorded host and [named tmux sessions](#find-the-existing-trial-002-session). If uncertain, have site operations confirm whether any trial workers remain. |
| Incomplete, guard absent and no unresolved operation | For a GCC recovery attempt, use [the recovery block](#recover-gcc-bootstrap-flags) only. For the original attempt, after confirming the previous job ended and resolving any reported error, [resume in tmux](#resume-from-a-different-login-node) and repeat [the refresh block](#refresh-the-catalog-and-concretize). With unchanged inputs it retains completed locks and runs verification again. |

Keep raw logs, hostnames, paths and hashes on Blueback. The lock count, guard state, last stage and redacted error category are enough for a progress update.

### Diagnose missing hardening flags

**Use this block once after a missing-flags stop at line 200.** Use Bash on a Blueback login node with the same shared home. No pull, activation, module changes or rerun needed. This reads the saved trial, checks the two receipts and uses the saved preparation Python. It leaves the locks and run logs untouched. Use the original `BB_RUN` if you chose a custom directory.

The [driver](refresh.sh) calls [CSE Build](../../pilots/cse-pilot/templates/cse-build.j2) to solve missing environments. Its automatic verification runs after the loop, so the stop can leave eight locks and no separate `verify.log`. Check the existing `concretize.log` locally if needed. The trial has not run a package build. Hold source intake and keep the failed candidate intact.

```bash
(
  set -eo pipefail
  hold() { echo "HOLD — $*" >&2; exit 1; }
  if [[ -n ${BB_RUN:-} ]]; then
    runs=("$BB_RUN")
  else
    runs=()
    for dir in "$HOME"/STACK_TESTING/{blueback-trial-002,blueback-closure-20261214}; do
      if [[ -s $dir/refresh-created ]]; then runs+=("$dir"); fi
    done
  fi
  [[ ${#runs[@]} == 1 ]] || hold 'Expected one completed render. Check the original BB_RUN.'
  run=${runs[0]}
  [[ -d $run && -O $run && ! -L $run && ! -e $run/refresh.running && ! -L $run/refresh.running ]] ||
    hold 'Check run ownership and the refresh guard. Leave any active run alone.'
  sha256sum -c "$run/refresh-session.sha256" "$run/refresh-workspace.sha256" >/dev/null ||
    hold 'Saved inputs changed. Preserve the receipts.'
  session=$(cat "$run/new-session")
  py=$(sed -n 's/^export CSE_PYTHON=//p' "${session%/*}/provider-selections.sh")
  [[ $py == /* && -x $py && -f $py ]] || hold 'Saved preparation Python unavailable.'
  "$py" -B - "$run" <<'PY'
import json, shlex, sys
from collections import Counter, defaultdict
from pathlib import Path
try:
    import yaml
except ImportError:
    sys.exit("HOLD — restore the previously approved Miniforge environment for PyYAML. No install needed.")

def require(ok, reason):
    if not ok:
        sys.exit("HOLD — " + reason)

run = Path(sys.argv[1])
ws = Path((run / "refresh-created").read_text().strip())
require(ws.is_absolute() and ws.name == "blueback-trial-002" and ws.is_dir() and not ws.is_symlink(),
        "Check saved candidate path.")
paths = [Path(line[66:]) for line in (run / "refresh-workspace.sha256").read_text().splitlines()]
require(len(paths) == 2 and paths[1] == ws / "workspace-manifest.yaml", "Check render receipt.")
values = yaml.safe_load(paths[0].read_bytes())
policy = values["build"]["hardening"]
require(values["release"] == ws.name and values["system"]["name"] == "blueback"
        and policy["scope"] == "closure", "Unexpected trial or scope.")

def label(node):
    return node["name"] + "@" + str(node["version"])

def coordinate(entry):
    return (str(entry["version"]), entry["target"], label(entry["compiler"]))

def classify(entries, rules, actual, kind, raw, wanted):
    items = [raw] if isinstance(raw, str) else raw
    if wanted <= set(items) and not isinstance(raw, str):
        return
    if wanted <= {token for item in items for token in item.split()}:
        return "TOKEN_FORMAT"
    if actual not in entries:
        if any(e[:2] == actual[:2] for e in entries):
            return "PROVIDER_DRIFT"
        return "VERSION_OR_TARGET" if entries else "NEW_PACKAGE"
    v, target, provider = actual
    lang = {"cflags":"c=", "cxxflags":"cxx=", "fflags":"fortran=", "ldflags":""}[kind]
    when = "@=" + v + " target=" + target + " %" + lang + provider.replace("@","@=",1)
    for rule in rules:
        if rule.get("when") == when and rule["spec"].startswith(kind + "="):
            if wanted <= set(shlex.split(rule["spec"].split("=",1)[1])[0].split()):
                return "RULE_PRESENT"
    return "RULE_GAP"

stack = {"-fstack-protector-strong"}
compile_flags = stack | {"-D_FORTIFY_SOURCE=2"}
link = {"-Wl,-z,relro", "-Wl,-z,now"}
managed = values["shared"]["compiler"]
print("Planned seed", label(managed["build_with"]), "| managed", label(managed))
bootstrap, affected, gcc_providers = set(), set(), set()
issues = defaultdict(set)
counts = Counter()
for family, scope in [("gcc","shared"), ("cce","platform")]:
    inventory = policy["closure_packages"][family]
    file = ws / "configs/surfaces" / scope / "hardening.yaml"
    rendered = yaml.safe_load(file.read_bytes())["packages"]
    for lane in ("core","common","serial","mpi-cray-mpich"):
        env = family + "/" + lane
        path = ws / "environments" / env / "spack.lock"
        require(path.is_file() and not path.is_symlink(), "Missing or linked lock in " + env)
        lock = json.loads(path.read_bytes())
        nodes = lock["concrete_specs"]
        require(nodes and lock["roots"] and lock["_meta"]["lockfile-version"] in (6,7),
                "Unexpected lock in " + env)
        if env == "gcc/core":
            todo = [r["hash"] for r in lock["roots"] if r.get("group") == "compiler"]
            require(todo, "Missing GCC compiler group.")
            while todo:
                h = todo.pop()
                if h not in bootstrap:
                    bootstrap.add(h)
                    todo.extend(e["hash"] for e in nodes[h].get("dependencies", []))
        for h, node in nodes.items():
            name = node["name"]
            if node.get("external") or name == "miniforge3":
                continue
            compilers = {lang: label(nodes[e["hash"]]) for e in node.get("dependencies", [])
                         for lang in e["parameters"].get("virtuals", []) if lang in ("c","cxx","fortran")}
            if not compilers:
                continue
            expected = {}
            for lang, provider in compilers.items():
                if lang == "fortran":
                    if provider.split("@")[0] in ("gcc","oneapi","intel-oneapi-compilers"):
                        expected["fflags"] = (provider, stack)
                else:
                    expected[lang + "flags"] = (provider, compile_flags)
            expected["ldflags"] = (next(iter(compilers.values())), link)
            entries = {coordinate(e) for e in inventory.get(name, [])}
            rules = rendered.get(name, {}).get("require", [])
            for kind, (provider, wanted) in expected.items():
                actual = (str(node["version"]), node["arch"]["target"], provider)
                result = classify(entries, rules, actual, kind, node["parameters"].get(kind, []), wanted)
                if result:
                    if kind == "ldflags" and len(set(compilers.values())) > 1:
                        result = "MIXED_LINK"
                    if name == 'gcc' and h in bootstrap:
                        gcc_providers.add(provider)
                    affected.add(h)
                    issues[h, family, result, label(node), actual, tuple(sorted(entries))].add((lane,kind))
                    counts[result] += 1

for (h, family, result, pkg, actual, entries), hits in sorted(issues.items(), key=lambda kv: kv[0][1:4]):
    print(family, pkg, "compiler-tree" if h in bootstrap else "other", result,
          actual[2], actual[1], ",".join(sorted({kind for lane,kind in hits})),
          "lanes=" + str(len({lane for lane,kind in hits})))
    if actual not in entries:
        print("  Reference", ", ".join(" ".join(e) for e in entries) or "none")
print("SUMMARY locks=8 affected=%d gcc_tree=%d other=%d" %
      (len(affected), len(affected & bootstrap), len(affected - bootstrap)),
      "seed_plan=" + label(managed["build_with"]), "affected_gcc_built_with=" + (",".join(sorted(gcc_providers)) or "n/a"),
      " ".join("%s=%d" % pair for pair in sorted(counts.items())) or "no_flag_gaps")
PY
)
```

Only the final `SUMMARY` line is needed for triage. Keep everything else on Blueback. Counts for `affected`, `gcc_tree` and `other` use distinct full DAG hashes across eight locks. The reason counts are flag fields per lane, so one missing flag field can appear four times. The GCC tree includes the managed compiler and its dependencies, even if other groups share them. Compare the printed compiler and target with the reference for each affected package.

| Result | Next review |
| --- | --- |
| `PROVIDER_DRIFT` | The package version and target exist in the reference but the compiler identity differs. Compare the actual provider with the planned seed before revising the selector. |
| `VERSION_OR_TARGET` or `NEW_PACKAGE` | Check the new coordinates against the approved catalog and intended dependency changes. Update the input inventory only for approved changes. |
| `RULE_GAP` | The input coordinates exist. Check the [rendered requirement](../../pilots/cse-pilot/templates/_partials/root-hardening.j2) for the missing field. |
| `RULE_PRESENT` | The expected rule text exists but the lock lacks one or more tokens. Check the effective merged configuration, compiler group and conditional match in Spack. A rendered rule alone cannot establish that it applied. |
| `TOKEN_FORMAT` or `MIXED_LINK` | Review the stored token boundaries or multiple language providers before attributing the error to a selector. |
| `no_flag_gaps` | Confirm the run and first error in the restricted log. This targeted check cannot clear the full verifier or issue provenance. |

Do not edit locks, exclude bootstrap packages, or repeat the unchanged refresh to fix a flag gap. Preserve the evidence. After a reviewed input correction, render separately and solve the affected graphs again. Require full verification and the final receipt before intake.

### Recover GCC bootstrap flags

**Start here if the diagnostic reported eight locks, seven affected nodes, all seven in the GCC tree, six provider mismatches and a matching rule on managed GCC.** The planned and observed compiler for GCC must both be GCC 12.3. Run this one block in the idle Blueback Bash tmux pane. No other pull, setup, catalog refresh or lock removal is needed. If using a custom `BB_RUN`, use the original value.

This fetches the pinned recovery workflow only. The [driver](seed-recovery.sh) verifies the saved inputs, local recipes, seed identity, catalog and overlays. It preserves the failed workspace and all eight locks. It renders a separate restricted workspace under `seed-recovery/blueback-trial-002`, keeping `blueback-catalog-002` and the trial release paths. If the original overlays lacked an inventory, the existing review may prompt again. Confirm only if the displayed changes match the approved corrections.

For the six dependencies the recovery uses their reviewed versions and targets on the GCC surface, with flags chosen by language. It places the managed compiler’s own flags directly on its root spec before the compiler selector. The [recovery check](seed-recovery.py) compares actual bootstrap compiler edges, prefix, modules when present, targets and required flag tokens. The full lock verifier stays enabled. See the [Spack 1.2.2 spec syntax](https://github.com/spack/spack/blob/v1.2.2/lib/spack/docs/spec_syntax.rst) and [package requirements](https://github.com/spack/spack/blob/v1.2.2/lib/spack/docs/packages_yaml.rst).

```bash
(
  set -eo pipefail
  umask 077
  export BB_DRIVER_COMMIT=7c1c049e8dec72f996f65adbb11b2e612eff0698
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  if [[ -z ${BB_RUN:-} ]]; then
    runs=()
    for dir in "$HOME"/STACK_TESTING/{blueback-trial-002,blueback-closure-20261214}; do
      if [[ -s $dir/refresh-created ]]; then runs+=("$dir"); fi
    done
    [[ ${#runs[@]} == 1 ]] || { echo 'HOLD — expected one saved Trial 002 render. Check BB_RUN.'; exit 1; }
    BB_RUN=${runs[0]}
  fi
  export BB_RUN
  [[ $BB_RUN = /* && -O $BB_RUN && ! -L $BB_RUN && -s $BB_RUN/new-session &&
     -s $BB_RUN/refresh-workspace.sha256 && -z ${SPACK_ENV:-} ]] ||
    { echo 'HOLD — check saved session, render receipt and active Spack environment.'; exit 1; }
  lock="$BB_RUN/refresh.running"
  mkdir "$lock" 2>/dev/null || { echo 'HOLD — check the existing guard. No second run started.'; exit 1; }
  trap 'rmdir "$lock"' EXIT
  log=$(mktemp "$BB_RUN/catalog-run.XXXXXX")
  printf 'Refresh host %s | shell PID %s\nGCC bootstrap recovery\n' "$HOSTNAME" "$BASHPID" | tee "$log"
  echo "Private log $log"
  dir="$BB_RUN/stack-content"
  tree="$BB_RUN/refresh-$BB_DRIVER_COMMIT"
  saved=$(awk '$1=="stack-content" {print $2}' "$BB_RUN/sources.txt")
  [[ -n $saved && $(git -C "$dir" rev-parse HEAD) == "$saved" &&
     -z $(git -C "$dir" status --porcelain) && ! -L $tree ]] ||
    { echo 'STOP — check the accepted checkout and recovery path.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$BB_DRIVER_COMMIT^{commit}" 2>/dev/null; then
    echo 'Getting the pinned GCC recovery from GitHub'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  if [[ ! -e $tree ]]; then git -C "$dir" worktree add --detach "$tree" "$BB_DRIVER_COMMIT"; fi
  [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) == "$BB_DRIVER_COMMIT" &&
     -z $(git -C "$tree" status --porcelain --untracked-files=all) ]] ||
    { echo 'STOP — check pinned recovery checkout.'; exit 1; }
  ( source "$tree/systems/blueback/seed-recovery.sh" ) 2>&1 | tee -a "$log"
)
```

- **First checkpoint** — Look for `GCC bootstrap hardening verified for seven nodes in 1 lane(s).` The driver continues automatically. A failure here stops the remaining solves. Keep `core.log` private.
- **Completion** — Wait for `8/8 verified`. This confirms lock verification and provenance for the corrected render. No package fetch, installation or module publication occurs. Use the printed recovery workspace for the next stage. The original activation file still points to the failed render.
- **Interrupted** — [Check saved progress](#check-how-far-the-solve-got). Once no worker or guard is active and no operation is unresolved, use this same block to resume. The original refresh block still targets the first attempt. On a verification error, preserve the stop and review the first failing check before retrying.

### Resume from a different login node

**1. Start a fresh session on this Blueback login node.** Use Bash outside tmux with the normal site defaults. No need to find the previous node, activate Miniforge, pull repositories or repeat Steps 1–3. This [tmux server](https://man.openbsd.org/tmux.1) uses a separate socket from yesterday's session. Repeat this same block on this host to reattach later.

```bash
(
  [[ -z ${TMUX:-} ]] || { echo 'Already in tmux. Use the current idle Bash pane for step 2.'; exit 1; }
  printf 'Current Blueback login host %s\n' "$HOSTNAME"
  tmux -L blueback-trial-002-restart new-session -A -s blueback-trial-002 'bash -l'
)
```

**2. In the new pane, paste [Refresh the catalog and concretize](#refresh-the-catalog-and-concretize) once.** It uses the saved run, restores the reviewed Python and checks the catalog and workspace before creating missing locks. Only restore `BB_RUN` manually if you chose a custom directory. Keep the old CSE environment inactive.

**3. Leave it running.** Detach with **Ctrl+B**, release, then **D**. Finish at `8/8 verified`. A **HOLD** for an existing refresh means the shared guard survived. Keep it in place while checking the last stage. A fresh tmux session does not cancel an earlier solve.

### Reconnect in tmux

**After the clean probe, start here.** Steps 1–3 are saved. Use a fresh SSH login on Blueback with normal site defaults. Leave the old CSE modules, Spack and Conda inactive. No manual session activation, module loads, Python setup or Git pull. Keep the original run directory if you set a custom one.

**1. Open or reattach.** Run this from Bash outside tmux. Note the login host printed before the session opens. On future reconnects use that same host through the site's normal login route. The [dedicated tmux server](https://man.openbsd.org/tmux.1) is separate from older sessions. A new tmux session cannot take over a process previously started outside tmux.

```bash
(
  [[ -z ${TMUX:-} ]] || { echo 'Already in tmux. Use a fresh SSH login for this block.'; exit 1; }
  printf 'Blueback login host %s\n' "$HOSTNAME"
  command -v tmux >/dev/null || { echo 'tmux unavailable. Use the connected Bash login for step 2.'; exit 1; }
  tmux -L blueback-trial-002 new-session -A -s blueback-trial-002 'bash -l'
)
```

**2. Check the pane first.** If the run is active, leave it running. If you see the final `8/8 verified` banner, stop here and review the solve evidence. At an idle Bash prompt with an unfinished run, paste **[Refresh the catalog and concretize](#refresh-the-catalog-and-concretize)** once. The block restores the saved interpreter, checks the retained inputs and reuses completed work. It does not install packages.

**3. To disconnect**, press **Ctrl+B**, release, then **D** with the default bindings. Next login, repeat step 1 here. A host reboot or site session cleanup can end tmux. A blank pane on a different host does not prove the old run ended.

**If the launcher reports an existing refresh**, leave the guard in place. Check the original host and pane, and use [Find the private log](#find-the-private-log) for the last recorded stage. If the original run was outside tmux, check for the original shell and any child solve on the original host. If their status is uncertain, ask site operations to confirm no writer remains. Never clear a guard based on age or a quiet log.

### Refresh the catalog and concretize

**Stopped at HDF5 and Netlib LAPACK overlay review, line 185?** In the same idle tmux pane, paste the full Bash block below once. It fetches the updated launcher, keeps the existing workspace and build-values pin, and checks the old recipes before solving. No manual pull, copy, re-render or module change. Look for `Overlay check passed`, then `Concretize all eight environments and verify`.

**If the old inventory is absent**, the block displays a local comparison. Only enter the displayed `ADMIT` phrase if you recognize and approve the complete old corrections and supporting files. Enter alone cancels. An inventory mismatch requires investigation. Keep the private evidence on Blueback. [Overlay decisions](#blueback-overlay-decisions) explains how the files are selected.

**Stopped at `platform_compiler_name is not defined` or line 124 of the old launcher?** Stay in your current tmux pane. Paste the entire Bash block below once. It fetches the corrected code, verifies the existing session and resumes at the build values for `blueback-trial-002`. Leave the trial directories, saved session and `blueback-catalog-002` intact. No manual pull, session activation, probe or cleanup. Look for `Resuming verified session` and then `Provider, architecture, scope, Spack and recipe selections match.` The original session source and corrected generator are recorded separately in `values-recovery.txt`.

**Stopped at “Need exactly one verified recipe directory”?** Paste the block below once in your clean Bash or reconnected trial tmux session. Skip the private log, compiler setup and earlier steps. A previously verified catalog is rechecked in place. This retry looks for the local Spack package recipes and continues automatically when the pin verifies. It never fetches recipes. The Git fetch in this block gets the revised workflow only.

**Stopped at “gcc/common needs gcc…” or the same message in multiple lanes?** Retry only the block below. It rechecks the completed catalog and old locks without running Inspector discovery or rendering the catalog again. Leave the original receipt and all files in place. The prior hold is archived before the new review is saved. [Find the private log](#find-the-private-log) if needed.

**Start here after the clean probe.** This block sets `blueback-trial-002` and `blueback-catalog-002` even if the previous date-based trial variable is still set. Use the clean Bash login or the dedicated trial tmux session. Copy the entire block below once. The launcher handles source updates. Leave the parent shell and saved probe unchanged. A legacy overlay review can prompt as described above. The default run covers Steps 4–6. Each stage uses the same release pair. If using tmux, you can detach while it solves. Otherwise keep the connection open.

The first lines labeled **PREVIOUS LOCKS** show the exact versions selected by the old environments. **RETAINED** shows the old catalog. **CLEAN PROBE** shows what Inspector observed. No system package is updated.

```bash
(
  set -eo pipefail
  umask 077
  export BB_NEW=blueback-trial-002
  export BB_RELEASE=blueback-catalog-002
  if [[ -z ${BB_RUN:-} && ! -e $HOME/STACK_TESTING/$BB_NEW &&
        -s $HOME/STACK_TESTING/blueback-closure-20261214/previous-session ]]; then
    BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
  fi
  export BB_RUN="${BB_RUN:-$HOME/STACK_TESTING/$BB_NEW}"
  export BB_COMMIT=7212e81baba876ab48bf92bb178755d9cf13ece6
  export BB_DRIVER_COMMIT=859d8f04e22f5c0fb04b5418a6b5152e10f2bc24
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $BB_RUN = /* && -O $BB_RUN && ! -L $BB_RUN && -s $BB_RUN/previous-session &&
     -s $BB_RUN/clean-probe.path && -z ${SPACK_ENV:-} ]] ||
    { echo 'STOP — check the saved run directory and clean Step 3 probe.'; exit 1; }
  lock="$BB_RUN/refresh.running"
  if ! mkdir "$lock" 2>/dev/null; then
    [[ -d $lock && ! -L $lock ]] || { echo 'STOP — cannot create the refresh guard. Check run permissions.'; exit 1; }
    echo 'HOLD — existing refresh guard. No second solve started. Leave the guard in place.'
    latest=
    for f in "$BB_RUN"/catalog-run.*; do
      [[ -f $f && ! -L $f ]] || continue
      if [[ -z $latest || $f -nt $latest ]]; then latest=$f; fi
    done
    if [[ -n $latest ]]; then
      printf 'Latest private log %s\n' "$latest"
      awk '/^Refresh host / {print} /^=== / {stage=$0} END {if (stage) print stage}' "$latest"
      tail -n 3 "$latest"
    fi
    exit 1
  fi
  trap 'rmdir "$lock"' EXIT
  log=$(mktemp "$BB_RUN/catalog-run.XXXXXX")
  trap 'rmdir "$lock"; echo "Private log $log"' EXIT
  printf 'Refresh host %s | shell PID %s\n' "$HOSTNAME" "$BASHPID" > "$log"
  cat "$log"
  echo "Private log $log"
  dir="$BB_RUN/stack-content"
  src="$BB_RUN/refresh-$BB_COMMIT"
  saved=$(awk '$1=="stack-content" {print $2}' "$BB_RUN/sources.txt")
  [[ -n $saved && $(git -C "$dir" rev-parse HEAD) = "$saved" &&
     -z $(git -C "$dir" status --porcelain) && ! -L $src ]] ||
    { echo 'STOP — check the accepted source checkout.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$BB_DRIVER_COMMIT^{commit}" 2>/dev/null ||
     ! git -C "$dir" cat-file -e "$BB_COMMIT^{commit}" 2>/dev/null; then
    echo 'Getting the pinned refresh scripts from GitHub'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  for revision in "$BB_COMMIT" "$BB_DRIVER_COMMIT"; do
    tree="$BB_RUN/refresh-$revision"
    [[ ! -L $tree ]] || { echo 'STOP — unexpected refresh symlink.'; exit 1; }
    if [[ ! -e $tree ]]; then
      git -C "$dir" worktree add --detach "$tree" "$revision"
    fi
    dirty=$(git -C "$tree" status --porcelain --untracked-files=all)
    [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) = "$revision" && -z $dirty ]] ||
      { echo 'STOP — check the pinned refresh checkout.'; exit 1; }
  done
  ( set -eo pipefail; source "$BB_RUN/refresh-$BB_DRIVER_COMMIT/systems/blueback/refresh.sh" ) 2>&1 | tee -a "$log"
)
```

**Finish at `8/8 verified`.** The workspace and locks are ready for source review. Check the printed evidence directory for package, external, overlay and module differences before intake. This procedure does not install software, publish modules, sign releases or validate MPI execution.

#### What changes

- The saved clean profile is validated against its comparison and all previous node definitions. The script runs no system, CPU or accelerator probes. It creates `catalogs/blueback/static/blueback-catalog-002` under the restricted root. The previous catalog and workspace remain intact. The log and `refresh.json` stay in the private run, with a copy of the receipt in the new evidence directory.
- The pinned source is a separate Git worktree. The earlier checkout stays at its accepted commit. The new session retains the approved Spack tools and looks for a clean, pinned local recipe checkout. The script checks existing module entrances in child shells and compares compiler, native MPI, architecture and hardening inputs before rendering.
- For system glibc, the check compares both profiles’ `os.glibc` to the version in the locks at a system prefix. Cray MPICH compiler references can share a native installation if they satisfy [Composer’s family and minimum version rule](https://github.com/ray12514/stack-composer/blob/aa8e4ee20ed23f8dcc0a0bd62734c39d15e6c195/src/stack_composer/render/mpi.py#L145-L173) and agree on the installation. A directory ending in `cray/20.0` alone does not identify the selected CCE version.
- Only a single probed system OpenSSL at the same `/usr` prefix with matching variants and no module substitution can replace a missing locked version automatically. The new common or selected scope must provide that version. The receipt records the change and the final check verifies the new selections by lane. The old locks remain the hardening reference.
- The active recipe overlays are compared before the solve. The [HDF5 and Netlib LAPACK carryover](#blueback-overlay-decisions) preserves recorded site corrections and checks Miniforge against the pinned source. Other differences stop for review. CSE Build concretizes and verifies the eight environments. The final external comparison checks for unexpected additions or changes in each lane.

#### Blueback overlay decisions

- **Netlib LAPACK** — If only the old workspace has `netlib_lapack`, use its complete verified directory. A conflicting candidate edit stops the run.
- **HDF5** — If only Trial 002 has this overlay, keep the exact tracked recipe and parallel Fortran patch. If the two recipes differ and the candidate still matches its template, retain the complete reviewed Blueback correction. Check whether the parallel Fortran fix applies during the MPI build. The launcher does not merge Python recipes.
- **Miniforge** — Require the approved Trial 002 recipe and support files. Never replace them with the earlier installer.
- **Admission** — Before a change, require zero candidate locks, verify the old inventory or obtain explicit local review for an absent inventory, and preview every selected directory through CSE Build. Apply only to Trial 002. Recheck the active files and inventory before solving. Preserve the old workspace and all eight reference locks.
- **Evidence** — The solve directory contains `overlays-before.json` and `overlays.json`. CSE Build keeps its transaction records in the new workspace. The final provenance records the launcher revision separately from the build-values and session revisions. A later retry skips identical corrections.
- **If blocked** — A changed or incomplete recorded inventory requires the matching reviewed files or a separately reviewed correction. Preserve both workspaces. If candidate locks already exist, follow [focused repair](#focused-repair) for affected environments. Do not remove locks or clear the inventory.

#### Find the private log

The launcher prints its full path at the beginning and end. For the earlier attempt, this optional block finds the latest `catalog-run.*` under the current preparation directory and shows its last 50 lines locally. Keep the output on Blueback.

```bash
(
  export BB_NEW=blueback-trial-002
  export BB_RELEASE=blueback-catalog-002
  if [[ -z ${BB_RUN:-} && ! -e $HOME/STACK_TESTING/$BB_NEW &&
        -s $HOME/STACK_TESTING/blueback-closure-20261214/previous-session ]]; then
    BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
  fi
  export BB_RUN="${BB_RUN:-$HOME/STACK_TESTING/$BB_NEW}"
  latest=
  for f in "$BB_RUN"/catalog-run.*; do
    [[ -f $f && ! -L $f ]] || continue
    if [[ -z $latest || $f -nt $latest ]]; then latest=$f; fi
  done
  [[ -n $latest ]] || { echo "No catalog log under $BB_RUN"; exit 1; }
  printf 'Private log %s\n' "$latest"
  tail -n 50 "$latest"
)
```

#### Read the GCC evidence

- **Built compiler** is the GCC version the trial intends to build. **Saved GCC seed** comes from `shared.compiler.build_with`. The MPI directory identifies a compiler compatibility baseline and cannot establish the seed.
- Each previous GCC lock shows the external GCC version, direct language edges into a GCC build and up to five direct consumers. The complete lists are in `refresh.json` under `gcc_trace`. No recorded edge means the lock did not establish that role.
- **Catalog version scopes** show where that version appears. An extra historical GCC version that still matches the live installation does not have to be in the seed scope. The selected seed entry must still match the retained prefix, modules and compiler paths. The new locks must pass CSE Build verification and the external comparison before intake.
- A retry preserves the previous `refresh-hold-*.json` and distinguishes the original catalog source commit from the new review commit in the solve provenance. The legacy digest notice describes the original reference and is separate from a compiler hold.

#### If it stops

| Last message | Action |
|---|---|
| Saved GCC seed scope changed, or a selected GCC entry does not match | Compare the printed retained and candidate prefixes and modules. A same-version installation under a different prefix needs review. Keep the saved seed and catalog intact. |
| OpenSSL absent, wrong prefix, or multiple possible records | Compare the printed versions and the clean profile’s `system_externals` locally. A command on PATH alone does not establish the development files. Keep the previous installation intact. Do not edit the snapshot or substitute another group’s build. |
| glibc or MPI still on hold | Check the printed version and prefix or the recorded compiler family and exact module chain. The presence of a directory alone cannot resolve a conflict. Preserve the candidate for review. |
| Local Spack package recipes | Read the count and any rejection messages immediately above the stop. Use [Recipe location](#recipe-location) only if no copy verifies. |
| Overlay review | Use [overlay recovery](../../pilots/cse-pilot/OVERLAY-RECOVERY.md) to inspect the affected paths. The solve will not run while unreviewed changes remain. Do not copy the old repository wholesale. |
| Missing hardening flags | Preserve all locks and [diagnose the flag gaps](#diagnose-missing-hardening-flags). |
| Interrupted solve with unchanged inputs | Repeat the automated block. It checks the saved receipt and session and resumes through CSE Build. Do not remove a running job’s guard directory. An existing unrelated release or changed receipt needs a separate reviewed run. |
| Unexpected external after solve | Preserve the locks and inspect `external-delta.json` and `changes.json` in the solve directory before any intake or build. |

#### Recipe location

**What this check means.** The Spack executable, the builtin package recipes and the trial overlays are separate. Trial 002 requires a clean local [Spack Packages checkout](https://github.com/spack/spack-packages/tree/d4f7c711a6a42f1c4d551c8fd10fce9a11340a81) at `d4f7c711a6a42f1c4d551c8fd10fce9a11340a81` for `v2026.06.0`. The [index](https://github.com/spack/spack-packages/blob/d4f7c711a6a42f1c4d551c8fd10fce9a11340a81/spack-repo-index.yaml) points to `repos/spack_repo/builtin`. The [CSE cache layout](../../pilots/cse-pilot/templates/cse-build.j2#L427-L428) allows multiple [Spack repository caches](https://github.com/spack/spack/blob/v1.2.2/lib/spack/docs/repositories.rst#L128-L155).

The launcher checks the previous operator and workspace locations, local tool paths, CSE cache directories and the standard user cache. It verifies repository identity, namespace, index, exact commit and Git cleanliness. A saved selection stays fixed on resume. Keep saved selections on resume. The current selector prefers a verified shared tools copy before retained or personal cache candidates when no operator override is set. Section 1 of the team handoff admits the shared copy even for an earlier solve. The restricted `recipe-selection.json` records that decision.

| Output | Next action |
|---|---|
| `Selected` | None. The script continues. |
| `No local recipe checkout found` | If the approved copy lives elsewhere, use the optional block below. If no copy exists, restore the approved checkout through tool intake before continuing. |
| `Rejected` and zero verified | Read the path and reason on screen. Choose a clean copy at the required origin and commit. Preserve any local changes. Do not substitute the Spack executable directory, the trial overlays or a generated `.spack-env/repos` snapshot. |
| `Saved recipe selection no longer verifies` | Restore the recorded path and pin before retrying. The launcher will not silently change recipes mid-run. |

**Only for an approved checkout outside the search paths**, enter its absolute root or the directory containing the builtin `repo.yaml`. Return to [the Trial 002 block](#refresh-the-catalog-and-concretize). To clear a mistaken override, press Enter at this prompt.

```bash
read -r -p 'Approved local spack-packages checkout or builtin directory: ' BB_BUILTIN </dev/tty
export BB_BUILTIN
```

**Why the old locks appear.** The eight old `spack.lock` files provide the compiler and dependency information used for hardening and the reference hashes used for comparison. Composer renders new `spack.yaml` files for Trial 002, and CSE Build concretizes those into eight new locks. An earlier catalog readiness message or a passing lock checksum does not mean a solve has run.

### Check the previous module entrances

Use the module chains and exact versions printed in `baseline.txt`. Confirm one coherent CPE with GNU and CCE Cray MPICH flavors, libfabric and cray-pmi. A newly available default alone does not invalidate an existing selection. Do not substitute the newest match. Check the entrance paths printed below against the previous restricted release.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/previous-session")"
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
  type module
  module list 2>&1 | tee "$BB_RUN/login-modules.txt"
  for m in PrgEnv-gnu PrgEnv-cray cce cray-mpich libfabric cray-pmi; do
    module avail "$m" 2>&1 | tee "$BB_RUN/$m.txt"
  done
  root="$BUILD_RELEASE_ROOT/modules"
  if test -d "$root"; then
    find "$root" -type f -path '*/cse/*' -print | sort > "$BB_RUN/old-modules.txt"
    head -50 "$BB_RUN/old-modules.txt"
  fi
  export BASELINE_WORKSPACE="$BUILD_WORKSPACE" BASELINE_VALUES="$BUILD_VALUES"
  CATALOG=$(cat "$BB_RUN/catalog-path")
  BASELINE_VALUES=$(cat "$BB_RUN/values-path")
  export CATALOG BASELINE_VALUES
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

An existing entrance should resolve to the old release, show Core/Common packages, then expose Serial packages. Missing previous exposure is an evidence gap. A load error, conflicting module, different compiler flavor or missing external prefix requires investigation. On Environment Modules or Lmod, use `module avail` in each recorded prerequisite environment, then `module show` with the full versioned name. A hidden module may require the recorded compiler or programming environment first. Check its concrete prefix and the login and compute targets against the validated profile. Never accept `cray-mpich-abi*` as native MPI. Preserve the GCC MPI hold until native two-node validation. No MPI execution is required today.

## 4. Create a separate saved session and compare inputs

The [Trial 002 block](#refresh-the-catalog-and-concretize) runs Steps 4–6 in sequence. The descriptions below explain the checkpoints. No additional commands are required on the normal path.

For an optional manual pause, set `BB_STOP_AFTER=4` or `BB_STOP_AFTER=5` in the same shell before copying the block. To continue, unset `BB_STOP_AFTER` and run the block again. Each retry validates the receipt and session before proceeding.

The session under `operator-sessions/blueback/blueback-trial-002` uses the restricted catalog `blueback-catalog-002`. The old workspace snapshot is used only for the baseline. Check `refresh.json` for the trial and catalog IDs, previous release IDs, digest of each catalog, source commit and comparison results.

The check compares the compiler, seed, MPI, module chains, target, scopes, Spack and builtin pins and the eight reference hashes. Keep changed paths under the new release. Read the stored job count against current site limits. Keep the same reviewed source cache. New path names and closure requirements are expected. Investigate other changes.

## 5. Render once and review before solving

The launcher initializes the new workspace, compares the catalog snapshot and values with the verified digests, and checks permissions, hardening includes and overlays. It saves the module and environment differences in the solve directory.

**If overlay differences stop the run**, review the affected paths. Retain changes needed by both compiler surfaces. Review `retained_only`, `changed` and `candidate_only` packages and supporting files. Use [overlay recovery](../../pilots/cse-pilot/OVERLAY-RECOVERY.md) to dry-run and apply accepted corrections. Never copy the entire old recipe tree. Keep the approved Miniforge 26.9.4-1 overlay and verify its installer digest during intake. Check both new compiler entrances, Serial and MPI selectors and `cse/<package>/<version>` naming against local changes. Expected release path differences are harmless after review. Keep actual user exposure disabled.

## 6. Concretize all eight and verify

The launcher runs CSE Build on missing locks and verifies all eight. For an interrupted solve with unchanged inputs, repeat the [Trial 002 block](#refresh-the-catalog-and-concretize). Each attempt has its own logs. On success, `solve.*/provenance.json` links both release IDs to the source commit, catalog digest, workspace manifest, refresh receipt and eight lock hashes. This records a verified solve only. Keep this evidence with `blueback-trial-002` through intake, build, validation and signing.

Compare external name, version, prefix, modules and MPI flavor in each new lock against the Step 3 report. Verify any added or changed external against the current system before intake. Review additions and removals, structure changes and missing compiler edges. A changed hash can follow a flag change alone. A changed source, variant, patch or resource warrants an intake review. Do not infer source completeness from matching package names. Record unresolved decisions and hold affected builds. [Fran uses Blueback for source acquisition](../fran/runbook-notes.md#restricted-network-source-transfer-through-blueback). Confirm the route Monday and use Fran's own locks for its transfer.

## Recovery

**Reconnect** using [the tmux instructions](#reconnect-in-tmux) after a completed clean probe. If the probe is incomplete, use fresh Bash outside tmux and resume the last incomplete preparation step. The following status check is optional. Only run the following block if `new-session` exists. If the new session exists, check its paths and provider file first.

```bash
export BB_NEW=blueback-trial-002
export BB_RELEASE=blueback-catalog-002
if [[ -z ${BB_RUN:-} && ! -e $HOME/STACK_TESTING/$BB_NEW &&
      -s $HOME/STACK_TESTING/blueback-closure-20261214/previous-session ]]; then
  BB_RUN="$HOME/STACK_TESTING/blueback-closure-20261214"
fi
export BB_RUN="${BB_RUN:-$HOME/STACK_TESTING/$BB_NEW}"
(
  set -e
  source "$(cat "$BB_RUN/new-session")"
  test "$TRIAL_RELEASE" = blueback-trial-002
  test "$CATALOG_RELEASE" = blueback-catalog-002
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
| Git asks for credentials, a branch is missing or a pin moved | Check public visibility and branch spelling in GitHub. Compare the full reviewed commit. Never fall back to main. For a partial clone keep the directory, choose a fresh `BB_RUN` after step 1 and retry step 2. Use approved offline delivery if required. |
| Missing `input_digests` | For the previous workspace see [retained input recovery](#retained-input-recovery). For the new workspace use a reviewed Composer that records digests and render into a fresh release. Never apply legacy review to a new render. |
| Missing catalog or digest mismatch | Set `export BB_CATALOG=/absolute/path/to/original/catalog` using the original catalog printed by session activation and retry step 2 before a baseline is accepted. Require matching recorded digest. If neither copy matches, restore the exact reviewed archive or start a new catalog review. |
| Missing values or inconsistent baseline | Recover the file matching the original manifest digest. Set `export BB_VALUES=/absolute/path/to/restored/values.yaml` before retrying step 2. Do not use the example file. If the old installation changed after rendering, reconcile the retained values, live module edits and last lock records before adoption. |
| Missing or incomplete old lock | Recover that exact lock from the same release backup into a separate reference copy. Verify its digest against the retained evidence. If no backup exists, recreate a disposable **original-policy** workspace with original inputs and solve there. Review the new reference as a replacement baseline and select its session. Never solve in the retained installation or silently switch to roots-only. |
| New default, but previous modules still resolve | Verify recorded versioned chains, prefixes, MPI flavors, OS, fabric and applicable targets. Document additions. Keep the existing catalog if selected facts are unchanged. |
| `No module named yaml` | Follow [Python recovery](#python-recovery) to check the saved interpreter and resume without cloning again. |
| Inspector or Composer missing, stale or incompatible | Rebuild only the affected tool from the reviewed checkout using the procedure below. Do not update an approved tool solely because a newer branch exists. |
| Wrong permissions or group | Have the owner check membership and the setgid parent against the [restricted setup](https://github.com/ray12514/stack-planning/blob/ccfa3ab4934ae0a1ab259036683f31ff31aa271b/docs/runbook.md). Stop writers before `./cse-build login permissions` in the new workspace. Rerun verify. Avoid recursive changes to old installations. |
| Bad builtin path, pin, bootstrap or source | Locate the admitted local checkout or restore it and the approved solver state through intake. Correct the **new** session's path before rendering. If a new values file is needed before rendering, preserve the failed attempt and use another fresh release ID for step 4. |
| Shared MPI consumer or module policy differs | Compare the exact differences printed by the check. Preserve any accepted fixes in the candidate source and repeat with reviewed inputs. Never mix Cray MPI flavors, add ABI compatibility modules or bypass a held selector. |
| Solver or hardening failure | Save the first error, environment and lock comparison. Check target, compiler edges, overlays and provider scopes. Correct the owning input. A new compiled coordinate needs reviewed flag coverage and a fresh render if the generated policy changes. Never remove hardening to make the solve pass. |
| Busy workspace, interrupted command or failed process check | Wait for the owning job to finish and confirm no writers remain. Do not delete lock files. Use status, then repeat step 6 if inputs are unchanged. For a changed recipe, follow the focused repair below. |

### Tool recovery and live profile comparison

The pinned Inspector and Composer sources bundle the same profile schema. It does not accept the optional `build_resources` field. If the retained profile contains that field, keep the approved tools that handled it or recover a compatible, reviewed pair before rendering. Never strip fields from the catalog to force acceptance.

Run only for the affected tool in an approved tool-preparation context. Use the fresh clones. Composer rebuilds can fetch Python dependencies and Inspector needs Go 1.22+. Retain build receipts and approve the replacement before use. After approval, save only the affected absolute path exports shown below in the private file `$BB_RUN/reviewed-tools.sh`. Review that file before use. The baseline, probe and new provider file use these paths. If a baseline was already accepted, use a fresh run directory and reverify the tools without overwriting old hashes. Keep the old tool and session stamps intact.

```bash
(
  set -eo pipefail
  source "${BB_OLD:?Repeat step 1 first}"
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
  read -r -p 'Rebuild inspector or composer? ' tool </dev/tty
  case "$tool" in inspector|composer) cse_rebuild_tools "$tool" ;; *) exit 1 ;; esac
)
```

Step 3 already collects live system facts. Use the following manual alternative only to merge replacement node data. This example reuses the three previous Blueback node fragments only when they still describe current nodes. Verify filenames and completeness before merging. For missing or changed node facts use the node procedure below first. Inspector `verify` checks profile structure and semantics. A retained profile passing verification alone cannot establish that live facts match.

```bash
(
  set -eo pipefail
  source "$(cat "$BB_RUN/previous-session")"
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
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
  if [[ -r $BB_RUN/reviewed-tools.sh ]]; then source "$BB_RUN/reviewed-tools.sh"; fi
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
  test "$TRIAL_RELEASE" = blueback-trial-002
  test "$CATALOG_RELEASE" = blueback-catalog-002
  cd "$BUILD_WORKSPACE"
  ./cse-build login overlay status
  read -r -p 'Affected compiler/lane from the table: ' lane
  [[ $lane =~ ^(gcc|cce)/(core|common|serial|mpi-cray-mpich)$ ]] || exit 1
  ./cse-build login concretize --environment "$lane" --reconcretize
)
```

## Handoff

Use `blueback-trial-002` and `blueback-catalog-002` throughout the handoff. Save the module comparison, selected profile decision, tool pins, overlay dispositions and eight lock digests with restricted evidence. Record gaps explicitly. Pass Monday's milestone only when the launcher and the independent summary both pass, previous lock checksums still match, and unexplained changes have been resolved.

After approval of the source list, run `./cse-build login fetch` in the candidate workspace in the approved intake context. Review the eight intake receipts, archive verification and scans separately. Build later with `./cse-build compute install` inside a real compute allocation. This is a prefetch procedure with site restrictions. It supplies no guarantee of outbound denial. Send missing inputs back through intake.

The [hardening policy](../../pilots/cse-pilot/hardening-policy.yaml) applies to eligible builds across the dependency graph. Verify effective compiler and linker flags and output-specific PIE/PIC on actual builds. Record CCE Fortran limitations and inspect packages lacking language edges. Verify Miniforge as an approved binary. Defer parallel HDF5, NetCDF and FFTW checks until private modules and two physical nodes are available. Complete SBOM, validation, release membership, review and signing separately under the [seven checkpoints](../../pilots/cse-pilot/TRIAL-RESTART-DRAFT.md).

Command references include [Git clone](https://git-scm.com/docs/git-clone), [Git ls-remote](https://git-scm.com/docs/git-ls-remote), [Environment Modules](https://modules.readthedocs.io/en/latest/module.html), [Lmod](https://lmod.readthedocs.io/en/latest/010_user.html), [Conda environments](https://docs.conda.io/projects/conda/en/latest/user-guide/tasks/manage-environments.html), [Python isolated mode](https://docs.python.org/3.11/using/cmdline.html#cmdoption-I) and [Spack environments](https://spack.readthedocs.io/en/v1.2.0/environments.html). CSE commands follow the launcher in this branch.
