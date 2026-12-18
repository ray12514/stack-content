# Trial 002 fetch and builder handoff

**Already prepared for Trial 002?** When the workspace is idle, use [Update both CMake versions](TRIAL-002-CMAKE.md#update-both-cmake-versions) before your next Core install. It works without a previous failure. Section 1 checks the original solve evidence and is not the reentry point after a recipe change.

**Team builds on Blueback, Raider, Fran and Wheat** — With other writers stopped, the original owner runs the single Bash block in **1. Enable login and compute builds** from a clean login on each system with eight verified locks. Enter just the system name. The block admits a shared read-only checkout of the pinned builtin recipes before running the launcher. Keep the original checkout available for this first copy. See [Shared recipe repair](#shared-recipe-repair).

**Fran owner stopped at Errno 13 in `.recipe-…/checkout/.git/objects/pack/pack-….rev`?** Stop other writers and use the single block in **1. Enable login and compute builds** from a clean login. Enter `fran`. Check for controls commit `d84ea6f`. No manual repair, new solve or forced refetch is needed. The .recipe directory was temporary. Leave the saved checkout, locks, permissions and source cache intact.

**Fran stopped at “detected dubious ownership” under tools?** The original owner repeats **1** with `fran` once, even if the previous handoff passed. Wait for the new `restricted/recipes/spack-packages/<commit>` location, eight unchanged locks and eight valid receipts. Then the teammate repeats the two login checks in the same workspace. No global Git configuration change or new solve is needed.

**Builder handoff** — Every site produces a private, ready-to-copy email with the actual workspace path. Send only that message internally. Each builder uses their own login and the shared launcher. Wait for both receiving account checks and **2. Review the VCS archive warning** before authorizing installation. **3** gives a deeper access check.

**First-time setup starts at Section 1 once the eight locks are verified.** Run the same owner block on each system and enter its name. It checks the shared workspace, enables login and compute builds, corrects both Foundation views and checks source intake. It sets shared Spack as the default with no silent fallback to a personal checkout. It also handles the native CCE selector on Blueback and Fran automatically. No separate Cray block is needed.

| System | Trial 002 CMake status | Next action |
|---|---|---|
| Raider | GCC Core diagnostic reported on CMake 3.31.12 | Update both versions when idle. Review the retry. |
| Fran | GCC Core diagnostic also reported | Use the same update in Fran's workspace when idle. |
| Blueback | Preventive coverage in the seed-recovery workspace | Leave an active build alone. Update when idle. |
| Wheat | Preventive coverage once accessible | Complete initial setup, then check both versions before building. |

**What changes on Fran.** Section 1 stages the merged Foundation settings and checks both Core views' configuration. It updates the native CCE MPI selector, enables login and compute builds and runs the permissions handoff. Installation generates restricted views and package modules. This step does not publish the compiler entrances, qualify MPI launchers or change the provider, package roster or lockfiles.

**Spack selection.** With no option, `cse-build` uses the recorded shared checkout. If that runtime is missing or fails verification, stop and check it with the owner. Explicit `--spack-mode auto` first considers a matching checkout inherited from a prepared CSE shell, then the original recorded checkout, then the workspace preference or local selection. This uses current environment variables and recorded paths. It does not search PATH for arbitrary Spack installations or remember another login. Explicit `--spack-mode local` selects the builder's approved personal checkout for that invocation.

**Where the sources come from.** Each operator session points to its own configured restricted source cache. Earlier trials can supply archives when they use that same location. No manual copy from Fran is needed up front. Each environment still needs a successful receipt for its own current inputs. Spack can retrieve missing archives during authorized login intake. A receipt records successful intake and cannot establish that every archive was a cache hit or that every file is still present. Do not copy receipts between workspaces.

**Already ran an earlier Section 1?** Repeat the block below once while idle to check the shared recipe checkout and generate the team email. It preserves valid receipts and skips a current CCE selector. If the Core manifests changed, expect renewed intake for those two environments, even when archives are cached. No reconcretization, install or publication occurs here.

**Returning after a disconnect or moving nodes?** Once this handoff is complete and intake is clear, go to **4**. Read **5** before leaving a running build. The same workspace supports login and compute builds where site rules allow. The context selects staging. It cannot submit a job or guarantee network isolation.

## 1. Enable login and compute builds

In a clean Bash login on the target system, use the original owner account and the original `WORK_ROOT` if customized. Stop other writers to the workspace and shared caches. Finish interrupted resume or overlay recovery first. If either Core is installed, read [the module map](FOUNDATION-AND-MODULES.md) before continuing. The block uses a separate pinned checkout and leaves original checkouts, solve evidence, overlays and installed packages in place. Keep logs and site paths private.

```bash
(
  set -eo pipefail
  umask 077
  stop() { printf 'HOLD — %s\n' "$*" >&2; exit 1; }
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] || stop 'Use a clean login Bash shell.'
  read -r -p 'Current system (fran, blueback, raider, wheat; append -refetch only to retry a failed fetch): ' site </dev/tty
  retry=no
  if [[ $site == *-refetch ]]; then site=${site%-refetch}; retry=yes; fi
  case "$site" in
    fran) display=Fran; platform=CCE ;;
    blueback) display=Blueback; platform=CCE ;;
    raider) display=Raider; platform=AOCC ;;
    wheat) display=Wheat; platform=Intel ;;
    *) stop 'Check the system name.' ;;
  esac
  release="$site-trial-002"
  session="${WORK_ROOT:-$HOME/STACK_TESTING}/operator-sessions/$site/$release/activate.sh"
  [[ -f $session && -O $session && ! -L $session ]] || stop "Check the original operator session at $session"
  source "$session"
  set -eo pipefail
  umask 077
  [[ $SYSTEM_NAME == "$site" && $TRIAL_RELEASE == "$release" && $CSE_HARDENING_SCOPE == closure &&
     $CSE_TRIAL_ROOT = /* && $CSE_RESTRICTED_ROOT == "$CSE_TRIAL_ROOT/restricted" &&
     $BUILD_EVIDENCE == "$CSE_RESTRICTED_ROOT/evidence/$site/$release" ]] || stop 'Wrong session or restricted roots.'
  parent="$CSE_RESTRICTED_ROOT/workspaces/$site/initial-conversion-trials"
  [[ $BUILD_WORKSPACE == "$parent/$release" ]] || stop 'Unexpected original workspace.'
  if [[ $site == blueback ]]; then
    export BUILD_WORKSPACE="$parent/seed-recovery/$release"
    export BUILD_VALUES="$BUILD_EVIDENCE/seed-recovery/cse-trials-build-values.yaml"
    [[ -s $BB_RUN/seed-workspace.sha256 ]] || stop 'Check the original Blueback seed-recovery record.'
    sha256sum -c "$BB_RUN/seed-workspace.sha256"
  fi
  [[ -d $BUILD_WORKSPACE && ! -L $BUILD_WORKSPACE && -x $CSE_PYTHON ]] || stop 'Check the verified workspace and preparation Python.'
  cd "$BUILD_WORKSPACE"
  [[ -x ./cse-build && -s workspace-manifest.yaml && -s scripts/workspace-build.py ]] || stop 'Missing workspace files.'
  grep -Fq 'source_fetch_receipt "$environment" check' cse-build || stop 'Unexpected launcher policy.'
  if [[ $site == wheat ]]; then
    platforms=(environments/intel*/core/spack.lock)
    [[ ${#platforms[@]} == 1 && -s ${platforms[0]} ]] || stop 'Check the recorded Intel compiler family.'
    intel=${platforms[0]#environments/}
    intel=${intel%%/*}
    locks=(environments/{gcc,"$intel"}/{core,common,serial,mpi-openmpi}/spack.lock)
  elif [[ $site == raider ]]; then
    locks=(environments/{gcc,aocc}/{core,common,serial,mpi-openmpi}/spack.lock)
  else
    locks=(environments/{gcc,cce}/{core,common,serial,mpi-cray-mpich}/spack.lock)
  fi
  found=(environments/*/*/spack.lock)
  [[ ${#found[@]} == 8 ]] || stop 'Expected eight existing locks. Do not solve here.'
  for lock in "${locks[@]}"; do
    [[ -s $lock && ! -L $lock ]] || stop "Missing or linked $lock"
  done
  private=$(mktemp -d "${WORK_ROOT:?}/$release-intake.XXXXXX")
  echo "Private evidence $private"
  sha256sum "${locks[@]}" | LC_ALL=C sort > "$private/locks.sha256"
  prior=
  for evidence in "$BUILD_EVIDENCE"/{solve,handoff}.*; do
    [[ -d $evidence && ! -L $evidence && -s $evidence/locks.sha256 && -s $evidence/provenance.json ]] || continue
    if LC_ALL=C sort "$evidence/locks.sha256" | cmp -s - "$private/locks.sha256"; then prior=$evidence; break; fi
  done
  [[ -n $prior ]] || stop 'No completed solve evidence matches these eight locks. Check the workspace selection.'
  printf '%s\n' "$prior" > "$private/solve-evidence"
  echo "System $site | workspace $PWD | group $CSE_GROUP"
  pin=d84ea6fe233ad7d75c31e6165627bcf0ea6d455c
  dir="$WORK_ROOT/context-controls-$pin"
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  if [[ ! -e $dir && ! -L $dir ]]; then
    echo 'Getting pinned launcher controls from public stack-content'
    git -c credential.helper= clone --no-checkout --single-branch --branch codex/cse-trial-closure-restart \
      https://github.com/ray12514/stack-content.git "$dir"
    git -C "$dir" checkout --detach "$pin"
  fi
  [[ -O $dir && ! -L $dir && -d $dir/.git && ! -L $dir/.git ]] || stop 'Check the separate controls checkout.'
  actual=$(git -C "$dir" rev-parse HEAD)
  changes=$(git -C "$dir" status --porcelain --untracked-files=all)
  [[ $actual == "$pin" && -z $changes ]] || stop 'Keep changed checkout for review. Use the exact pinned controls.'
  echo "Controls commit $pin" | tee "$private/context-update.log"
  "$CSE_PYTHON" -B "$dir/pilots/cse-pilot/scripts/enable-trial-build-contexts.py" \
    --workspace "$PWD" --evidence "$prior" --foundation --apply 2>&1 | tee -a "$private/context-update.log"
  grep -Fxq 'readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' cse-build || stop 'Launcher admission failed.'
  grep -Fxq '# CSE merged Foundation v1' cse-build || stop 'Foundation controls missing.'
  grep -Fxq 'REQUESTED_SPACK_MODE="shared"' cse-build || stop 'Shared Spack must be the launcher default.'
  sha256sum -c "$private/locks.sha256"
  echo 'Checking the versioned recipe store under restricted/recipes/spack-packages'
  echo "Recipe staging log $private/recipe-update.log"
  "$CSE_PYTHON" -B "$dir/pilots/cse-pilot/scripts/enable-trial-build-contexts.py" \
    --workspace "$PWD" --evidence "$prior" --share-recipes --apply 2>&1 | tee "$private/recipe-update.log"
  sha256sum -c "$private/locks.sha256"
  ./cse-build login status > "$private/status.log" 2>&1 || { tail -n 12 "$private/status.log"; stop 'Check status.log.'; }
  ./cse-build login permissions 2>&1 | tee "$private/control-permissions.log"
  ./cse-build login verify 2>&1 | tee "$private/before-fetch.log"
  need=()
  for lock in "${locks[@]}"; do
    lane=${lock#environments/}
    lane=${lane%/spack.lock}
    receipt_log="$private/${lane//\//-}.previous"
    if [[ $retry == yes || ! -s .cse-source-fetch/$lane/receipt.json ]]; then
      need+=("$lane")
    elif ! "$CSE_PYTHON" -B scripts/workspace-build.py fetch-receipt --workspace "$PWD" \
      --environment "$lane" --mode check --source-cache "$CSE_RESTRICTED_ROOT/cache/source" > "$receipt_log" 2>&1; then
      if grep -Fq 'does not match current lock, cache or inputs' "$receipt_log"; then
        need+=("$lane")
      else
        cat "$receipt_log"
        stop 'Review the existing receipt and retained source log before renewed intake.'
      fi
    fi
  done
  echo "Source cache $CSE_RESTRICTED_ROOT/cache/source"
  echo "Valid receipts retained $((8 - ${#need[@]}))/8 | environments requiring intake ${#need[@]}"
  if [[ ${#need[@]} == 8 ]]; then
    ./cse-build login fetch 2>&1 | tee "$private/fetch.log"
  else
    for lane in "${need[@]}"; do
      ./cse-build login fetch --environment "$lane" 2>&1 | tee "$private/${lane//\//-}.fetch"
    done
  fi
  case "$site" in
    blueback|fran)
      echo 'Checking the native CCE MPI selector against the locked Cray MPICH provider'
      "$CSE_PYTHON" -B "$dir/pilots/cse-pilot/scripts/refresh-cray-selector.py" \
        --workspace "$PWD" --apply 2>&1 | tee "$private/selector-update.log"
      ;;
    raider|wheat)
      echo 'OpenMPI workspace | no Cray selector required'
      ;;
  esac
  echo 'Checking shared permissions with all other writers stopped'
  ./cse-build login permissions 2>&1 | tee "$private/permissions.log"
  ./cse-build login verify 2>&1 | tee "$private/verify.log"
  sha256sum -c "$private/locks.sha256"
  warnings=0
  for lock in "${locks[@]}"; do
    lane=${lock#environments/}
    lane=${lane%/spack.lock}
    "$CSE_PYTHON" -B scripts/workspace-build.py fetch-receipt --workspace "$PWD" \
      --environment "$lane" --mode check --source-cache "$CSE_RESTRICTED_ROOT/cache/source"
    echo "Receipt OK $lane"
    log=".cse-source-fetch/$lane/fetch.log"
    if grep -Ein -B 4 -A 3 'instead of version control|lacks a tree hash' "$log" > "$private/${lane//\//-}.warnings"; then
      echo "VCS archive review $lane"
      warnings=$((warnings+1))
    else
      [[ $? == 1 ]] || stop 'Could not inspect the fetch log.'
    fi
  done
  sha256sum -c "$private/locks.sha256" >/dev/null
  if (( warnings )); then echo "REVIEW — check the private *.warnings files and the source intake records before installation."; fi
  echo "Foundation manifests merged | contexts enabled: login and compute"
  echo "Review tools $dir/pilots/cse-pilot/scripts"
  echo "Preparation Python $CSE_PYTHON"
  echo "Operator Spack checkout $SPACK_ROOT"
  echo "cse-build default: shared Spack"
  echo "For a mock use the isolated tools and a preparation Python with PyYAML and Jinja2."
  echo "CHECKED $release | 8/8 locks unchanged | 8/8 fetch receipts | VCS warning lanes=$warnings"
  echo "Shared workspace $PWD"
  echo "Builder group $CSE_GROUP"
  echo "Private evidence $private"
  {
    printf -v email_ws '%q' "$PWD"
    cat > "$private/$site-builder-email.txt" <<CSE_BUILDER_EMAIL
Subject: $display Trial 002 – first CSE build

Hi,

Please use the existing $display workspace below. CSE Build selects our shared Spack automatically and uses your own WORKDIR for staging. You don't need to load Spack, source my environment or create a workspace.

First, log in to $display with a clean Bash shell under your own account and run:

cd -- $email_ws &&
./cse-build login verify &&
./cse-build login status

If both checks pass, let me know. Please wait for my go-ahead before installing so we have just one person writing to the workspace.

Once I give you the go-ahead, get a compute allocation and open a shell on the allocated node. Start with GCC Core:

cd -- $email_ws &&
./cse-build compute install --environment gcc/core

If that finishes successfully, continue in the same directory:

./cse-build compute install &&
./cse-build compute status

This continues through the GCC and $platform environments and reuses completed installs. Please let me know when it finishes.

If anything fails, stop there and send me the environment, package, first error and log location. Please leave the workspace, locks and cache as they are. I'll handle any configuration changes and module publication.

Thanks,
Ravon
CSE_BUILDER_EMAIL
    echo "Private email draft (not sent): $private/$site-builder-email.txt"
    cat "$private/$site-builder-email.txt"
  }
)
```

**Already installed Core packages?** Follow [Regenerate installed Core views](FOUNDATION-AND-MODULES.md#regenerate-installed-core-views) after intake clearance. For unfinished Core builds continue with **4** and let install regenerate the views.

Expect **8/8 locks unchanged** and **8/8 fetch receipts**. A failed check stops the block. Record the printed workspace path and group. For each system, send only the email printed after the checks in the approved internal channel. The group is recorded for the owner to troubleshoot access. Keep operator sessions, personal bootstrap state, signing material and private log directories with their owner.

- **Missing or changed solve evidence** — Verify the selected session and original completed run. Preserve both Blueback renders. Do not generate new locks to repair this check.
- **Permissions error** — The affected owner runs `./cse-build login permissions` from the verified shared workspace with writers stopped. Repeat **1**. Do not change ownership, open private directories or run a recursive chmod.
- **Failed source intake** — Inspect the first failure in the private log. After correcting the origin or mirror issue repeat **1**. Append `-refetch` to the system name, for example `raider-refetch`. Existing source caches remain in place.
- **CCE selector hold** — Keep the completed source intake. Check `selector-update.log` in the printed private directory. Compare the CCE MPI lock, the versioned catalog module and the existing selector. Preserve local changes. Resolve the mismatch and repeat **1** with the normal system name. The selector transaction is independent of the launcher and Core update. Use its own record for [rollback](FOUNDATION-AND-MODULES.md#regenerate-installed-core-views).
- **Launcher hold** — Inspect `context-update.log` in the printed private directory. The original owner must run the update between operations. The prior launcher and changed Core manifests, digest change and transaction record stay in the restricted workspace under `.cse-control-refresh`. Retain the original independent render proof. After the change use this handoff for retries. Earlier solve steps expect the original launcher and can flag the intentional change.

### Shared recipe repair

The workspace owns the recipe selection. Its launcher and `configs/common/repos.yaml` bind the same full Git commit to the same directory. Workspaces with the same approved pin can reuse a read-only checkout. A new revision gets a separate directory. Never update another workspace's revision in place. Keep Spack in tools, reviewed overlays in the workspace and the builtin recipe store beside the workspaces.

Earlier templates left the checkout destination to Spack. Trial 002 could record a private checkout, then an earlier handoff placed the revision under tools. Section 1 recognizes both histories. It reads the currently admitted copy locally and leaves the old copy intact for rollback and other references. Retire it separately only after checking all workspace references. The permissions command manages generated outputs and does not change Git ownership.

The launcher checks the store location, owner, group and read-only Git metadata before adding one exact `safe.directory` entry to the Git runtime configuration of the launcher and its children. Origin, full commit and clean-tree checks still run. No user or system Git file changes. The shared Spack runtime has its own checks. See [Git configuration scopes](https://git-scm.com/docs/git-config#SCOPES).

| Item | Team handoff |
|---|---|
| Spack runtime | Existing shared installation under the recorded tools root |
| Builtin recipes | Group-readable, read-only Git checkout at `$CSE_RESTRICTED_ROOT/recipes/spack-packages/<full commit>` |
| Local CSE overlays | Existing workspace package repository, unchanged |
| Package source archives | Existing `$CSE_RESTRICTED_ROOT/cache/source`, reused by the normal login fetch |
| Stage, bootstrap, user cache and keyring | Each builder's own state. Keep private. |
| Miscellaneous indexes | Each builder uses their own partition under the shared misc root |

Section 1 rechecks the verified render and locks (Blueback uses its recorded seed values and bootstrap evidence), transfers only the pinned Git revision locally and checks the origin, repository index and clean tree. It leaves private configuration, hooks and unrelated refs behind. It records a paired change to the two launcher paths and the builtin destination in `configs/common/repos.yaml` under `.cse-control-refresh`. The original solve, recipe-selection record and manifests remain historical evidence. No package install or solve runs. Normal Section 1 context and Foundation updates still apply if pending.

The changed configuration affects all eight receipts. Expect renewed login intake from the existing source cache. Normal fetch can retrieve missing archives. Prior receipts and logs stay in each lane's history. Review **2** even if an earlier warning disappears. The owner should see **8/8 locks unchanged** and **8/8 fetch receipts**. Then have the receiving account run **both** login checks in the printed email. Only authorize an install after the access checks and warning review pass.

- **Interrupted handoff** — Repeat **1** with the same system name while idle. An existing sealed copy is checked and reused. If intake actually failed, inspect the first failed fetch log and use the system name with `-refetch` after resolving it. Preserve any pending transaction record for [control recovery](CONTROL-REFRESH.md).
- **Temporary checkout hold** — Section 1 assigns the team group before the local Git transfer and disables the optional reverse index for this copy. It never needs a manually restored `.rev` file. If staging stops, use the first `HOLD` in the printed `recipe-update.log`. The stage, group match and error number identify the failed operation. A secondary cleanup warning is separate. Do not open or recursively change permissions in WORKDIR. Keep the current checkout and workspace in place. Have the builder wait until the owner passes all eight checks.
- **Recipe access hold** — If the failing path still points under tools to `spack-packages-…`, repeat **1** from this revision as the original owner. For the new location, check the shared mount and recorded group. The owner creates the two recipe parent directories with mode 0750. The revision has directories and executables 0550 and ordinary files 0440. Preserve existing mismatches for owner review. If Git still rejects the new path, record the Git version and check whether site Git supports command-scope configuration. A failure against the Spack runtime itself is separate. Do not change global Git trust or open personal directories.
- **Unexpected input drift** — Keep the original solve and private logs. Review the listed lane before renewing intake. Do not edit receipts or rerun the solver to clear an access failure.

**SOP follow-up for every system.** Record the source of the selected recipe checkout at render time. Prefer an admitted shared copy on new runs. Require the receiving account to pass both launcher checks before team installation. An owner-only path check cannot prove another builder's access. The shared recipe check is mandatory for all four Trial 002 handoffs. Until a service identity is in place, use individual logins with the recorded builder group and one writer at a time. No credential sharing is required.

## 2. Review the VCS archive warning

The [Spack 1.2.2 source check](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/stage.py#L669-L685) warns when an archived version-control source lacks a tree hash. A successful receipt records a fetch. Restricted permissions limit who can modify the cache. Neither independently verifies the archive against its original checkout.

Review the private `*.warnings` excerpts from **1** and the corresponding `.cse-source-fetch/<compiler>/<lane>/fetch.log` in the shared workspace. Identify each distinct affected archive and its package. Repeated lane warnings can refer to the same object. Review any warning you saw even if the excerpt count is zero.

For each affected object, locate the trusted intake record linking the approved full VCS revision to the exact archive and its independently established digest. Check the source review and scan disposition. If this evidence is missing, return the object to controlled intake for verification or reacquisition before building with it. Keep the existing evidence. Computing a new digest of the cache alone cannot establish the original mapping.

Use this comparison for an existing SHA-256 record. Enter the revision and digest from that same approved record. The block compares bytes and records the supplied revision. It cannot validate the record's authenticity or infer a commit from a tarball.

```bash
(
  set -eo pipefail
  umask 077
  read -r -p 'Absolute cached archive path from the warning: ' archive </dev/tty
  read -r -p 'Approved full VCS commit from the intake record: ' revision </dev/tty
  read -r -p 'Approved SHA-256 for this archive from that same record: ' expected </dev/tty
  [[ $archive = /* && -f $archive && -r $archive &&
     $revision =~ ^[[:xdigit:]]{40}([[:xdigit:]]{24})?$ && $expected =~ ^[[:xdigit:]]{64}$ ]] || exit 1
  digest=$(sha256sum < "$archive")
  [[ ${digest%% *} == "$(printf %s "$expected" | tr A-F a-f)" ]] || { echo 'HOLD — archive digest differs. Return to intake.'; exit 1; }
  evidence=$(mktemp "${WORKDIR:?}/trial-002-archive.XXXXXX")
  printf 'revision=%s\narchive=%s\nsha256=%s\n' "$revision" "$archive" "${digest%% *}" > "$evidence"
  echo "Digest matches the supplied record. Keep this private comparison with the original record: $evidence"
)
```

## 3. Teammate login check

**Optional diagnostic for the receiving account** — The direct email covers the normal handoff. If more detail is needed, the owner can supply this block internally. Run it after the owner releases the workspace. Wait for source clearance and the single writer role before installing.

Use your own account and a clean login Bash shell. Do not source the operator's activation or copy the workspace. You need the recorded builder group, your own writable site `WORKDIR`, the approved Spack runtime, admitted bootstrap dependencies and read access to the exact builtin recipe checkout. Spack user state and staging are per builder. The workspace, install tree and source cache are shared.

```bash
(
  set -eo pipefail
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] || exit 1
  [[ ${WORKDIR:-} = /* && -d $WORKDIR && -w $WORKDIR && -x $WORKDIR ]] || { echo 'Check your own WORKDIR.'; exit 1; }
  read -r -p 'Absolute shared workspace from the operator: ' ws </dev/tty
  case "$ws" in
    /*/restricted/workspaces/fran/initial-conversion-trials/fran-trial-002) site=fran ;;
    /*/restricted/workspaces/blueback/initial-conversion-trials/seed-recovery/blueback-trial-002) site=blueback ;;
    /*/restricted/workspaces/raider/initial-conversion-trials/raider-trial-002) site=raider ;;
    /*/restricted/workspaces/wheat/initial-conversion-trials/wheat-trial-002) site=wheat ;;
    *) echo 'HOLD — check the original shared workspace path.'; exit 1 ;;
  esac
  [[ ! -L $ws ]] || exit 1
  cd "$ws" || { echo "HOLD — check group traversal to the shared workspace."; exit 1; }
  [[ -x ./cse-build && -r workspace-manifest.yaml && -w . ]] || { echo 'Check shared group access.'; exit 1; }
  grep -Fxq 'readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' cse-build || { echo 'Owner must finish section 1.'; exit 1; }
  grep -Fxq '# CSE merged Foundation v1' cse-build || { echo 'Owner must apply the Foundation update in section 1.'; exit 1; }
  ./cse-build login status
  ./cse-build login verify
  python3 -B - "$site" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import sys

ws = Path.cwd()
site = sys.argv[1]
restricted = ws.parents[4 if site == "blueback" else 3]
release = restricted / "releases" / site / (site + "-trial-002")
cache = restricted / "cache/source"

def require(ok, message):
    if not ok:
        sys.exit("HOLD — " + message)

def check_root(path, label, required=False):
    # Modules and views may be created by the first install.
    target = path
    while not os.path.lexists(str(target)):
        require(not required and target != restricted, label + " missing or inaccessible")
        target = target.parent
    require(target.is_dir() and not target.is_symlink() and
            os.access(str(target), os.R_OK | os.W_OK | os.X_OK),
            "check builder access to " + label + " or its existing parent")
    print("Access OK", label, "(parent)" if target != path else "")

def sha(path):
    require(path.is_file() and not path.is_symlink(), "missing or linked " + path.name)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()

try:
    check_root(cache, "shared source cache", True)
    check_root(release / "spack/opt", "install tree")
    check_root(release / "views", "views")
    check_root(release / "modules", "modules")
    platform = {"raider": "aocc", "fran": "cce", "blueback": "cce"}.get(site)
    if site == "wheat":
        choices = list((ws / "environments").glob("intel*/core/spack.lock"))
        require(len(choices) == 1, "check the recorded Wheat compiler")
        platform = choices[0].parent.parent.name
    mpi = "mpi-cray-mpich" if site in ("blueback", "fran") else "mpi-openmpi"
    require(len(list(ws.glob("environments/*/*/spack.lock"))) == 8, "expected eight locks")
    for compiler in ("gcc", platform):
        for name in ("core", "common", "serial", mpi):
            lane = compiler + "/" + name
            env = ws / "environments" / lane
            check_root(env, lane, True)
            folder = ws / ".cse-source-fetch" / lane
            record = folder / "receipt.json"
            require(record.is_file() and not record.is_symlink(), lane + " receipt missing or linked")
            data = json.loads(record.read_bytes())
            snap = data["snapshot"]
            require(data["schema_version"] == 1 and data["status"] == "fetched" and
                    snap["environment"] == lane and snap["source_cache"] == str(cache.resolve()) and
                    data["fetch_log_sha256"] == sha(folder / "fetch.log"),
                    lane + " receipt, cache or log mismatch. Return to the owner.")
            for f in ("spack.lock", "spack.yaml"):
                path = env / f
                require(snap["inputs"].get(str(path.relative_to(ws))) == sha(path),
                        lane + " " + f + " differs from intake. Return to the owner.")
            print("Receipt OK", lane)
except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
    sys.exit("HOLD — check shared paths and receipt evidence with the owner. " + str(exc))
PY
  printf '%s' "$site" | tr '[:lower:]' '[:upper:]'
  echo ' ACCESS OK | 8/8 receipt checks | wait for owner source clearance before install'
)
```

The launcher checks the recorded builder group, executable stage, approved Spack and recipe checkout, scope, locks and shared permissions. The extra checks cover the receiving account's directory access and all eight receipt identities, logs and locked manifests. These checks neither install software nor prove every cached archive is present. Install rechecks the complete receipt inputs. On a different compute node the launcher checks that node's stage and access again.

If login status reports a missing runtime, an inaccessible builtin repository or Git ownership trouble, stop before requesting the build. Check the recorded paths in the shared workspace with the operator. For a recipe error use [Shared recipe repair](#shared-recipe-repair). Keep Git settings and personal state unchanged. New access or group membership may require a fresh login.

## 4. Start or continue a build

**Before building Core on any system**, run [Update both CMake versions](TRIAL-002-CMAKE.md#update-both-cmake-versions) once after section 1. For a prepared workspace, go straight to that block when idle. Keep running builds in place.

**Already building GCC?** Use [Check live GCC flags](#check-live-gcc-flags) from a second shell. Keep this launcher running.

Use a clean Bash shell on the node where you want to run, with the same absolute workspace from **1**. Only one builder may write at a time. Confirm source clearance in **2**, group access, and site limits including the configured parallelism in `env/setup-build-env.sh`. Use **login** only where the workload is allowed. For **compute**, enter the actual allocated node first and check the hostname. A scheduler job ID alone does not establish the host.

| What you want | Context | Action | Environment |
|---|---|---|---|
| Build all eight, or continue after any completed lane | login or compute | all | No prompt |
| Stop after GCC Core for a planned move | login | one | gcc/core |
| Finish everything after moving to compute, even if unsure where you stopped | compute | all | No prompt |
| Retry one interrupted lane, including on login | login or compute | resume | Exact compiler/lane from the log, e.g. gcc/core |

Copy the same block on either node. It checks the workspace, verifies the locks and records a private log. **all** and **one** use install, which refreshes restricted views and modules. **resume** continues one locked lane and then runs the separate modules action only after success. These actions do not publish modules.

```bash
(
  set -eo pipefail
  umask 077
  stop() { printf 'HOLD — %s\n' "$*" >&2; exit 1; }
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] || stop 'Start a clean Bash shell.'
  [[ ${WORKDIR:-} = /* && -d $WORKDIR && -w $WORKDIR && -x $WORKDIR ]] || stop 'Check your own WORKDIR.'
  hostname
  read -r -p 'Node you are on (login or compute): ' ctx </dev/tty
  case "$ctx" in
    login) ;;
    compute) [[ -n ${SLURM_JOB_ID:-} || -n ${PBS_JOBID:-} ]] || stop 'Enter the allocated compute node first.' ;;
    *) stop 'Choose login or compute.' ;;
  esac
  read -r -p 'Absolute verified workspace printed by the operator: ' ws </dev/tty
  case "$ws" in
    /*/restricted/workspaces/fran/initial-conversion-trials/fran-trial-002) site=fran ;;
    /*/restricted/workspaces/blueback/initial-conversion-trials/seed-recovery/blueback-trial-002) site=blueback ;;
    /*/restricted/workspaces/raider/initial-conversion-trials/raider-trial-002) site=raider ;;
    /*/restricted/workspaces/wheat/initial-conversion-trials/wheat-trial-002) site=wheat ;;
    *) stop 'Unexpected workspace.' ;;
  esac
  [[ ! -L $ws && -w $ws && -x $ws/cse-build ]] || stop 'Check the shared workspace and builder group.'
  cd "$ws"
  grep -Fxq 'readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' cse-build || stop 'Owner must finish section 1.'
  grep -Fxq '# CSE merged Foundation v1' cse-build || stop 'Owner must apply the Foundation update in section 1.'
  read -r -p 'Action (all, one or resume): ' choice </dev/tty
  lane=all
  case "$choice" in
    all) ;;
    one|resume)
      read -r -p 'Exact compiler/lane, e.g. gcc/core: ' lane </dev/tty
      [[ $lane =~ ^(gcc|cce|aocc|intel-oneapi-compilers|intel-oneapi-compilers-classic)/(core|common|serial|mpi-cray-mpich|mpi-openmpi)$ &&
         -s environments/$lane/spack.lock ]] || stop 'Use a recorded compiler/lane with an existing lock.'
      ;;
    *) stop 'Choose all, one or resume.' ;;
  esac
  log=$(mktemp "$WORKDIR/$site-trial-002-$ctx-$choice.XXXXXX")
  echo "Private build log $log"
  run_cse() { ./cse-build "$ctx" "$@" 2>&1 | tee -a "$log"; }
  printf 'host=%s context=%s action=%s lane=%s\n' "$(hostname)" "$ctx" "$choice" "${lane:-all}" | tee -a "$log"
  run_cse verify
  case "$choice" in
    all) run_cse install ;;
    one) run_cse install --environment "$lane" ;;
    resume)
      run_cse resume --environment "$lane"
      run_cse modules --environment "$lane"
      ;;
  esac
  run_cse status
  echo "Finished $choice on $ctx. Private log $log"
)
```

## 5. Move a running build from login to compute

1. Prefer a lane boundary. Run **4** with **login → one → gcc/core** and wait for it to return. To interrupt a foreground build instead, press **Ctrl+C once** in the shell running it. Wait for the command to exit and check that Spack and its workers have stopped. Detaching tmux or pressing Ctrl+Z leaves work running or suspended. If disconnected, check the original host and job before starting a second writer. Never delete a lock to force entry.
2. Keep the private log and note the active compiler/lane. With all writers stopped, run the following block as the builder who wrote the files. Use the same workspace as before. If a teammate takes over, have them repeat **3** under their own account.

```bash
(
  set -eo pipefail
  read -r -p 'Absolute verified workspace from section 1: ' ws </dev/tty
  [[ $ws = /*/restricted/workspaces/*/initial-conversion-trials/*-trial-002 && ! -L $ws ]] || exit 1
  cd "$ws"
  grep -Fxq 'readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' cse-build || exit 1
  ./cse-build login permissions
  ./cse-build login verify
  ./cse-build login status
)
```

3. Enter the compute allocation in a clean shell. Repeat **4** with **compute → all** for the whole stack. To finish a specific interrupted lane first, choose **compute → resume** and enter its exact name, then **compute → all** for the remaining work. Use **login → resume** to stay on login instead.

Installed matching hashes are reused. The interrupted package may start over. Staging is per builder and context. Leave stages in place and keep the same locks, source cache and install tree. No checkpoint of a live compiler process is transferred.

If any check fails, keep the logs. For missing sources return to **1** and **2**. For permission errors have the affected owner reconcile with writers stopped. A changed lock, recipe or failed recovery check requires review before continuing. Do not force a solve to move nodes. Review restricted modules, perform the two-node MPI tests, and complete SBOM and release approvals separately.

## 6. After restricted validation

Follow the [Trial 002 publication design and release checks](TRIAL-002-PUBLICATION.md). Retain the eight locks, recipe revision and reviewed overlays. Section 1 is for the build workspace only.

## Check GitHub access

Run on the login node from any directory. No activation, clone or local checkout is required. This checks the public branch directly without updating the workspace.

```bash
timeout 20s env GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false git -c credential.helper= ls-remote --exit-code https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
```

A commit hash and branch name confirm that Git can read the remote reference. If it fails, check HTTPS separately.

```bash
curl -q -sSI --connect-timeout 5 --max-time 15 https://github.com/
```

- **Could not resolve host** — Check DNS on this login node. If the error names a proxy, check the approved proxy configuration.
- **Timeout or failed connection** — Record the login node and time. Check site connectivity or proxy availability.
- **Certificate error** — Check the approved CA configuration. Keep TLS verification enabled.
- **HTTP response but Git fails** — The web endpoint responded. Check the Git error for proxy, URL rewrite, authentication or repository access issues. A successful remote check with a failing local checkout points to a separate local issue.

## Check live GCC flags

**Leave the install running.** In a second shell as the same builder on the **same Linux node**, copy this block once. Enter the same workspace path as in section 4 if prompted. No pull, Spack activation, module changes or second launcher. It samples for about five seconds. Run it again during another phase if needed.

| Where to look | Trial 002 settings | What counts |
|---|---|---|
| C or C++ compilation, often a command with *-c* | `-fstack-protector-strong` and `-D_FORTIFY_SOURCE=2` | Look at `cc1` or `cc1plus` after wrapper expansion. The definition can appear as `-D _FORTIFY_SOURCE=2`. Fortification also needs optimization and supporting headers. |
| Final dynamic link | `-Wl,-z,relro` and `-Wl,-z,now` | At `ld` these usually appear as `-z relro -z now`. A compile-only command, static archive or partial link (`-r`) cannot establish this. |

Options like `-fno-exceptions`, `-fno-rtti`, `-Wall`, `-Werror` and `-mtune` do different jobs. A make line may show the call to a Spack wrapper before it adds flags. With `+bootstrap`, GCC uses separate settings for the initial compiler, subsequent stages (`BOOT_CFLAGS`) and target libraries (`CFLAGS_FOR_TARGET`). Do not assume one stage represents them all.

```bash
python3 -I -B - <<'PY'
import collections, json, os, re, time
from pathlib import Path

ws = Path.cwd()
lock = Path("environments/gcc/core/spack.lock")
if not (ws / lock).is_file():
    print("Absolute Trial 002 workspace from section 4: ", end="", flush=True)
    with open("/dev/tty") as tty:
        ws = Path(tty.readline().strip())
try:
    data = json.loads((ws / lock).read_text())
    nodes = data["concrete_specs"]
    hashes = {r["hash"] for r in data["roots"] if r.get("group") == "compiler"}
    h, = [k for k in hashes if nodes[k]["name"] == "gcc" and not nodes[k].get("external")]
    node = nodes[h]
    params = node["parameters"]
except (OSError, ValueError, KeyError, TypeError):
    raise SystemExit("Check the workspace path and the gcc/core compiler root. No changes made.")
stage_name = "spack-stage-gcc-{}-{}".format(node["version"], h)
print("LOCK gcc@{} /{} bootstrap={}".format(node["version"], h[:7], params.get("bootstrap", "unknown")))
c = ("-fstack-protector-strong", "-D_FORTIFY_SOURCE=2")
link = ("-Wl,-z,relro", "-Wl,-z,now")
for kind, want in (("cflags", c), ("cxxflags", c), ("ldflags", link)):
    missing = [f for f in want if f not in params.get(kind, [])]
    print("LOCK", kind, "missing " + " ".join(missing) if missing else "requested " + " ".join(want))

proc = Path("/proc")
if not (proc / "self/cmdline").is_file():
    raise SystemExit("No Linux process visibility here. Live evidence unknown.")
seen, stages = set(), set()
counts = collections.Counter()
print("Sampling your GCC stage on this node for about five seconds...", flush=True)
for tick in range(6):
    if tick:
        time.sleep(1)
    for p in proc.iterdir():
        if not p.name.isdigit() or p.name in seen:
            continue
        try:
            if p.stat().st_uid != os.getuid():
                continue
            cwd = Path(os.readlink(str(p / "cwd")))
            if stage_name not in cwd.parts:
                continue
            stages.add(Path(*cwd.parts[:cwd.parts.index(stage_name)+1]))
            tool = (p / "comm").read_text().strip()
            if tool not in ("cc1", "cc1plus", "ld", "ld.bfd", "ld.gold", "ld.lld"):
                continue
            args = (p / "cmdline").read_bytes().decode(errors="replace").split("\0")[1:]
        except (OSError, UnicodeError):
            continue
        if not any(args):
            continue
        seen.add(p.name)
        line = " ".join(args)
        if tool.startswith("cc1"):
            flags = ["stack" if c[0] in args else "-",
                     "fortify2" if re.search(r"(?:^| )-D ?_FORTIFY_SOURCE=2(?: |$)", line) else "-"]
            if "-fno-stack-protector" in args or re.search(r"-U ?_FORTIFY_SOURCE|-D ?_FORTIFY_SOURCE=(?!2(?: |$))", line):
                flags.append("review-override")
            if "-O0" in args:
                flags.append("review-O0")
        elif "-r" in args or "--relocatable" in args or "-static" in args or "--static" in args:
            flags = ["partial/static"]
        else:
            flags = [z if re.search(r"(?:^| )-z ?"+z+r"(?: |$)", line) else "-" for z in ("relro", "now")]
            if re.search(r"-z ?(?:lazy|norelro)(?: |$)", line):
                flags.append("review-override")
        counts[(tool, " ".join(flags))] += 1
for (tool, flags), n in sorted(counts.items()):
    print("LIVE", tool, flags, "processes", n)
if not counts:
    print("LIVE no compiler or linker caught. Inconclusive.")
if not stages:
    print("No matching active stage visible. Check node, account and build phase.")
for stage in stages:
    for log in sorted(stage.glob("spack-build-*-out.txt")):
        try:
            with log.open("rb") as stream:
                stream.seek(max(0, os.fstat(stream.fileno()).st_size - 2097152))
                lines = stream.read(2097152).decode(errors="replace").splitlines()
        except OSError:
            print("LOG unavailable")
            continue
        hits = [s for s in lines if re.search(r"FORTIFY_SOURCE|stack-protector|\b(?:relro|norelro|now|lazy)\b", s)
                and re.search(r"warning:|error:|ignored|unused|unrecognized|unknown option|unsupported|redefined|requires compiling", s, re.I)]
        print("LOG", log.name, "possible hardening diagnostics in last 2 MiB:", len(hits))
PY
```

**Read the result**

- `LOCK ... requested` records intent for the managed GCC root. A missing setting deserves review against the verified lock. Never edit the running workspace.
- `LIVE cc1plus stack fortify2` means both options reached that sampled C++ frontend. `LIVE ld relro now` means both reached that linker. A dash means the option was absent in that sample. No sample means unknown. Short links, response files, restricted process visibility and builds that have moved on can leave gaps.
- `review-override`, `review-O0` or a positive `LOG` count calls for local review of that phase's log. Look for an ignored or unrecognized option, a later undefinition or redefinition, or a fortify optimization warning. Configure probes can fail intentionally. A zero count only covers the scanned tail. Keep paths and full logs private.
- Repeated missing options on normal optimized compilations warrant recording the stage, compiler and missing option for review before release. Let this build finish collecting evidence. No forced rebuild or solve.

**After installation**, check a real dynamically linked ELF from the managed GCC prefix, such as its `cc1plus`, using its absolute path. Avoid the system compiler or a wrapper script. This separate block only inspects the file.

```bash
(
  read -r -p 'Absolute installed GCC ELF path: ' elf </dev/tty
  [[ $elf = /* && -f $elf && -r $elf ]] || exit 1
  readelf -lW "$elf" | grep -E 'GNU_RELRO|INTERP'
  readelf -dW "$elf" | grep -E 'BIND_NOW|FLAGS.*NOW'
)
```

Look for both `GNU_RELRO` and `BIND_NOW` or `FLAGS_1` containing `NOW` for full RELRO. This confirms the resulting link properties of that file only. Neither that result nor a successful build proves full C/C++ hardening coverage. Do not infer failure just from missing `__stack_chk_fail` or `__*_chk` symbols. Instrumentation depends on the code.

References: [GCC bootstrap](https://gcc.gnu.org/install/build.html), [pinned recipe](https://github.com/spack/spack-packages/blob/d4f7c711a6a42f1c4d551c8fd10fce9a11340a81/repos/spack_repo/builtin/packages/gcc/package.py), [Spack stage naming](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/stage.py), [GNU readelf](https://sourceware.org/binutils/docs/binutils/readelf.html).
