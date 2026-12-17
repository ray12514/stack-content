# Fran Trial 002

**All eight fetch receipts passed?** The original owner runs **1. Enable login and compute builds** in [Trial 002 fetch and builder handoff](../../pilots/cse-pilot/TRIAL-002-HANDOFF.md#1-enable-login-and-compute-builds) with `fran`. The block checks the shared Spack default, binds the workspace to its pinned revision under restricted/recipes/spack-packages, checks current receipts and prints a [direct email](../../pilots/cse-pilot/FRAN-BUILDER.md#email-to-the-receiving-builder) with the actual workspace path. The builder only needs the email. Review the earlier archive warning under **2** before authorizing installation. Use that handoff for subsequent retries and node changes. The original solve below checks the initial render.

**Overlay hold at line 71?** Return to [Step 2](#step-2--concretize-and-fetch-on-fran) and run the updated block in full. See [Fran overlay decision](#fran-overlay-decision) for prompt choices.

**Already finished Step 1?** You can [check the shared source cache](#check-the-shared-source-cache) first or go straight to [Step 2 — Concretize and fetch on Fran](#step-2--concretize-and-fetch-on-fran). Use Fran’s direct GitHub access. Blueback is a fallback for blocked package sources.

## Start Fran Trial 002

Start here on the **Fran login node** in a fresh Bash shell, from any directory. Stop other writers first. Leave the previous CSE stack, Spack environments, compiler modules and Conda environments unloaded. You do not need an existing module tree. Skip the in-place update in `UPDATE.md`.

**If Fran has no approved direct GitHub access**, do [Stage code on Blueback](#stage-code-on-blueback) first. Otherwise start below. The same catalog block works in either case.

If you want tmux, run this small block once outside tmux. Record the login hostname for reconnects. If it attaches to a running session, check its output before doing anything else.

```bash
hostname
tmux new-session -A -s fran-trial-002
```

### Step 1 — Check the previous trial and render the Fran catalog

**Run this entire block on Fran.** It locates the previous Fran activation file and asks for a choice only if needed. Select the existing trial that owns the reference locks. It uses separate, pinned checkouts of three public repos and the approved tools already installed on Fran. It records the tool hashes separately from the Git revisions. No pip, Spack bootstrap, node allocation, package download or install is requested.

```bash
(
  set -eo pipefail
  umask 077
  export FRAN_RUN="${FRAN_RUN:-$HOME/STACK_TESTING/fran-trial-002}"
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $FRAN_RUN = /* && -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] ||
    { echo 'STOP — use a fresh Fran Bash login.'; exit 1; }
  mkdir -p "$FRAN_RUN"
  [[ -O $FRAN_RUN && -d $FRAN_RUN && ! -L $FRAN_RUN && $(stat -c %a "$FRAN_RUN") == 700 ]] ||
    { echo 'STOP — use a private run directory owned by you.'; exit 1; }
  guard="$FRAN_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null || { echo 'HOLD — check the existing run. No second probe started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  names=(stack-content stack-composer cluster-inspector)
  branches=(codex/cse-trial-closure-restart codex/recovery-hardening codex/simplified-render-plan)
  pins=(3397c097bcd945d22e091b089f2e101ea20249fd aa8e4ee20ed23f8dcc0a0bd62734c39d15e6c195 244810616d3725321a672bd0376422b54d8c4242)
  bundles="$FRAN_RUN/bundles"
  offline=0
  if [[ -e $bundles || -L $bundles ]]; then
    [[ -d $bundles && ! -L $bundles && -O $bundles ]] || exit 1
    ( cd "$bundles"
      sha256sum stack-content.bundle stack-composer.bundle cluster-inspector.bundle | cmp - SHA256SUMS
    ) || { echo 'STOP — incomplete or changed bundles. Check the transfer.'; exit 1; }
    offline=1
    echo 'Using local Git bundles only.'
  fi
  record=$(mktemp "$FRAN_RUN/pins.XXXXXX")
  for i in "${!names[@]}"; do
    repo=${names[i]}
    pin=${pins[i]}
    dir="$FRAN_RUN/$repo"
    url="https://github.com/ray12514/$repo.git"
    input=$url
    if (( offline )); then input="$bundles/$repo.bundle"; fi
    if [[ ! -e $dir && ! -L $dir ]]; then
      git -c credential.helper= clone --single-branch --branch "${branches[i]}" "$input" "$dir" ||
        { echo 'STOP — see Stage code on Blueback if Fran cannot reach GitHub.'; exit 1; }
    fi
    [[ -d $dir/.git && ! -L $dir && ( $(git -C "$dir" remote get-url origin) == "$url" ||
       $(git -C "$dir" remote get-url origin) == "$bundles/$repo.bundle" ) &&
       -z $(git -C "$dir" status --porcelain --untracked-files=all) ]] ||
      { echo "STOP — preserve and inspect the trial checkout for $repo."; exit 1; }
    if ! git -C "$dir" cat-file -e "$pin^{commit}" 2>/dev/null; then
      git -C "$dir" -c credential.helper= fetch --no-tags "$input" "refs/heads/${branches[i]}"
    fi
    if [[ ! -f $FRAN_RUN/sources.txt ]]; then git -C "$dir" checkout --detach "$pin"; fi
    [[ $(git -C "$dir" rev-parse HEAD) == "$pin" ]] ||
      { echo "STOP — unexpected $repo revision."; exit 1; }
    printf '%s %s\n' "$repo" "$pin" >> "$record"
  done
  if [[ -e $FRAN_RUN/sources.txt ]]; then
    cmp "$record" "$FRAN_RUN/sources.txt"
    rm -- "$record"
  else
    mv "$record" "$FRAN_RUN/sources.txt"
  fi
  log=$(mktemp "$FRAN_RUN/catalog-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$FRAN_RUN/stack-content/systems/fran/start.sh" ) 2>&1 | tee -a "$log"
)
```

### Read the result

Check the **SUMMARY** line. When the catalog is rendered and eight prior locks are present, proceed to Step 2. Share only summary or short hold labels if needed. Keep paths, environment details, profiles, locks and logs on the system. The retained trial stays in place. The new restricted catalog is `fran-catalog-002`. The private receipt is `$HOME/STACK_TESTING/fran-trial-002/catalog.json` by default.

| Result | Interpretation and next action |
|---|---|
| `catalog=rendered nodes=reused` | Inspector refreshed login-visible system facts and verified retained node records. No individual node probes ran. |
| `locks=8 missing=0` | The eight prior locks were readable. They are reference inputs for hardening. New locks remain pending. For missing lanes check the saved session and restore the original evidence before using it. |
| `history=legacy` | Historical catalog digest unavailable. The receipt fingerprints what was found now. Preserve this limitation in provenance. |
| `seed` and `cce` | The seed builds managed GCC 12.5.0. Review a changed compiler against its retained language edges and available modules before switching. CCE 20.0.0 is the previous platform choice. |
| `mpi_gaps=0 mpich=match` | The rendered scopes cover the retained Cray MPICH 9.0.1 identities, Cray PMI and libfabric. A flavor baseline can be older than the compiler. A review flag calls for checking the named scope or missing identity, including externals absent from the old locks. |
| `hdf5=expected` | CCE Serial contains the two intentional non-MPI HDF5 roots. NetCDF-C 4.9.2 and 4.10.0 resolve directly to HDF5 1.10.6 and 2.1.0 respectively. Inspect the printed consumers and private baseline record if different. |
| `overlay_deltas` | Counts added, changed and retained-only recipes. Preserve prior overlays. Reconcile differences before solving either compiler family. |
| `spack=review` | Check the retained Spack pin, verification function and bootstrap directory. Keep the existing installation intact. |

## Check the shared source cache

Optional, read-only check from a Fran login shell after Step 1. It can also run while Step 2 is active. No activation, transfer or new checkout is required. Keep the printed paths private.

Both trials normally use `$CSE_RESTRICTED_ROOT/cache/source`, which expands to `$CSE_TRIAL_ROOT/restricted/cache/source`. The trial release appears in the install tree and build cache paths. It does not appear in the source cache path. This block compares the retained workspace with the planned location and reads the new common configuration if already rendered.

```bash
(
  set -eo pipefail
  run=${FRAN_RUN:-$HOME/STACK_TESTING/fran-trial-002}
  receipt="$run/catalog.json"
  [[ -f $receipt && -O $receipt && ! -L $receipt ]] || { echo 'Check the Step 1 receipt.'; exit 1; }
  py=
  for cmd in python3 python3.12 python3.11; do
    if type -P "$cmd" >/dev/null; then
      py=$("$cmd" -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["tools"]["python"])' "$receipt")
      break
    fi
  done
  [[ $py = /* && -x $py ]] || { echo 'Check the Step 1 preparation interpreter.'; exit 1; }
  "$py" -B - "$receipt" <<'PY'
import json, os, sys
from pathlib import Path
import yaml

record = json.loads(Path(sys.argv[1]).read_bytes())
catalog = Path(record["catalog"])
if (record["trial"] != "fran-trial-002" or not catalog.is_absolute() or
        catalog.parts[-5:] != ("restricted", "catalogs", "fran", "static", "fran-catalog-002")):
    sys.exit("Check the Fran Trial 002 receipt.")
root = catalog.parents[3]
planned = root / "cache/source"
trial = root / "workspaces/fran/initial-conversion-trials/fran-trial-002"

def recorded(workspace):
    for name, key in (("configs/common/config.yaml", "config"), ("BUILD-CONTEXT.yaml", "recorded_roots")):
        file = workspace / name
        if file.is_file():
            value = (yaml.safe_load(file.read_bytes()).get(key) or {}).get("source_cache")
            if value and Path(value).is_absolute():
                return Path(value)
    return None

old = recorded(Path(record["baseline"]["workspace"]))
current = recorded(trial)
print("Retained cache", old or "unknown")
print("Trial 002 cache", current or planned, "(rendered)" if current else "(planned)")
if current and current.resolve() != planned.resolve():
    sys.exit("REVIEW — rendered cache differs from the planned root.")
if not old or old.resolve() != planned.resolve():
    sys.exit("REVIEW — old cache unconfirmed or different. Preserve both locations.")
if not planned.is_dir():
    sys.exit("MATCH — same setting, directory missing or inaccessible.")
if not os.access(planned, os.R_OK | os.X_OK):
    sys.exit("MATCH — check cache read and traversal permissions.")
with os.scandir(planned) as entries:
    populated = next(entries, None) is not None
print("CACHE shared=yes entries=%s writable=%s" %
      ("present" if populated else "none", "yes" if os.access(planned, os.W_OK) else "no"))
PY
)
```

- **CACHE shared=yes entries=present writable=yes** means the recorded locations match and the directory has entries. Proceed with Step 2 or let it continue. No cache copy is needed.
- **entries=none** means the directory is empty. Check the prior source mirror location if you expected an earlier transfer. Step 2 can still fetch from reachable origins.
- **REVIEW**, a missing directory or **writable=no** calls for checking the displayed locations and group access before moving anything. Avoid cleaning the cache or replacing the current directory.

The check samples the directory and cannot establish package coverage. Step 2 uses the new locks and CSE Build to fetch and verify all eight receipts. Use Blueback only if Fran cannot retrieve required sources.

## Step 2 — Concretize and fetch on Fran

**Stopped at line 71 with `Overlay review required before solving`?** Run this updated block from your clean Fran Bash pane. It preserves the original session, render, private evidence and source cache. It fetches the review helper separately. Do not rerun Step 1. At the overlay prompt use **SHOW**, then **REVIEWED** if the proposal matches the corrections you need.

**Stopped at line 21 with `Check prefix and drivers for cce@20.0.0`?** Rerun the entire Step 2 block below. It fetches the corrected driver automatically, keeps the previous checkout and logs, and reuses the Step 1 catalog. No manual module loads or cache transfer are needed.

**Run the single block below on the Fran login node.** Use a clean Bash shell in your existing tmux session. Keep the Step 1 directory and any preparation tool overrides. Do not reactivate the old workspace or manually load PrgEnv, MPI or CSE modules. Stop other writers before starting and keep them stopped through the permissions check.

The block retrieves the pinned driver directly from GitHub. It rechecks the saved catalog without probing. Leave the Step 1 checkout at its original revision. No separate pull, generic restart procedure or Blueback staging is needed.

At the first review, confirm the displayed GCC seed, CCE drivers, Cray MPICH flavors, PMI and fabric against the approved Fran installations. Type **REVIEWED** only if they match. Fran compares overlay differences locally and may prompt for one review decision. If there is no saved job count, enter the approved count. All prompts precede solving.

```bash
(
  set -eo pipefail
  umask 077
  export FRAN_RUN="${FRAN_RUN:-$HOME/STACK_TESTING/fran-trial-002}"
  export FRAN_PIN=45f9a0e41ae58a2b56be277e7ec485b90d82660b
  unset FRAN_REVIEW_PIN
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  [[ $FRAN_RUN = /* && -O $FRAN_RUN && ! -L $FRAN_RUN && $(stat -c %a "$FRAN_RUN") == 700 &&
     -s $FRAN_RUN/catalog.json && -s $FRAN_RUN/previous-session &&
     -z ${SPACK_ENV:-} && -z ${VIRTUAL_ENV:-} && -z ${CONDA_PREFIX:-} ]] ||
    { echo 'HOLD — check the saved Fran run and clean Bash login.'; exit 1; }
  guard="$FRAN_RUN/catalog.running"
  mkdir "$guard" 2>/dev/null ||
    { echo 'HOLD — existing guard or no write access. No second run started.'; exit 1; }
  trap 'rmdir "$guard"' EXIT
  # Keep the original session and render identity when resuming a previous pin.
  if [[ -f $FRAN_RUN/trial-session.json ]]; then
    for prior in f84d629d8b6329625f1741b78e348c0c936caf9a a8331eddcb1072b78fdf240132ef6a056f77d80c; do
      if grep -Eq '"commit"[[:space:]]*:[[:space:]]*"'"$prior"'"' "$FRAN_RUN/trial-session.json"; then
        export FRAN_REVIEW_PIN=$FRAN_PIN
        export FRAN_PIN=$prior
        break
      fi
    done
  fi
  dir="$FRAN_RUN/stack-content"
  tree="$FRAN_RUN/solve-$FRAN_PIN"
  old=$(awk '$1=="stack-content" {print $2}' "$FRAN_RUN/sources.txt")
  [[ $old == 3397c097bcd945d22e091b089f2e101ea20249fd && $(git -C "$dir" rev-parse HEAD) == "$old" &&
     -z $(git -C "$dir" status --porcelain --untracked-files=all) && ! -L $tree ]] ||
    { echo 'HOLD — check the retained Step 1 checkout.'; exit 1; }
  if ! git -C "$dir" cat-file -e "$FRAN_PIN^{commit}" 2>/dev/null; then
    echo 'Getting the pinned Fran solve scripts'
    git -C "$dir" -c credential.helper= fetch --no-tags \
      https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
  fi
  if [[ ! -e $tree ]]; then git -C "$dir" worktree add --detach "$tree" "$FRAN_PIN"; fi
  [[ -f $tree/.git && $(git -C "$tree" rev-parse HEAD) == "$FRAN_PIN" &&
     -z $(git -C "$tree" status --porcelain --untracked-files=all) ]] ||
    { echo 'HOLD — check the pinned solve checkout.'; exit 1; }
  if [[ -n ${FRAN_REVIEW_PIN:-} ]]; then
    review="$FRAN_RUN/solve-$FRAN_REVIEW_PIN"
    [[ ! -L $review ]] || exit 1
    if ! git -C "$dir" cat-file -e "$FRAN_REVIEW_PIN^{commit}" 2>/dev/null; then
      echo 'Getting the Fran overlay review helper'
      git -C "$dir" -c credential.helper= fetch --no-tags \
        https://github.com/ray12514/stack-content.git refs/heads/codex/cse-trial-closure-restart
    fi
    if [[ ! -e $review ]]; then git -C "$dir" worktree add --detach "$review" "$FRAN_REVIEW_PIN"; fi
    [[ -f $review/.git && $(git -C "$review" rev-parse HEAD) == "$FRAN_REVIEW_PIN" &&
       -z $(git -C "$review" status --porcelain --untracked-files=all) ]] ||
      { echo 'HOLD — check the pinned Fran review checkout.'; exit 1; }
    tree=$review
  fi
  log=$(mktemp "$FRAN_RUN/solve-run.XXXXXX")
  printf 'Host %s | private log %s\n' "$HOSTNAME" "$log" | tee "$log"
  ( source "$tree/systems/fran/solve.sh" ) 2>&1 | tee -a "$log"
)
```

### Fran overlay decision

The table printed on Fran compares retained recipe directories and support files against the approved Trial 002 recipes or the pinned local Spack package repository. `prior_lanes` counts the old locks containing the package. It is a usage hint. It cannot establish which patch was required or whether an edit is safe to discard.

- **pinned** keeps the Trial 002 version, including the Dakota Boost.System patch and updated Miniforge. If the old Dakota recipe differs, check the comparison for any additional site fixes before accepting. Stop if a merge is needed.
- **builtin** uses the approved Spack recipe. Identical GSL and NetCDF copies need no extra overlay. The proposal also omits Python-only changes with identical parsed syntax and unchanged supporting files.
- **carry** proposes retaining a different site recipe and its patch files. Eligible names are `gsl`, `netcdf_c`, `netcdf_cxx`, `netcdf_cxx4`, `netcdf_fortran`, `hdf5` and `netlib_lapack`. Unrecognized changes stop the run.

If **Fran overlay decision** appears, enter **SHOW** to read the private comparison. The minus lines are from the pinned reference and the plus lines are from Fran's older workspace. Review the differences before deciding.

| Input at the prompt | Result |
|---|---|
| `REVIEWED` | Accept the displayed proposal. |
| `KEEP` followed by space-separated recipe names | Carry only those eligible names. Include HDF5 and LAPACK if their proposed corrections are needed. Use the exact underscore names printed on screen. |
| `PINNED` | Use only the approved trial and builtin recipes. This omits every proposed site correction from the new workspace. |
| Enter alone | Stop before applying changes. Keep the comparison for review. |

The driver previews the selected changes through CSE Build, applies them before any new lock, and records hashes and decisions under the private `overlay-review` directory. No recipe is deleted from the previous workspace. The next steps check GCC Core, solve the remaining lanes, verify all eight and fetch sources. A changed selection after admission needs a separate review. Do not delete the saved decision or force another solve.

### Read the CCE check

Look for **CCE_CHECK** just before the version banners. The compiler version in the catalog identifies a candidate. The check validates each executable after loading its recorded module chain in a subshell. Only verified entry points are invoked, using their original catalog names.

| Output | Meaning and action |
|---|---|
| `local` | The executable resolves inside the selected CCE installation. |
| `active-pe` | A catalog entry delegates to the matching active Cray PE installation. The CCE module identity, entry name, PE location and wrapper are checked. Continue through the driver banners and review prompt. |
| `missing`, `broken-link`, `not-executable` or `access-denied` | Check the named language in the local log. Keep the catalog and permissions intact. |
| `conflict`, `outside-prefix`, `foreign-target` or another hold | The active modules or target could not be tied to this installation. Keep the evidence. Do not substitute another compiler or edit a symlink. |

If blocked, share only the **CCE_CHECK** line and short hold reason. Keep private paths and logs on Fran. An accepted driver check still requires the CCE 20.0.0 version evidence and the retained compiler edges. The [HPE compiler overview](https://cpe.ext.hpe.com/docs/latest/getting_started/CPE-CCE-Overview.html) describes the differences in driver behavior across releases.

### Check the two milestones

1. **8/8 verified** means the new GCC and CCE Core, Common, Serial and MPI locks passed. The driver uses the retained GCC seed to build GCC 12.5.0, checks CCE 20.0.0 and the compiler-specific Cray MPICH 9.0.1 scopes, verifies closure hardening and Miniforge 26.9.4-1, and checks both CCE Serial HDF5 chains. It runs the group handoff with the owning builder before final lock verification.
2. **SUMMARY fran-trial-002 locks=8/8 fetch_receipts=8/8 installed=no** means CSE Build completed login fetch for every lane and checked each receipt against the current inputs, cache path and fetch log. It reuses Fran’s configured shared source cache and requests missing locked sources. It leaves package versions pinned. The receipts record the fetch checkpoint. They cannot guarantee that every upstream build script will work offline.

Stop at the second milestone. Continue with [Trial 002 fetch and builder handoff](../../pilots/cse-pilot/TRIAL-002-HANDOFF.md) for login or compute builds where permitted. Module publication and two-node MPI tests come later.

### Retry after a hold

- **Fetch stopped after 8/8 verified.** Read the first failing package and source error in the private log. For a transient failure, repeat **Step 2**. With the verified-lock record in place, it checks the same locks and runs fetch again without concretizing. A failed or pending receipt blocks a successful summary. Do not clear the shared cache.
- **Origin still unreachable.** Use the [restricted source mirror procedure](runbook-notes.md#restricted-network-source-transfer-through-blueback) only for the verified Fran Trial 002 workspace. Use the new session below for its Fran-side variables wherever the older examples name Trial 001. The original workspace stays on Fran. Transfer a temporary copy through the approved route and return only the verified source bundle. After cache intake repeat **Step 2** on Fran to record all eight local receipts. Do not use Blueback’s own locks or publish the bundle.
- **Compiler or MPI mismatch.** Check the first named family and the retained version, prefix or module chain. A Cray flavor version is a compatibility floor. Keep the catalog and locks intact if the selected provider no longer matches.
- **Permissions hold.** Check the first path and owner in the restricted permissions log. With writers stopped the owning builder can run the block below from the shared workspace. Each builder keeps their own stage, work directory and bootstrap state. Then retry Step 2 as the original operator. Avoid recursive permission changes.
- **Changed inputs or an unstamped workspace.** Preserve the original receipt, attempt and logs. Do not reset the checkout, delete locks or force another solve.

**Only for the owner after a permissions hold**, from the new Fran workspace in a clean login shell.

```bash
(
  set -e
  [[ $PWD == */restricted/workspaces/fran/initial-conversion-trials/fran-trial-002 && -x ./cse-build ]] || exit 1
  ./cse-build login permissions
)
```

**Only for the source mirror fallback**, after 8/8 verification, in a separate Fran login shell. Keep the Step 2 retry shell clean.

```bash
source "${WORK_ROOT:-$HOME/STACK_TESTING}/operator-sessions/fran/fran-trial-002/activate.sh"
```

## Reconnect on Fran

Return to the same login host and use the tmux block above. A new empty session does not establish whether the previous job finished. This read-only check works from a new Fran login shell too.

```bash
(
  run=${FRAN_RUN:-$HOME/STACK_TESTING/fran-trial-002}
  if [[ -d $run/catalog.running ]]; then echo 'HOLD — check the original host for an active worker.'; fi
  if [[ -s $run/catalog.json ]]; then echo 'Catalog receipt exists.'; fi
  for log in "$run"/catalog-run.* "$run"/solve-run.*; do
    if [[ -f $log ]]; then printf '%s\n' "$log"; tail -n 4 "$log"; fi
  done
)
```

If no worker or guard remains, repeat the interrupted step. Use Step 2 if the catalog already completed. A matching receipt is rechecked without another probe. A changed input, occupied catalog without a receipt, or an unresolved guard requires review. Keep the original evidence and avoid a concurrent writer.

## Stage code on Blueback

Only for the offline route. Run on a connected **Blueback login** with approved GitHub access. This creates a new private transfer directory. It leaves the completed Blueback trial untouched.

```bash
(
  set -eo pipefail
  umask 077
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false
  out=$(mktemp -d "${WORKDIR:?}/fran-tools.XXXXXX")
  mkdir "$out/bundles"
  names=(stack-content stack-composer cluster-inspector)
  branches=(codex/cse-trial-closure-restart codex/recovery-hardening codex/simplified-render-plan)
  pins=(3397c097bcd945d22e091b089f2e101ea20249fd aa8e4ee20ed23f8dcc0a0bd62734c39d15e6c195 244810616d3725321a672bd0376422b54d8c4242)
  for i in "${!names[@]}"; do
    repo=${names[i]}
    branch=${branches[i]}
    git -c credential.helper= clone --no-checkout --single-branch --branch "$branch" \
      "https://github.com/ray12514/$repo.git" "$out/$repo"
    git -C "$out/$repo" merge-base --is-ancestor "${pins[i]}" HEAD
    git -C "$out/$repo" bundle create "$out/bundles/$repo.bundle" "refs/heads/$branch"
    git -C "$out/$repo" bundle verify "$out/bundles/$repo.bundle"
  done
  cd "$out/bundles"
  sha256sum stack-content.bundle stack-composer.bundle cluster-inspector.bundle > SHA256SUMS
  printf 'Transfer this bundles directory only — %s\n' "$PWD"
)
```

Use the approved transfer route to place the printed **bundles** directory under `$HOME/STACK_TESTING/fran-trial-002/` on Fran. Prepare the private destination on **Fran** first if needed.

```bash
( umask 077; mkdir -p "${FRAN_RUN:-$HOME/STACK_TESTING/fran-trial-002}" )
```

Ensure the destination contains `bundles/SHA256SUMS` and the three `.bundle` files directly under `bundles/`. Return to **Step 1**. It verifies checksums and exact pinned commits locally. Leave the bundles in place for retries. This moves public code only. No restricted planning repository or package mirror is included.

## Tool recovery

**Recipe location** — If automatic discovery misses the approved local Spack package repository, identify the retained clean checkout here and repeat Step 2. The driver still verifies its origin and pinned revision.

```bash
read -r -p 'Absolute path of approved local spack-packages checkout: ' FRAN_BUILTIN
export FRAN_BUILTIN
```

If the automatic selection fails, use the applicable block below and then repeat **Step 1**. These settings affect the current shell only. Do not install with pip, load the trial modules or activate an old software stack for the probe.

**Missing saved session** — The usual path is under `$WORK_ROOT/operator-sessions/fran`, defaulting to `$HOME/STACK_TESTING/operator-sessions/fran`. For a different location, supply the reviewed existing file. If no session survives, recover the release paths from retained records before creating another one.

```bash
read -r -p 'Absolute path of the previous Fran activate.sh: ' FRAN_SESSION
export FRAN_SESSION
```

**Preparation Python unavailable** — Supply the absolute executable path from an existing approved Python 3.9+ installation with PyYAML. The preparation interpreter is separate from the Miniforge payload.

```bash
read -r -p 'Absolute path of the approved preparation Python executable: ' FRAN_PYTHON
export FRAN_PYTHON
```

**Inspector or Composer unavailable** — Enter the path for the affected tool. Leave the other field blank to keep its saved path. The [tool recovery instructions](../../pilots/cse-pilot/CONTROL-REFRESH.md#2-select-the-maintenance-tools-and-values) provide background. Do not apply a launcher refresh to the old workspace.

```bash
read -r -p 'Approved cluster-inspector executable, or Enter: ' FRAN_INSPECTOR
read -r -p 'Approved stack-composer.pyz, or Enter: ' FRAN_COMPOSER
export FRAN_INSPECTOR FRAN_COMPOSER
```
