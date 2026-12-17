# Raider Trial 002

**Already verified 8/8 including permissions?** Go to [Trial 002 fetch and builder handoff](../../pilots/cse-pilot/TRIAL-002-HANDOFF.md) and enter `raider` in Section 1. It checks shared recipes and can use the verified permission-repair evidence. Send the generated builder email internally.

**All eight locks passed but the group check stopped at line 120?** [Resume Raider after line 120](#resume-raider-after-line-120).

**Stopped at line 105, or at line 79 with `Candidate values changed` during that restart?** [Resume Raider after line 105](#resume-raider-after-line-105).

**Stopped at line 89 with `input_digests`?** [Resume Raider after line 89](#resume-raider-after-line-89).

**Already confirmed AOCC 4.1.0 with both same-prefix labels?** [Recover the Raider AOCC catalog](#recover-the-raider-aocc-catalog).

**AOCC scope hold?** [Check the active compiler and the saved locks](#check-aocc-on-raider).

**Already have the Step 1 catalog summary?** Go directly to [Step 2](#step-2-verify-providers-and-concretize).

## Resume Raider after line 120

**Use this after all eight locks passed and the final check reported `does not satisfy the restricted group contract`.** The driver finished concretization at line 119. Line 120 checks the locks and the group handoff. The owner message alone does not tell you whether a different user owns the entry. The check prints that message for your own entries too.

**Stop writers first.** Both builders should pause jobs and manual Spack activity in this workspace and shared caches. Leave the eight locks and all evidence in place. As the builder who ran the solve, copy this one block in a clean Raider login Bash or tmux pane. Use the same `RAIDER_RUN` and any previous preparation overrides. It uses the saved local checkouts and trial session. No pull, new probe, regeneration, solve, download, installation or module publication is required.

```bash
(
  set -Eeo pipefail
  umask 077
  phase='check the saved Raider handoff'
  trap 'echo "HOLD — $phase stopped at line $LINENO. Preserve all locks and evidence."' ERR
  hold() { printf 'HOLD — %s\n' "$*" >&2; exit 1; }
  export RAIDER_RUN="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  export RAIDER_PERMISSION_PIN=8f6e10bf74ea5e06f650ae752b7dc858ea5760a8
  export RAIDER_RESUME_PIN=307d813e957be5ac9e0eb70b61b28fec19839a79
  export RAIDER_PIN=a9161ee6627ece8ea5b13641214a2847effeaedd
  export RAIDER_SOLVE_CATALOG=raider-catalog-003 PYTHONDONTWRITEBYTECODE=1
  [[ $RAIDER_RUN = /* && -O $RAIDER_RUN && ! -L $RAIDER_RUN &&
     $(stat -c %a "$RAIDER_RUN") == 700 && -s $RAIDER_RUN/previous-session &&
     -s $RAIDER_RUN/catalog.json && ! -L $RAIDER_RUN/aocc-410 &&
     -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    hold 'Check the original private run directory and clean login.'
  guard="$RAIDER_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null || hold 'Check for an active operation. Do not start a second one.'
  trap 'rmdir "$guard"' EXIT
  driver="$RAIDER_RUN/solve-$RAIDER_PIN"
  checker="$RAIDER_RUN/solve-$RAIDER_PERMISSION_PIN"
  check_pin() {
    [[ -d $1 && ! -L $1 && $(git -C "$1" rev-parse HEAD) == "$2" &&
       -z $(git -C "$1" status --porcelain --untracked-files=all) ]] ||
      hold 'A saved checkout changed. Keep the approved pins.'
  }
  check_pin "$RAIDER_RUN/stack-content" 822b2c1ca17f30e64f622a4a3c2c6bd88b2c9b52
  check_pin "$driver" "$RAIDER_PIN"
  check_pin "$checker" "$RAIDER_PERMISSION_PIN"
  source "$driver/systems/raider/start.sh"
  export RAIDER_RUN="$run/aocc-410"
  run=$RAIDER_RUN
  for item in workspace.sha256 trial-session.json render-verification.json permission-repair.json permission-verified.json gcc-core-outputs.jsonl; do
    [[ -s $run/$item && ! -L $run/$item ]] || hold "Check the original $item"
  done
  stamp="$run/workspace.sha256"
  sha256sum -c "$stamp"
  session="$WORK_ROOT/operator-sessions/raider/raider-trial-002"
  "$py" -B - "$run" "$session" <<'PY'
import hashlib, json, sys
from pathlib import Path
run, session = map(Path, sys.argv[1:])
proof = json.loads((run / "trial-session.json").read_bytes())
for name, key in [("activate.sh", "activate"), ("provider-selections.sh", "providers")]:
    path = session / name
    if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != proof[key]:
        sys.exit("HOLD — saved session changed")
PY
  source "$session/activate.sh"
  [[ $TRIAL_RELEASE == raider-trial-002 && $CATALOG_RELEASE == "$RAIDER_SOLVE_CATALOG" &&
     $CONTENT == "$driver" && $CSE_HARDENING_SCOPE == closure &&
     $BUILD_WORKSPACE == "$CSE_TRIAL_ROOT/restricted/workspaces/raider/initial-conversion-trials/$TRIAL_RELEASE" &&
     $BUILD_EVIDENCE == "$CSE_TRIAL_ROOT/restricted/evidence/raider/$TRIAL_RELEASE" &&
     ! -L $BUILD_EVIDENCE && ! -L $BUILD_WORKSPACE && $BUILD_WORKSPACE != "$BASELINE_WORKSPACE" ]] ||
    hold 'Unexpected trial session or workspace.'
  verify_spack_tool_root || hold 'Spack tool identity changed.'
  helper="$checker/systems/raider/solve.py"
  cd "$BUILD_WORKSPACE"
  printf 'Shared workspace %s\nGroup %s | current UID %s\n' "$PWD" "$CSE_GROUP" "$(id -u)"
  phase='check the existing eight locks'
  "$py" -B "$helper" workspace
  locks=(environments/{gcc,aocc}/{core,common,serial,mpi-openmpi}/spack.lock)
  for f in "${locks[@]}"; do
    [[ -f $f && -s $f && ! -L $f ]] || hold "Missing or linked lock $f"
  done
  umask 0007
  logs=$(mktemp -d "$BUILD_EVIDENCE/handoff.XXXXXX")
  chmod 2770 "$logs"
  echo "Handoff evidence $logs"
  sha256sum "${locks[@]}" > "$logs/locks.sha256"
  previous_solve=
  for folder in "$BUILD_EVIDENCE"/solve.*; do
    [[ -d $folder && ! -L $folder && -s $folder/values-check.json && -s $folder/generated.yaml &&
       -s $folder/concretize.log && -s $folder/verify.log ]] || continue
    [[ -n $previous_solve && ! $folder/verify.log -nt $previous_solve/verify.log ]] || previous_solve=$folder
  done
  [[ -n $previous_solve ]] || hold 'Preserve the original solve evidence. No verification log found.'
  cp "$previous_solve"/{generated.yaml,values-check.json} "$logs/"
  cp "$run"/{render-verification,permission-repair,permission-verified}.json "$logs/"
  phase='repair shared generated outputs'
  if ! ./cse-build login permissions 2>&1 | tee "$logs/permissions.log"; then
    sha256sum -c "$logs/locks.sha256"
    hold 'Check ownership in permissions.log. See Other owner on Raider below.'
  fi
  sha256sum -c "$logs/locks.sha256"
  phase='verify shared permissions and all eight locks'
  ./cse-build login verify 2>&1 | tee "$logs/verify.log"
  sha256sum -c "$logs/locks.sha256" "$stamp"
  phase='complete Raider provenance'
  "$py" -B "$driver/pilots/cse-pilot/scripts/compare-trial-workspaces.py" "$BASELINE_WORKSPACE" "$BUILD_WORKSPACE" > "$logs/changes.json"
  "$py" -B "$helper" finish "$logs"
  sha256sum -c "$logs/locks.sha256"
  echo "raider-trial-002 | raider-catalog-003 | 8/8 verified. Evidence $logs"
)
```

**Success** is `raider-trial-002 | raider-catalog-003 | 8/8 verified`. Keep the new `handoff.*` evidence with the original solve logs. The block checks the same eight SHA-256 hashes before and after the repair and verification. It also completes the trial comparison and provenance record. This is the pre-fetch checkpoint. Compiler acceptance, runtime tests and publication are later steps.

### Other owner on Raider

- If the permissions pass reports a different owner UID, the owner needs to run the block below from the **shared workspace** printed above, in their own clean login session. Keep writers stopped. Use the same approved builder group. Never share the private operator session, checkout or bootstrap directories.
- If your UID matches and repair still fails, check the first failing path in `permissions.log` for a group, filesystem, ACL or access error. For service-owned or inaccessible entries involve the site owner. Do not use a recursive permission change or change owners.
- If permissions succeeds but the subsequent verify fails, preserve `verify.log`. Check whether the first failure concerns lock policy or an entry created during verification. Do not force another solve.

**Only for an owner asked to repair their entries.** Start in the shared Trial 002 workspace. This invokes the workspace's own CSE Build launcher. Once the necessary owners have repaired their entries, the original builder repeats the line 120 block to complete verification.

```bash
(
  set -eo pipefail
  [[ $(pwd -P) == */restricted/workspaces/raider/initial-conversion-trials/raider-trial-002 &&
     -x ./cse-build && ! -L ./cse-build && -f workspace-manifest.yaml &&
     -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    { echo 'HOLD — use a clean login in the shared Raider Trial 002 workspace.'; exit 1; }
  ./cse-build login permissions
)
```

**Two-builder scope.** The [handoff](../../pilots/cse-pilot/templates/env/share-generated-permissions.sh.j2) repairs owned entries and checks the shared workspace, source cache, current builder's misc-cache partition, views, modules and file-backed build cache. It checks the install-tree root while leaving installed prefixes under Spack's policy. It skips symlinks and excludes the private Spack state and active stage. Each builder uses their own `WORKDIR`, bootstrap and command cache. Stages follow the recorded user-specific login or compute candidates and can reside on scratch. The misc-cache partitions remain under the restricted shared root.

**Check the second account before building.** From the same shared workspace in the second builder's clean login with its own prepared Spack tools, run the following block. Confirm the group membership, access to all eight locks and the full verification result. A pass for the original builder alone does not establish second-account access. Serialize changes to the same workspace.

```bash
(
  set -eo pipefail
  [[ $(pwd -P) == */restricted/workspaces/raider/initial-conversion-trials/raider-trial-002 &&
     -x ./cse-build && ! -L ./cse-build && -w . && -z ${SPACK_ENV:-} &&
     -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    { echo 'HOLD — check the shared workspace and the second login.'; exit 1; }
  for lock in environments/{gcc,aocc}/{core,common,serial,mpi-openmpi}/spack.lock; do
    [[ -s $lock && -r $lock && -w $lock && ! -L $lock && -w ${lock%/*} ]] ||
      { echo "HOLD — check second-builder access to $lock"; exit 1; }
  done
  ./cse-build login verify
  echo 'Second builder verified the shared workspace and all eight locks.'
)
```

## Resume Raider after line 105

If the locks passed and verification stopped at line 120, use [Resume Raider after line 120](#resume-raider-after-line-120).

**If the first permission restart stopped at line 79 with `Candidate values changed`, use this updated block.** Look for `RAIDER_PERMISSION_PIN=8f6e10bf` at the start of the pin. The generator now orders the GCC and AOCC entries consistently. The check requires the original stamped build values and a byte-for-byte match, allowing only the two compiler sections under `build.hardening.closure_packages` to trade places. It never rewrites the saved values.

**Use this after `Concretized gcc/core` followed by `chmod: follow_symlinks unavailable on this platform` and a line 105 hold.** The solve wrote a lock before the output permission step failed. The first solve in a new lane compares against an empty prior lock. Zero retained hashes in that message says nothing about hardening or reuse across trials.

**Copy only the following block.** Use your clean Raider login Bash or tmux pane. Leave the saved run, checkout, logs, private action receipt and workspace in place. Use your original tool overrides and `RAIDER_RUN` if customized. No other writer should be using this workspace. No earlier step, manual permission change, module load or separate pull is needed.

```bash
(
  set -eo pipefail
  umask 077
  export RAIDER_RUN="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  export RAIDER_PERMISSION_PIN=8f6e10bf74ea5e06f650ae752b7dc858ea5760a8
  export RAIDER_RESUME_PIN=307d813e957be5ac9e0eb70b61b28fec19839a79
  export RAIDER_PIN=a9161ee6627ece8ea5b13641214a2847effeaedd
  export RAIDER_AOCC_RECOVERY=1
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $RAIDER_RUN = /* && -O $RAIDER_RUN && ! -L $RAIDER_RUN &&
     -s $RAIDER_RUN/catalog.json && -s $RAIDER_RUN/previous-session &&
     -z ${SPACK_ENV:-} && -z ${VIRTUAL_ENV:-} && -z ${CONDA_PREFIX:-} ]] ||
    { echo 'HOLD — check the saved Raider run and clean Bash login.'; exit 1; }
  saved="$RAIDER_RUN/aocc-410"
  original="$RAIDER_RUN/solve-$RAIDER_PIN"
  [[ $(stat -c %a "$RAIDER_RUN") == 700 && ! -L $saved && ! -L $original &&
     -s $saved/render-verification.json && ! -L $saved/render-verification.json &&
     -s $saved/workspace.sha256 && -s $saved/trial-session.json &&
     -s $saved/catalog.json && -s $saved/correction.json &&
     -f $original/.git && $(git -C "$original" rev-parse HEAD) == "$RAIDER_PIN" &&
     -z $(git -C "$original" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the original AOCC solve checkout, session and stamp.'; exit 1; }
  guard="$RAIDER_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null ||
    { echo 'HOLD — existing guard or no write access. No second run started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  dir="$RAIDER_RUN/stack-content"
  tree="$RAIDER_RUN/solve-$RAIDER_PERMISSION_PIN"
  old=$(awk '$1=="stack-content" {print $2}' "$RAIDER_RUN/sources.txt")
  [[ $old == 822b2c1ca17f30e64f622a4a3c2c6bd88b2c9b52 && $(git -C "$dir" rev-parse HEAD) == "$old" &&
     -z $(git -C "$dir" status --porcelain --untracked-files=all) && ! -L $tree ]] ||
    { echo 'HOLD — check the retained Step 1 checkout.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$RAIDER_PERMISSION_PIN^{commit}" 2>/dev/null; then
    echo 'Getting the Raider values check and permission repair'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  if [[ ! -e $tree ]]; then git -C "$dir" worktree add --detach "$tree" "$RAIDER_PERMISSION_PIN"; fi
  [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) == "$RAIDER_PERMISSION_PIN" &&
     -z $(git -C "$tree" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the pinned solve checkout.'; exit 1; }
  log=$(mktemp "$RAIDER_RUN/solve-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$tree/systems/raider/solve.sh" ) 2>&1 | tee -a "$log"
)
```

**Expected progress**

First look for `Saved build values verified: identical` or `Saved build values verified: compiler-key-order-only`. Both continue automatically. The current evidence directory includes `values-check.json`. If you see `Review fields`, stop and preserve both files. The listed field names identify what needs review without printing site values. Do not copy the newly generated file over the saved values.

1. `GCC Core lock matches its completed solve` confirms the lock checksum against the CSE Build journal. The [repair](repair-permissions.py) uses the saved output receipt to repair and verify the recorded action outputs, including the Core lock. It preserves the original verification record and replaces only the permission helper in the rendered workspace. The new helper opens entries without following symlinks and checks file identity before changing group or mode.
2. `Keeping existing lock: gcc/core` means CSE Build reused the lock. Wait for `GCC Core seed and lock hardening passed` before treating the first environment as verified. The driver then concretizes missing lanes and checks all eight.
3. **`raider-trial-002 | raider-catalog-003 | 8/8 verified`** is the completion marker. No package fetch, installation or module publication follows. Retain the evidence directory with the original render record, permission change, provenance and lock checksums.

**If interrupted**, use this same block after confirming no prior process is active. An absent or changed lock, unrecognized helper, missing output receipt, failed permission check or failed hardening check must be resolved before proceeding. Keep the first hold message and the original evidence. Do not force a solve, edit the manifest or recursively change permissions.

## Resume Raider after line 89

If GCC Core already finished and output permissions failed at line 105, use [Resume Raider after line 105](#resume-raider-after-line-105) instead.

**Use this block for `HOLD — Raider workspace: 'input_digests'` after the AOCC correction.** The original driver stamped the rendered workspace before it read the missing manifest field. No solve had started at that point. A reported digest mismatch or changed overlay requires its own review.

**Copy this one block** from a clean Raider login Bash shell or tmux pane. Start in any directory with your usual site defaults. Keep the original `RAIDER_RUN` and any custom tool settings. No manual pull, session activation, earlier step or AOCC diagnostic is needed. The two code pins keep the original session and its verifier separately identifiable.

```bash
(
  set -eo pipefail
  umask 077
  export RAIDER_RUN="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  export RAIDER_RESUME_PIN=307d813e957be5ac9e0eb70b61b28fec19839a79
  export RAIDER_PIN=a9161ee6627ece8ea5b13641214a2847effeaedd
  export RAIDER_AOCC_RECOVERY=1
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $RAIDER_RUN = /* && -O $RAIDER_RUN && ! -L $RAIDER_RUN &&
     -s $RAIDER_RUN/catalog.json && -s $RAIDER_RUN/previous-session &&
     -z ${SPACK_ENV:-} && -z ${VIRTUAL_ENV:-} && -z ${CONDA_PREFIX:-} ]] ||
    { echo 'HOLD — check the saved Raider run and clean Bash login.'; exit 1; }
  saved="$RAIDER_RUN/aocc-410"
  original="$RAIDER_RUN/solve-$RAIDER_PIN"
  [[ $(stat -c %a "$RAIDER_RUN") == 700 && ! -L $saved && ! -L $original &&
     -s $saved/workspace.sha256 && -s $saved/trial-session.json &&
     -s $saved/catalog.json && -s $saved/correction.json &&
     -f $original/.git && $(git -C "$original" rev-parse HEAD) == "$RAIDER_PIN" &&
     -z $(git -C "$original" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the original AOCC solve checkout, session and stamp.'; exit 1; }
  guard="$RAIDER_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null ||
    { echo 'HOLD — existing guard or no write access. No second run started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  dir="$RAIDER_RUN/stack-content"
  tree="$RAIDER_RUN/solve-$RAIDER_RESUME_PIN"
  old=$(awk '$1=="stack-content" {print $2}' "$RAIDER_RUN/sources.txt")
  [[ $old == 822b2c1ca17f30e64f622a4a3c2c6bd88b2c9b52 && $(git -C "$dir" rev-parse HEAD) == "$old" &&
     -z $(git -C "$dir" status --porcelain --untracked-files=all) && ! -L $tree ]] ||
    { echo 'HOLD — check the retained Step 1 checkout.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$RAIDER_RESUME_PIN^{commit}" 2>/dev/null; then
    echo 'Getting the Raider workspace verifier'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  if [[ ! -e $tree ]]; then git -C "$dir" worktree add --detach "$tree" "$RAIDER_RESUME_PIN"; fi
  [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) == "$RAIDER_RESUME_PIN" &&
     -z $(git -C "$tree" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the pinned solve checkout.'; exit 1; }
  log=$(mktemp "$RAIDER_RUN/solve-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$tree/systems/raider/solve.sh" ) 2>&1 | tee -a "$log"
)
```

**What happens next.** The driver rechecks the retained session, catalog 003, compilers, local recipes, hardening inputs and original checksums. The earlier catalog 002 summary may appear during that check. The [verifier](verify-render.py) uses the same recorded Composer and original blueprint to render a temporary private comparison copy. It compares every file with the existing workspace, including all eight environment YAML files, then saves a separate record in `$RAIDER_RUN/aocc-410/render-verification.json`. These are current verification results. The original manifest remains unchanged. Existing malformed or mismatched digests stop the run.

After `separate verification recorded`, let the driver continue through GCC Core and the remaining environments. The final marker is **`raider-trial-002 | raider-catalog-003 | 8/8 verified`**. Keep the evidence directory with the verification record, provenance and lock checksums. There is no package fetch, installation or module publication.

**On interruption**, confirm the earlier process has stopped before repeating this same block. It checks the saved verification record and the original rendered files again. On a mismatch, preserve the workspace, receipt and private log. Do not edit the manifest, remove the checksum file or restart from Step 1.

## Start on the Raider login node

Use **one fresh Bash login** with the normal site defaults and `WORKDIR`. A clean tmux pane is fine. Leave the old CSE modules, Spack, virtual environments and Conda inactive. Start in any directory. Skip the in-place maintenance procedure in `UPDATE.md`.

**Copy the entire block once.** It pulls three public sources into a private trial directory. It selects the prior Raider session automatically when unique. If prompted, choose the old build trial. No old module exposure, current launcher, complete lock set or updated Miniforge installation is assumed. Sourcing the previous operator session can initialize its private cache directories. The old workspace, checkouts, packages, permissions and catalog remain in place.

The [launcher](start.sh) uses the existing local Inspector binary and Composer archive. It checks command availability and records tool digests. The Git pins specify the source checkouts and do not certify that earlier binaries were built from those commits. [Catalog preparation](prepare-catalog.py) runs Inspector's system probe on the login node and reuses all saved node definitions. It verifies that the full node records survived the merge unchanged. This does not attest to current compute or GPU node hardware.

```bash
(
  set -eo pipefail
  umask 077
  export RAIDER_RUN="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $RAIDER_RUN = /* && -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    { echo 'STOP — use a fresh Raider Bash login.'; exit 1; }
  mkdir -p "$RAIDER_RUN"
  [[ -O $RAIDER_RUN && -d $RAIDER_RUN && ! -L $RAIDER_RUN && $(stat -c %a "$RAIDER_RUN") == 700 ]] ||
    { echo 'STOP — use a private run directory owned by you.'; exit 1; }
  guard="$RAIDER_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null || { echo 'HOLD — check the existing run. No second probe started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  names=(stack-content stack-composer cluster-inspector)
  branches=(codex/cse-trial-closure-restart codex/recovery-hardening codex/simplified-render-plan)
  pins=(822b2c1ca17f30e64f622a4a3c2c6bd88b2c9b52 aa8e4ee20ed23f8dcc0a0bd62734c39d15e6c195 244810616d3725321a672bd0376422b54d8c4242)
  record=$(mktemp "$RAIDER_RUN/pins.XXXXXX")
  for i in "${!names[@]}"; do
    repo=${names[i]}
    pin=${pins[i]}
    dir="$RAIDER_RUN/$repo"
    url="https://github.com/ray12514/$repo.git"
    if [[ ! -e $dir && ! -L $dir ]]; then
      git -c credential.helper= clone --single-branch --branch "${branches[i]}" "$url" "$dir"
    fi
    [[ -d $dir/.git && ! -L $dir && $(git -C "$dir" remote get-url origin) == "$url" &&
       -z $(git -C "$dir" status --porcelain --untracked-files=all) ]] ||
      { echo "STOP — preserve and inspect the trial checkout for $repo."; exit 1; }
    if ! git -C "$dir" cat-file -e "$pin^{commit}" 2>/dev/null; then
      git -C "$dir" -c credential.helper= fetch --no-tags "$url" "refs/heads/${branches[i]}"
    fi
    if [[ ! -f $RAIDER_RUN/sources.txt ]]; then git -C "$dir" checkout --detach "$pin"; fi
    [[ $(git -C "$dir" rev-parse HEAD) == "$pin" ]] ||
      { echo "STOP — unexpected $repo revision."; exit 1; }
    printf '%s %s\n' "$repo" "$pin" >> "$record"
  done
  if [[ -e $RAIDER_RUN/sources.txt ]]; then
    cmp "$record" "$RAIDER_RUN/sources.txt"
  else
    mv "$record" "$RAIDER_RUN/sources.txt"
  fi
  log=$(mktemp "$RAIDER_RUN/catalog-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$RAIDER_RUN/stack-content/systems/raider/start.sh" ) 2>&1 | tee -a "$log"
)
```

### What to expect

A successful run ends with **`SUMMARY catalog=rendered nodes=reused`** and review fields. Keep the private log, actual prefix paths, profile, transcript and JSON evidence on Raider. Only the summary line is needed for triage. A completed catalog is a candidate for review. This block stops before workspace creation, solving, source intake, installation and publication.

- `locks` counts readable previous locks with resolved roots. `missing` counts expected lanes without a usable reference. Missing old locks do not prevent catalog creation. Do not regenerate anything in the old workspace.
- `history=legacy` means a historical catalog checksum was unavailable. Treat the new checksum as a current snapshot. Recover the old values and cross-check their origin before using them.
- `seed` compares the prior compiler used to build GCC with the retained and observed prefix, module sequence and language list. New GCC offers alone do not change the selection. If `review` appears, resolve that specific choice before generating values. Do not assume Blueback's GCC 12.3.
- `aocc` checks the provisional AOCC 4.1.0 record. Verify the actual driver and prefix before accepting a module name. Check `mpi_gaps` against the intended **built** MPI pairings and inspect the development interfaces for Slurm, UCX and libfabric.
- `overlay_deltas` counts changed or retained-only recipe directories. Inspect `baseline.json` for the complete comparison including new overlays and the older launcher's capabilities. Treat missing inventories as a review item. `spack=review` means confirm the installed Spack pin and local solver bootstrap before solving.
- The private run directory defaults to `$HOME/STACK_TESTING/raider-trial-002`. Its `catalog.json` identifies the restricted catalog, source pins, tools, retained workspace and probe evidence. Repeating the block with a valid receipt rechecks the recorded inputs. It will not refresh the same catalog in place.

### Tool recovery

If the automatic selection fails, use the applicable block below and then repeat **Start**. These settings affect the current shell only. Do not install with pip, load the trial modules or activate an old software stack for the probe.

**Missing saved session** — The usual path is under `$WORK_ROOT/operator-sessions/raider`, defaulting to `$HOME/STACK_TESTING/operator-sessions/raider`. For a different location, supply the reviewed existing file. If no session survives, recover the release paths from retained records before creating another one.

```bash
read -r -p 'Absolute path of the previous Raider activate.sh: ' RAIDER_SESSION
export RAIDER_SESSION
```

**Preparation Python unavailable** — Supply the absolute executable path from an existing approved Python 3.9+ installation with PyYAML. The preparation interpreter is separate from the Miniforge payload.

```bash
read -r -p 'Absolute path of the approved preparation Python executable: ' RAIDER_PYTHON
export RAIDER_PYTHON
```

**Inspector or Composer unavailable** — Enter the path for the affected tool. Leave the other field blank to keep its saved path. The [tool recovery instructions](../../pilots/cse-pilot/CONTROL-REFRESH.md#2-select-the-maintenance-tools-and-values) provide background. Do not apply a launcher refresh to the old workspace.

```bash
read -r -p 'Approved cluster-inspector executable, or Enter: ' RAIDER_INSPECTOR
read -r -p 'Approved stack-composer.pyz, or Enter: ' RAIDER_COMPOSER
export RAIDER_INSPECTOR RAIDER_COMPOSER
```

**Catalog collision, digest mismatch or active guard** — Preserve the existing files. Check the private log and earlier operation first. Never delete a guard while a worker may still be active. A changed catalog needs a new reviewed release identity. Do not overwrite a partial or unrecognized release.

## Step 2 Verify providers and concretize

**Start here after the first summary reports a rendered catalog, eight retained locks, zero missing lanes, zero overlay deltas, zero MPI gaps and a checked Spack pin.** This step handles `history=legacy`, `seed=review` and `aocc=review`. You do not need to run the generic restart procedure. Keep the old workspace and Step 1 directory intact.

Use a clean Raider login Bash shell, preferably in tmux, with your usual site defaults. Use the original `RAIDER_RUN` if you set one. If you specified custom preparation tools in Step 1, retain those same settings. Leave the old CSE environment, Conda and Spack inactive. **Copy this single block.** It fetches just the pinned workflow from the public code repository and verifies the existing receipt. No new Inspector discovery, catalog rendering, recipe downloads or package builds occur.

The [provider checks](solve.py) compare GCC 12.2.1 and AOCC 4.1.0 against the actual language-provider edges in the retained locks, check canonical prefixes, load each recorded module chain in a separate subshell and query the recorded drivers. Different profile fields alone do not establish a compiler change. Check the paths, module lists and banners on Raider.

**At the review prompt**, enter `REVIEWED` only if the two displayed compiler installations and module chains are the approved ones. Enter alone stops before workspace creation. This records a current operator decision because historical catalog digests were unavailable. The old records stay unchanged. If the old session and values lack a build job count, enter the approved Raider count when prompted.

```bash
(
  set -eo pipefail
  umask 077
  export RAIDER_RUN="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  export RAIDER_PIN=b1354bc84abce7a5ab900a514353bbcc3e129373
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $RAIDER_RUN = /* && -O $RAIDER_RUN && ! -L $RAIDER_RUN &&
     -s $RAIDER_RUN/catalog.json && -s $RAIDER_RUN/previous-session &&
     -z ${SPACK_ENV:-} && -z ${VIRTUAL_ENV:-} && -z ${CONDA_PREFIX:-} ]] ||
    { echo 'HOLD — check the saved Raider run and clean Bash login.'; exit 1; }
  guard="$RAIDER_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null ||
    { echo 'HOLD — existing guard or no write access. No second run started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  dir="$RAIDER_RUN/stack-content"
  tree="$RAIDER_RUN/solve-$RAIDER_PIN"
  old=$(awk '$1=="stack-content" {print $2}' "$RAIDER_RUN/sources.txt")
  [[ $old == 822b2c1ca17f30e64f622a4a3c2c6bd88b2c9b52 && $(git -C "$dir" rev-parse HEAD) == "$old" &&
     -z $(git -C "$dir" status --porcelain --untracked-files=all) && ! -L $tree ]] ||
    { echo 'HOLD — check the retained Step 1 checkout.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$RAIDER_PIN^{commit}" 2>/dev/null; then
    echo 'Getting the pinned Raider solve scripts'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  if [[ ! -e $tree ]]; then git -C "$dir" worktree add --detach "$tree" "$RAIDER_PIN"; fi
  [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) == "$RAIDER_PIN" &&
     -z $(git -C "$tree" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the pinned solve checkout.'; exit 1; }
  log=$(mktemp "$RAIDER_RUN/solve-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$tree/systems/raider/solve.sh" ) 2>&1 | tee -a "$log"
)
```

### Recover the Raider AOCC catalog

Already stopped at line 89 with `input_digests`? Go to [Resume Raider after line 89](#resume-raider-after-line-89).

**Use this block in place of Step 2** when the diagnostic below reports `old=4.1.0 exact=0 same_prefix=4.1.6,4.2.0`, the module loaded, all three paths matched, all three drivers responded and `product=4.1.0`. Clang 16.0.3 and AOCC 4.1.0 describe different parts of the same compiler banner. The two other catalog labels point to the retained directory. This check makes no assumption about installations elsewhere.

**Copy the single block below** into the same clean Raider login Bash or tmux pane with site defaults. Keep the Step 1 directory, the same `RAIDER_RUN` and any tool overrides. No separate pull, environment activation, module swap, new node probes or rerun of Step 1 is needed. Leave CSE, Conda, virtual environments and Spack inactive.

The [recovery helper](recover-aocc.py) rechecks all four AOCC locks, the active drivers and the product banner. It preserves catalog 002 and replaces only the two conflicting labels at that prefix in a separate profile. It records and excludes site MPI entries tied to those labels without assigning those binaries to another compiler. Both trial MPI lanes still request source builds of Open MPI 4.1.8. Inspector verifies the profile and Composer renders **raider-catalog-003** with the saved node definitions. The hold occurred before a new session or workspace existed, so the trial stays **raider-trial-002**. The helper stops if it finds a conflicting prior attempt.

**At the prompt**, confirm the displayed GCC 12.2.1 and AOCC 4.1.0 paths and module chains against the approved installations. Type `REVIEWED` only if they match. The legacy baseline lacks historical digests. If prompted for a job count, use the approved Raider value. The workflow continues through workspace creation, GCC Core and all eight locks. It stops before source intake, builds and module exposure.

```bash
(
  set -eo pipefail
  umask 077
  export RAIDER_RUN="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  export RAIDER_PIN=a9161ee6627ece8ea5b13641214a2847effeaedd
  export RAIDER_AOCC_RECOVERY=1
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $RAIDER_RUN = /* && -O $RAIDER_RUN && ! -L $RAIDER_RUN &&
     -s $RAIDER_RUN/catalog.json && -s $RAIDER_RUN/previous-session &&
     -z ${SPACK_ENV:-} && -z ${VIRTUAL_ENV:-} && -z ${CONDA_PREFIX:-} ]] ||
    { echo 'HOLD — check the saved Raider run and clean Bash login.'; exit 1; }
  guard="$RAIDER_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null ||
    { echo 'HOLD — existing guard or no write access. No second run started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  dir="$RAIDER_RUN/stack-content"
  tree="$RAIDER_RUN/solve-$RAIDER_PIN"
  old=$(awk '$1=="stack-content" {print $2}' "$RAIDER_RUN/sources.txt")
  [[ $old == 822b2c1ca17f30e64f622a4a3c2c6bd88b2c9b52 && $(git -C "$dir" rev-parse HEAD) == "$old" &&
     -z $(git -C "$dir" status --porcelain --untracked-files=all) && ! -L $tree ]] ||
    { echo 'HOLD — check the retained Step 1 checkout.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$RAIDER_PIN^{commit}" 2>/dev/null; then
    echo 'Getting the pinned Raider solve scripts'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  if [[ ! -e $tree ]]; then git -C "$dir" worktree add --detach "$tree" "$RAIDER_PIN"; fi
  [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) == "$RAIDER_PIN" &&
     -z $(git -C "$tree" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the pinned solve checkout.'; exit 1; }
  log=$(mktemp "$RAIDER_RUN/solve-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$tree/systems/raider/solve.sh" ) 2>&1 | tee -a "$log"
)
```

**Success** is `raider-trial-002 | raider-catalog-003 | 8/8 verified`. Keep the private log, the printed solve evidence and `$RAIDER_RUN/aocc-410/` with the correction record, profile and receipt. The original Step 1 summary still refers to 002 when rechecked. If interrupted, follow [Step 2 results and recovery](#step-2-results-and-recovery) and repeat **this recovery block** with the original run directory. Do not point `RAIDER_RUN` at its child or retry the original 002 solve.

### Check AOCC on Raider

**If Step 2 stopped at `aocc@4.1.0 needs one exact compiler scope`, stay in your current Raider Bash login.** Leave the site's default compiler modules loaded. No Git pull, new probe, workspace change or solve is needed.

**Quick check of the current shell.** The Raider compiler commands are `clang` for C, `clang++` for C++ and `flang` for Fortran. Look for the AOCC product release in the Clang banner. The LLVM or Clang frontend number is a separate version. Check the resolved paths too, since another Clang can appear first on PATH.

```bash
(
  module list 2>&1
  for name in clang clang++ flang; do
    path=$(type -P "$name") || { echo "$name missing from PATH"; continue; }
    printf '\n%s resolves to %s\n' "$name" "$path"
    "$path" --version 2>&1 | head -n 3
  done
)
```

**Compare with the saved trial.** Use the block below once to check whether all four previous AOCC lanes agree, which new profile records share that installation and whether the same drivers are active. It checks the saved digests, tries the historical module chain inside a subshell and queries the three retained driver paths. The parent shell stays unchanged. Keep module names, logs, paths and host details on Raider. Only the last `AOCC_STATUS` line is needed for triage.

```bash
(
  set -eo pipefail
  run="${RAIDER_RUN:-$HOME/STACK_TESTING/raider-trial-002}"
  [[ -d $run && -O $run && ! -L $run && -s $run/catalog.json && ! -L $run/catalog.json &&
     -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    { echo 'HOLD — check the saved Raider run and use a clean Bash login.'; exit 1; }
  reader=$(type -P python3 || type -P python3.11 || type -P python3.12)
  py=$("$reader" -I -B -S -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["python"])' "$run/catalog.json")
  [[ $py = /* && -x $py && -f $py ]] || { echo 'HOLD — check saved Python.'; exit 1; }
  report=$("$py" -B - "$run" <<'PY'
import hashlib, json, re, sys
from pathlib import Path
import yaml

run = Path(sys.argv[1])
record = json.loads((run / "catalog.json").read_bytes())
base = record["baseline"]
cat = Path(record["catalog"])
def check(ok, message):
    if not ok:
        sys.exit("HOLD — " + message)

def digest(root):
    h = hashlib.sha256()
    for p in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(p.relative_to(root).as_posix().encode() + b"\0")
        h.update(p.read_bytes() + b"\0")
    return "sha256:" + h.hexdigest()

def read(p):
    return yaml.safe_load(p.read_bytes())

def show(*args):
    print(*args, file=sys.stderr)

check(record["trial"] == "raider-trial-002" and record["release"] == "raider-catalog-002"
      and digest(cat) == record["catalog_digest"], "Check the catalog receipt.")
seen = set()
for lane in ("core", "common", "serial", "mpi-openmpi"):
    key = "aocc/" + lane
    raw = (Path(base["workspace"]) / "environments" / key / "spack.lock").read_bytes()
    check(hashlib.sha256(raw).hexdigest() == base["locks"][key], "Reference changed in " + key)
    nodes = json.loads(raw)["concrete_specs"]
    providers = {e["hash"] for n in nodes.values() if not n.get("external")
                 for e in n.get("dependencies", [])
                 if {"c","cxx","fortran"}.intersection(e.get("parameters", {}).get("virtuals", []))
                 and nodes[e["hash"]]["name"] == "aocc" and nodes[e["hash"]].get("external")}
    check(len(providers) == 1, "Check the historical provider in " + key)
    n = nodes[providers.pop()]
    ext = n["external"]
    path = ext.get("path") or ext.get("prefix") or ""
    check(Path(path).is_absolute(), "Missing historical AOCC prefix")
    seen.add((str(n["version"]), str(Path(path).resolve()), tuple(ext.get("modules") or [])))
for entry in sorted(seen):
    show("Retained AOCC version, path and module chain", entry)
check(len(seen) == 1, "The four retained lanes disagree. Review before selecting any compiler.")
version, prefix, modules = seen.pop()
check(re.fullmatch(r"[0-9]+(?:\.[0-9]+)*",version) and "\n" not in prefix, "Unexpected retained identity")
manifest = read(cat / "manifest.yaml")
offers = [row for row in manifest["scopes"] if row.get("kind") == "compiler" and row["name"] == "aocc"]
matches = []
profile = read(cat / "profile.yaml")
for row in profile.get("compiler_providers", []):
    if row["name"] != "aocc":
        continue
    name = str(row["version"])
    where = row.get("prefix") or ""
    same = bool(where) and str(Path(where).resolve()) == prefix
    if same and re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", name):
        matches.append(name)
    show("Current AOCC", name, where, row.get("modules") or [], "same prefix" if same else "different prefix")
show("Manifest AOCC versions", [str(s["version"]) for s in offers])
exact = sum(str(s["version"]) == "4.1.0" for s in offers)
if not modules and version == "4.1.0":
    modules = ("amd/aocc/4.1.0",)
    show("No chain in the locks. Testing the historical Raider module name only.")
check(all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+._/@:-]*", m) for m in modules), "Review module names locally")
print("old=" + version, "exact=" + str(exact), "same_prefix=" + (",".join(sorted(set(matches))) or "none"))
print(prefix)
for module in modules:
    print(module)
PY
)
  lines=()
  while IFS= read -r line; do lines+=("$line"); done <<< "$report"
  prefix="${lines[1]}"
  chain=("${lines[@]:2}")
  baseline=0
  for name in clang clang++ flang; do
    path=$(type -P "$name" || true)
    if [[ -n $path && $path -ef "$prefix/bin/$name" ]]; then baseline=$((baseline+1)); fi
  done
  (
    state=none
    if (( ${#chain[@]} )); then
      if ! type module >/dev/null 2>&1; then
        state=uninitialized
      elif module load "${chain[@]}" >&2; then
        state=loaded
      else
        state=failed
      fi
    fi
    count=0
    matched=0
    product=unknown
    for name in clang clang++ flang; do
      exe="$prefix/bin/$name"
      [[ -x $exe && -f $exe ]] || continue
      path=$(type -P "$name" || true)
      if [[ -n $path && $path -ef $exe ]]; then matched=$((matched+1)); fi
      if out=$("$exe" --version 2>&1); then
        count=$((count+1))
        printf '%s %s\n' "$name" "${out%%$'\n'*}"
        if [[ $name == clang && $out =~ [Aa][Oo][Cc][Cc][^0-9]*([0-9]+(\.[0-9]+)+) ]]; then
          product="${BASH_REMATCH[1]}"
        fi
      fi
    done
    echo "AOCC_STATUS ${lines[0]} initial=$baseline/3 module=$state matched=$matched/3 drivers=$count/3 product=$product"
  )
)
```

- `old` is the provider version from the four previous locks. `exact` counts literal 4.1.0 compiler scopes in the new manifest. `same_prefix` lists new profile versions resolving to the previous installation.
- `initial` counts matching driver paths before loading anything. `matched` counts matches after the module attempt. `drivers` counts retained executables that answered the version query. `product` comes from an explicit AOCC release in the retained Clang banner. A missing release tag gives `unknown`.
- If `old=4.1.0`, `exact=0`, all three paths match and `product=4.1.0`, check for `same_prefix=4.1.6,4.2.0`. If the module loaded and all three drivers responded with that path match, [recover the Raider AOCC catalog](#recover-the-raider-aocc-catalog). Otherwise keep the hold. A matching path alone does not prove the product version. If the product, prefix or chain differs, keep the hold and review the site selection.
- Preserve the original catalog and receipt. Do not rename a scope, replace an existing catalog, use a different compiler or retry the unchanged solve to resolve this hold.

### Step 2 results and recovery

- **`GCC Core seed and lock hardening passed`** means the first checkpoint cleared. Let the [driver](solve.sh) continue automatically. GCC 12.2.1 bootstraps managed GCC 12.5.0. Both GCC and AOCC request their own built Open MPI 4.1.8. The managed GCC root carries explicit flags and the remaining closure rules use Raider's own eight reference locks.
- **`raider-trial-002 | raider-catalog-002 | 8/8 verified`** is the original completion marker. The AOCC recovery finishes with `raider-trial-002 | raider-catalog-003 | 8/8 verified`. Keep the printed evidence directory, especially `changes.json`, `locks.sha256` and `provenance.json`. Review all changed externals and source requirements before intake. Lock verification alone cannot establish compile or link behavior.
- **Missing or ambiguous provider, changed prefix, driver mismatch or missing common target** — Stop and compare the printed catalog offers, retained lock evidence and module chain locally. Do not switch to the highest GCC version, replace AOCC with another installation, or use a site MPI as a workaround. Keep paths and logs private. The first hold category and affected compiler are sufficient for triage.
- **No candidate passed recipe admission** — Use the optional block below to point to the previously admitted local Spack packages checkout, then repeat the same solve block (original or AOCC recovery). It still must pass the exact Git origin, revision and clean-checkout checks. No package download is required for this check.
- **Interrupted run** — Check the original tmux host and the latest private `solve-run.*` log. Leave an active guard alone. Once the prior job is confirmed stopped and any failure is resolved, repeat the same solve block (original or AOCC recovery) to verify the existing session and reuse completed locks. Preserve a partial render without a receipt for review. Do not rerun the catalog launcher or edit locks to clear an error.

```bash
read -r -p 'Absolute path of the admitted local Spack package checkout: ' RAIDER_BUILTIN
export RAIDER_BUILTIN
```

## Remaining trial milestones

The [general trial procedure](../../pilots/cse-pilot/TRIAL-RESTART-DRAFT.md) is background. Steps 1 and 2 above cover the first two milestones for this Raider attempt. Continue to source review only after the final verification marker.

1. **Prepare the new restricted workspace.** Use `raider-trial-002` with `raider-catalog-002`, the current CSE Build, group permission controls and approved Miniforge 26.9.4-1. Verify local pinned Spack recipes and bootstrap state. Reconcile retained AOCC and GCC corrections, including the HDF5 parallel Fortran module-directory patch. Preserve previous overlays and document each disposition. Leave old installation and public paths untouched.
2. **Resolve all eight lanes.** Target managed GCC 12.5.0 and reviewed external AOCC 4.1.0. Build Open MPI 4.1.8 separately for each compiler. The historical site MPI paired with AOCC 4.0.0 is unsuitable for this pairing. Check Core, Common, Serial and MPI for each family. When prior locks are incomplete or compiler coordinates change, use a separate reference solve with the verified new inputs to inventory eligible builds. Compare the actual seed edges and managed GCC flags in GCC Core first. Do not import Blueback's recovery coordinates. Verify every hardening requirement and archive all lock digests and provider differences before intake.
3. **Prefetch and build.** Use CSE Build for source intake and retain the per-environment receipts. Review source changes, checksums and local availability before compute builds. Record the actual network restrictions. Hold parallel runtime tests for the allocated post-build session.
4. **Stage modules and test.** Generate both compiler entrances, lane selectors and package modules in the restricted release. Test as a clean consumer. Derive the test matrix from the actual Serial and MPI roots, covering serial functionality, both Open MPI pairings across two nodes and applicable parallel HDF5 and FFTW operations. Check effective hardening on compiled roots and dependencies, recording externals and prebuilt payloads separately.
5. **Promote only after acceptance.** Review build evidence, tests, permissions, SBOM and release membership. Follow the approved signing and publication process. A working staged module tree does not mean a release has been published.

Raider is first among the remaining systems. Apply the same discovery approach to Wheat next and Fran last, preserving each system's compiler choices and approved intake route.
