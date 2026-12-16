# Raider Trial 002

**Already have the Step 1 catalog summary?** Go directly to [Step 2](#step-2-verify-providers-and-concretize).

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

### Step 2 results and recovery

- **`GCC Core seed and lock hardening passed`** means the first checkpoint cleared. Let the [driver](solve.sh) continue automatically. GCC 12.2.1 bootstraps managed GCC 12.5.0. Both GCC and AOCC request their own built Open MPI 4.1.8. The managed GCC root carries explicit flags and the remaining closure rules use Raider's own eight reference locks.
- **`raider-trial-002 | raider-catalog-002 | 8/8 verified`** is the completion marker. Keep the printed evidence directory, especially `changes.json`, `locks.sha256` and `provenance.json`. Review all changed externals and source requirements before intake. Lock verification alone cannot establish compile or link behavior.
- **Missing or ambiguous provider, changed prefix, driver mismatch or missing common target** — Stop and compare the printed catalog offers, retained lock evidence and module chain locally. Do not switch to the highest GCC version, replace AOCC with another installation, or use a site MPI as a workaround. Keep paths and logs private. The first hold category and affected compiler are sufficient for triage.
- **No candidate passed recipe admission** — Use the optional block below to point to the previously admitted local Spack packages checkout, then repeat Step 2. It still must pass the exact Git origin, revision and clean-checkout checks. No package download is required for this check.
- **Interrupted run** — Check the original tmux host and the latest private `solve-run.*` log. Leave an active guard alone. Once the prior job is confirmed stopped and any failure is resolved, repeat Step 2 to verify the existing session and reuse completed locks. Preserve a partial render without a receipt for review. Do not rerun the catalog launcher or edit locks to clear an error.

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
