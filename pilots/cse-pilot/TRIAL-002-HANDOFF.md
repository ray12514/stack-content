# Trial 002 fetch and builder handoff

**Fran** has completed login fetch. Run **1** as the original builder before handing it off. Check the reported source warning in **2**. Your teammate runs **3**, then **4** after source clearance.

**Blueback and Raider** use the same **1** block from their respective login nodes. It fetches from the verified locks on that system. Use **2** for any source warnings. The original builder can proceed to **4** after intake review.

The pinned closure launchers reject login-context install and resume. Some already-rendered help and status messages still list both contexts. Use login for intake and handoff. Run installation inside an actual site compute allocation. The context argument selects configuration. It does not submit a job, move your shell or guarantee network isolation.

## 1. Operator check and fetch

In a clean Bash login on the target system, stop other writers to the workspace and shared caches. Run this whole block and enter the **current** system name. Use your original `WORK_ROOT` if it was customized. No repository refresh or solve is needed.

| System | Workspace selection | Action |
|---|---|---|
| Fran | Existing Fran Trial 002 | Check all eight receipts without another fetch. |
| Blueback | Verified `seed-recovery/blueback-trial-002` | Disregard the failed workspace pointed to by the original session. Verify recovery evidence and fetch all eight. |
| Raider | Verified Raider Trial 002 | Keep the recorded catalog and permissions correction. Fetch all eight. |

The block compares the eight lock hashes with completed solve evidence, runs owner permissions and verification, then rechecks fetch receipts against the current locks, inputs, cache path and fetch logs. It leaves the install tree under Spack's permissions policy. Keep the logs and site paths private.

```bash
(
  set -eo pipefail
  umask 077
  stop() { printf 'HOLD — %s\n' "$*" >&2; exit 1; }
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] || stop 'Use a clean login Bash shell.'
  read -r -p 'Current system (fran, blueback or raider): ' site </dev/tty
  case "$site" in fran|blueback|raider) ;; *) stop 'Check the system name.' ;; esac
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
  grep -Fq 'closure trial installation requires the compute context' cse-build || stop 'Unexpected launcher policy.'
  if [[ $site == raider ]]; then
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
  ./cse-build login status > "$private/status.log" 2>&1 || { tail -n 12 "$private/status.log"; stop 'Check status.log.'; }
  if [[ $site != fran ]]; then
    ./cse-build login verify 2>&1 | tee "$private/before-fetch.log"
    ./cse-build login fetch 2>&1 | tee "$private/fetch.log"
  fi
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
  echo "CHECKED $release | 8/8 locks unchanged | 8/8 fetch receipts | VCS warning lanes=$warnings"
  echo "Shared workspace $PWD"
  echo "Builder group $CSE_GROUP"
  echo "Private evidence $private"
)
```

Expect **8/8 locks unchanged** and **8/8 fetch receipts**. A failed check stops the block. Record the printed workspace path and group. The originating operator should give the receiving builder those two items through the approved internal channel. Keep operator sessions, personal bootstrap state, signing material and private log directories with their owner.

- **Missing or changed solve evidence** — Verify the selected session and original completed run. Preserve both Blueback renders. Do not generate new locks to repair this check.
- **Permissions error** — The affected owner runs `./cse-build login permissions` from the verified shared workspace with writers stopped. Repeat **1**. Do not change ownership, open private directories or run a recursive chmod.
- **Failed source intake** — Inspect the first failure in the private log. For Fran, use [Step 2 on Fran](../../systems/fran/TRIAL-002.md#step-2--concretize-and-fetch-on-fran) to repeat a failed fetch after resolving the origin or mirror issue. For the other systems repeat **1**. Existing source caches remain in place.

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

## 3. Fran teammate login check

Use your own account and a clean login Bash shell. Do not source the operator's activation or copy the workspace. You need the recorded builder group, your own writable site `WORKDIR`, the approved Spack runtime, admitted bootstrap dependencies and read access to the exact builtin recipe checkout. Spack user state and staging are per builder. The workspace, install tree and source cache are shared.

```bash
(
  set -eo pipefail
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] || exit 1
  [[ ${WORKDIR:-} = /* && -d $WORKDIR && -w $WORKDIR && -x $WORKDIR ]] || { echo 'Check your own WORKDIR.'; exit 1; }
  read -r -p 'Absolute shared Fran workspace from the operator: ' ws </dev/tty
  [[ $ws = /*/restricted/workspaces/fran/initial-conversion-trials/fran-trial-002 && ! -L $ws ]] || exit 1
  cd "$ws"
  [[ -x ./cse-build && -r workspace-manifest.yaml && -w . ]] || { echo 'Check shared group access.'; exit 1; }
  ./cse-build login status
  ./cse-build login verify
  for lane in {gcc,cce}/{core,common,serial,mpi-cray-mpich}; do
    [[ -s environments/$lane/spack.lock && -r .cse-source-fetch/$lane/receipt.json &&
       -r .cse-source-fetch/$lane/fetch.log ]] || { echo "Check access for $lane"; exit 1; }
  done
  echo 'Fran receiving account passed login checks. Confirm source clearance and allocation before install.'
)
```

If login status reports a missing runtime, an inaccessible builtin repository or Git ownership trouble, stop before requesting the build. Check the recorded paths in the shared workspace with the operator. Use the site's approved tool admission procedure. Avoid broad Git trust overrides or sharing personal state. New access or group membership may require a fresh login.

## 4. Build inside a compute allocation

Once the operator has cleared source intake and the builder has passed login verification, start an approved allocation with the site's usual scheduler procedure. Enter a compute node, confirm the hostname belongs to the allocation and use a clean Bash shell. The block checks for Slurm or PBS job context. A job ID by itself cannot confirm which host you are on.

Use one builder for the shared workspace at a time. The default installation checks the selected source receipts before building, processes all eight environments in order and regenerates views and package modules. It does not publicly expose the stack.

```bash
(
  set -eo pipefail
  umask 077
  hostname
  read -r -p 'Absolute verified workspace printed by the operator: ' ws </dev/tty
  case "$ws" in
    /*/restricted/workspaces/fran/initial-conversion-trials/fran-trial-002) site=fran ;;
    /*/restricted/workspaces/blueback/initial-conversion-trials/seed-recovery/blueback-trial-002) site=blueback ;;
    /*/restricted/workspaces/raider/initial-conversion-trials/raider-trial-002) site=raider ;;
    *) echo 'HOLD — unexpected workspace.'; exit 1 ;;
  esac
  [[ ! -L $ws && -w $ws && -x $ws/cse-build ]] || exit 1
  [[ -n ${SLURM_JOB_ID:-} || -n ${PBS_JOBID:-} ]] || { echo 'HOLD — enter your compute allocation.'; exit 1; }
  cd "$ws"
  log=$(mktemp "${WORKDIR:?}/$site-trial-002-install.XXXXXX")
  echo "Private install log $log"
  ./cse-build compute verify
  ./cse-build compute install 2>&1 | tee "$log"
  ./cse-build compute status
)
```

If a missing source or bootstrap dependency appears, stop and return to login intake. Preserve the install log and working locks. For an interrupted unchanged build, repeat **4** with the same verified workspace after resolving the cause. Installed matching hashes can be reused. Any lock or recipe change requires renewed verification and source intake. Before handing back to a different builder, stop writers and repeat the owner permissions and verification pass. Keep restricted module review, two-node MPI tests, SBOM and release approval separate from installation.
