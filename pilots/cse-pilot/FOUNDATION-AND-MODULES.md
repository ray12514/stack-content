# CSE Foundation and module map

## Existing Trial 002 workspaces

**Let an active command finish.** Schedule a quiet interval for the shared workspace, views and source cache. Keep consumers off the restricted tree during repairs. Finish unresolved resume, overlay and recovery transactions first. Use the original operator account. No changes are applied to an HPC workspace by a GitHub push alone.

1. Open [Trial 002 fetch and builder handoff](TRIAL-002-HANDOFF.md). Run **1. Enable login and compute builds** again even if login builds already work. The owner block pulls pinned controls into a separate checkout and selects the verified workspace. Blueback uses seed recovery. Use the normal system name on Fran.
2. The maintenance lock excludes active CSE operations. The helper checks solve provenance and eight lock digests, both Core root sets, compiler-specific paths and the known launcher. It journals changes under `.cse-control-refresh` and preserves the original render evidence. Only the launcher and the two affected Core manifests can change in this transaction. On Blueback and Fran, Section 1 also checks the native CCE MPI selector in a separate transaction after intake. Retain both records if both steps make changes. The original solve steps expect the initial render. Use the updated handoff for subsequent checks.
3. **Keep the receipts honest.** Solve intent excludes views, but source receipts include the exact manifest bytes. The handoff repeats explicit login intake for the changed Core environments. Existing archives stay in the configured source cache. Prior receipt and log bytes go into that lane's history. Other valid receipts are retained. With no previous intake, all eight need fetching. Verify **8/8 locks unchanged** and **8/8 fetch receipts**, then review any archive warnings in handoff section 2. Never edit receipts by hand.
4. Keep the printed shared workspace, review tools, preparation Python and Spack checkout paths private. Use these paths in the blocks below. The operator session can remain closed. Each block runs in its own shell.
5. For uninstalled or partial Core packages, return to handoff section 4 and continue the same locks. Use **all** to continue the stack or **resume** for one interrupted lane. The context may be login or compute where permitted. A completed hash is reusable. A partial package can restart. Use the block below only for fully installed Core lanes.
6. Wheat gets the shared templates on a fresh render. Use the existing-workspace block on Wheat only with matching Trial 002 evidence. Never apply it to a Trial 001 workspace or assume a platform compiler without reviewing the catalog.

### Regenerate installed Core views

Use a clean login Bash shell after source clearance. This refreshes the selected installed Core view and its restricted package module sets. No fetch, solve, installation or public release occurs. Pick one compiler when the other is unfinished. Only choose both if both are installed.

```bash
(
  set -eo pipefail
  umask 077
  read -r -p 'Absolute verified shared workspace: ' ws </dev/tty
  [[ $ws = /*/restricted/workspaces/*/initial-conversion-trials/*-trial-002 && ! -L $ws ]] || exit 1
  cd "$ws"
  grep -Fxq '# CSE merged Foundation v1' cse-build || { echo 'Run handoff section 1 first.'; exit 1; }
  paths=(environments/*/core/spack.lock)
  [[ ${#paths[@]} == 2 ]] || exit 1
  printf '%s\n' "${paths[@]}"
  read -r -p 'Installed compiler directory name, or both: ' pick </dev/tty
  snapshot=$(mktemp "${WORKDIR:?}/foundation-locks.XXXXXX")
  sha256sum environments/*/*/spack.lock > "$snapshot"
  ./cse-build login verify
  count=0
  for path in "${paths[@]}"; do
    family=${path#environments/}
    family=${family%%/*}
    [[ $pick == both || $pick == "$family" ]] || continue
    ./cse-build login modules --environment "$family/core"
    count=$((count+1))
  done
  [[ $count -gt 0 ]] || { echo 'No matching compiler.'; exit 1; }
  sha256sum -c "$snapshot"
  ./cse-build login permissions
  ./cse-build login verify
)
```

**Hold on a conflict.** Spack 1.2.2 can update restricted views during install and can choose a file silently for a duplicate path. CSE runs Spack's merge analysis with the selected roots before explicit Core regeneration and before presenting entries. A file/file or file/directory conflict stops the operation. The post-check resolves headers and shared libraries to the installed root prefixes. A failed check can leave a restricted tree requiring repair. Never expose it, delete the conflicting file, change merge order, or switch to per-package Foundation projections. Record the path, both owners and hashes, resolve packaging or placement with review, and repeat the affected checks. A recipe change follows normal controlled intake.

**Recovery.** With writers stopped, retain the printed transaction record. The following block previews a rollback or recovery. Use recovery only for interrupted transactions. Restore only when reverting the correction is intended and the guards match. A restore can also undo a simultaneous launcher context update. The record protects workspace inputs. It does not revert generated views, receipts, installed packages or publication. Revalidate sources and regenerate affected views under an approved policy before exposing anything.

```bash
(
  set -eo pipefail
  read -r -p 'Absolute verified shared workspace: ' ws </dev/tty
  read -r -p 'Review tools directory from section 1: ' tools </dev/tty
  read -r -p 'Preparation Python from section 1: ' py </dev/tty
  read -r -p 'Absolute Foundation transaction record.json: ' record </dev/tty
  read -r -p 'Action (restore or recover): ' action </dev/tty
  case "$action" in restore|recover) ;; *) exit 1 ;; esac
  [[ $ws = /* && $record == "$ws"/.cse-control-refresh/*/record.json ]] || exit 1
  cmd=("$py" -B "$tools/refresh-workspace-controls.py" --workspace "$ws" "--$action-from" "$record")
  "${cmd[@]}" --dry-run
  read -r -p 'Type APPLY only after checking the preview: ' answer </dev/tty
  [[ $answer == APPLY ]] || exit 1
  "${cmd[@]}"
)
```

## What a consumer sees

[One build workflow for CSE users](CRAY-CONSUMERS.md) covers serial, MPI, Make and CMake examples.

[Open the complete mock inventory](MOCK-LOAD-INVENTORY.md) for all 43 package requests on each of the eight surfaces, including their simulated Tcl load order.

| Stage | Visibility and identity | Boundary |
|---|---|---|
| Clean shell | Only the release's entrances root is added to MODULEPATH | Never add a backing compiler or payload path directly |
| One compiler entry | Loads built GCC or the approved site compiler chain, sets CSE_CC, CSE_CXX, CSE_FC and STACK_COMPILER, exposes Foundation, Core, Common and selectors | Compiler entries conflict. Read actual public names from the rendered workspace README |
| Core and Common | Individually selectable tools and libraries under cse/name/version | No Serial or MPI choice required |
| Serial | Adds only the selected compiler's serial package path | Conflicts with MPI |
| MPI | Adds only that compiler's mpi-provider lane. Loads a built provider or uses the reviewed external interface | Conflicts with Serial. On Cray, built GCC uses the recorded wrapper metadata. CCE checks site prerequisites, requests the reviewed Cray MPICH version and rejects a different active version |
| Package | The public Tcl file uses its selected view prefix and eligible direct runtime dependency modules | Never infer a dependency from the default or newest module version |
| Switch or reload | Start a clean consumer shell, select the desired entry and lane again, and load the requested package | A same-name module from a previous lane can already be resident. Reloading the name alone is insufficient |

### Membership and projections

| Group | Rendered public model per surface |
|---|---|
| Foundation | zlib 1.3.1, xz 5.4.6, zstd 1.5.6. No package modules. One approved version of each per compiler surface. Different compiler hashes are expected |
| Core | CMake 3.31.12 and 4.4.2, Ninja, pkgconf, Git, Python 3.8.20, 3.10.20 and 3.12.13, GSL 2.6 and 2.8, SQLite 3.51.2 and 3.53.1 |
| Core independent | Miniforge3 26.9.4-1 in its own module set, beside Core |
| Common | Netlib LAPACK 3.10.1 and 3.12.1, Gnuplot 5.4.10 and 6.0.0 |
| Serial and MPI | Two HDF5, NetCDF-C, NetCDF-Fortran, NetCDF-C++4, FFTW and Boost choices per lane. FFTW 3.3.10 and 3.3.11, Boost 1.81.0 and 1.90.0 |
| Additional MPI | Dakota 6.23.0 and 6.24.0. Its roster constraints include Python 3.12.13, LAPACK 3.12.1 and MPI Boost 1.90.0. Check actual emitted loads and linked libraries separately |

**43 user package choices per compiler** = 13 Core including Miniforge, 4 Common, 12 Serial and 14 MPI. This counts separate versions and lanes, excluding Foundation and producer modules. The [roster](roster.yaml) owns these constraints. Unpinned tool versions come from the actual lock.

The Core Foundation group selects roots only and symlinks their contents directly into `<views>/<compiler>/foundation`. Subdirectories exist when supplied by a root. No empty lib64 directory is required when all libraries use lib. Standard package views keep name/version projections. The two C++ bindings also include their NetCDF-C and HDF5 versions in **both** the view path and module name. Separate compiler and lane directories make repeated public names intentional.

| Search variable | Precedence immediately after the entry, relative to Foundation |
|---|---|
| CPATH | include |
| LIBRARY_PATH, LD_LIBRARY_PATH | lib64 then lib |
| PKG_CONFIG_PATH | share/pkgconfig, lib64/pkgconfig, lib/pkgconfig |
| CMAKE_PREFIX_PATH | Foundation root |
| PATH | bin |
| MANPATH | share/man |

Explicit compiler flags, wrapper policies, RPATH and subsequent module changes can alter selection. The Linux qualification below checks actual resolution.

## NetCDF dependency map

| Binding requested after choosing the lane | NetCDF-C | HDF5 |
|---|---|---|
| cse/netcdf-fortran/4.6.0 or cse/netcdf-cxx4/4.3.1-netcdf4.9.2-hdf51.10.6 | cse/netcdf-c/4.9.2 | cse/hdf5/1.10.6 |
| cse/netcdf-fortran/4.6.2 or cse/netcdf-cxx4/4.3.1-netcdf4.10.0-hdf52.1.0 | cse/netcdf-c/4.10.0 | cse/hdf5/2.1.0 |

A direct NetCDF-C request starts in the middle column. Both rows apply to Serial and MPI on both surfaces. HDF5 and NetCDF-C must match the MPI variant of the selected lane.

1. The [roster](roster.yaml) pins the intended chain. The lock verifier checks reachable versions and compiler policy.
2. Spack's [module configuration](templates/_partials/modules.yaml.j2) selects exposed packages. Direct autoload follows direct link/run dependencies eligible for that module set. Build-only tools and filtered nodes do not automatically become module loads. A module in another set, such as Core Python for Dakota, needs explicit checking.
3. The generated Tcl uses versioned `depends-on` entries. Loading Fortran or C++ requests NetCDF-C, which requests its HDF5. The actual DAG can include additional direct edges. The audit compares emitted direct loads with locked eligible roots and requires **the same concrete hash** for each step of the NetCDF chain. HDF5 links to Foundation zlib without a separate zlib module.
4. Generated package modules declare a conflict with their own package family. If older HDF5 is loaded while requesting the newer chain, a clean conflict or an explicitly verified site-managed replacement is required. An accepted request with the old library still active fails qualification. Prefer a fresh shell. When unloading manually, remove the binding, then remaining NetCDF-C and HDF5 loads, then the lane and compiler. Recheck the module list because dependency reference counting varies by site.

## Run the offline mock

This is a disposable model with synthetic systems, package prefixes, dependency graphs and file contents. It never activates the workspace or runs a solver or installer. Use a development Python with PyYAML and Jinja2, an approved local Spack 1.2.2 source checkout and tclsh. The original owner can use the control paths printed by handoff section 1. No site catalogs, caches or credentials are needed.

```bash
(
  set -eo pipefail
  umask 077
  read -r -p 'Review tools directory from section 1: ' tools </dev/tty
  read -r -p 'Python with PyYAML and Jinja2: ' py </dev/tty
  read -r -p 'Approved Spack 1.2.2 checkout: ' sp </dev/tty
  parent=$(mktemp -d "${WORKDIR:?}/module-model.XXXXXX")
  "$py" -B "$tools/mock-cse-modules.py" --spack-root "$sp" --output "$parent/mock"
  echo "Private load records $parent/mock/loads.json"
)
```

For an independent development checkout, the review tools directory is `pilots/cse-pilot/scripts`. The [mock](scripts/mock-cse-modules.py) renders the shared manifests, module configuration, compiler entries and selectors. It uses Spack's spec formatter, projection matching, direct dependency selection, merge logic and Tcl template. It disables the automatic recipe checkout. [The Tcl harness](scripts/mock-load.tcl) interprets a limited set of module operations in fresh processes.

| Site model | Compiler surfaces | MPI model | Environments | Package loads | Wrong HDF5 requests |
|---|---|---|---:|---:|---:|
| Blueback | GCC, CCE | External Cray MPICH | 8 | 86 | 24 |
| Fran | GCC, CCE | External Cray MPICH | 8 | 86 | 24 |
| Raider | GCC, AOCC | Built OpenMPI | 8 | 86 | 24 |
| Wheat | GCC, Intel oneAPI example | Built OpenMPI | 8 | 86 | 24 |
| Total | 8 compiler surfaces | | 32 | 344 | 96 |

Expected results include **32 environments, 344 loads, 96 negative loads**. Inspect `loads.json` for the request, direct module dependencies and complete simulated load list. Each site has `render/<compiler>/<lane>` for the manifest, policy and synthetic graph, `views` for projected paths and `modules` for Tcl files. Mock versions for unpinned tools are placeholders. Never put this tree on a consumer MODULEPATH.

The fixture explicitly constructs the NetCDF chains. Other package roots exercise naming, visibility and selection with simplified edges. The model does not evaluate full recipes, real compiler matching, binary compatibility, native module-manager unload/swap behavior or scheduler launches. A test conflict in the shim cannot certify a site's conflict policy.

## Audit the installed modules

**All owners** — Complete [handoff Section 1](TRIAL-002-HANDOFF.md#1-enable-login-and-compute-builds) before copying presentation files. That block handles the CCE selector on Blueback and Fran automatically.

After all eight installations and restricted package module refreshes, with writers stopped, run the following from a clean login shell before exposing the compiler entries. The [audit](scripts/audit-cse-modules.py) reads the existing manifests' module policies, lockfiles and generated Tcl. The JSON maps every visible package to its hash, direct module loads and, for NetCDF, the provider hashes. This is a read-only check. Hold on a missing module, mismatched hash, unexpected load, projection collision or variant mismatch. Preserve the printed diagnostic and verify the recorded lane and policy before any regeneration.

```bash
(
  set -eo pipefail
  umask 077
  read -r -p 'Absolute verified shared workspace: ' ws </dev/tty
  read -r -p 'Review tools directory from section 1: ' tools </dev/tty
  read -r -p 'Preparation Python from section 1: ' py </dev/tty
  cd "$ws"
  grep -Fxq '# CSE merged Foundation v1' cse-build || exit 1
  ./cse-build login verify
  report=$(mktemp "${WORKDIR:?}/module-audit.XXXXXX")
  "$py" -B "$tools/audit-cse-modules.py" --workspace "$PWD" > "$report"
  echo "PASS — private dependency audit $report"
)
```

After reviewing the report, the operator may expose the restricted entrances for team verification. Do this only in the approved restricted build workspace. This writes the compiler entry and lane modules and checks both Foundations. It does not authorize production publication.

```bash
(
  set -eo pipefail
  read -r -p 'Absolute verified restricted workspace after audit: ' ws </dev/tty
  [[ $ws = /*/restricted/workspaces/*/initial-conversion-trials/*-trial-002 && ! -L $ws ]] || exit 1
  cd "$ws"
  grep -Fxq '# CSE merged Foundation v1' cse-build || exit 1
  ./cse-build login publish-modules
)
```

## Qualify in a clean Linux consumer shell

Run under a permitted Linux compute allocation. Use two clean consumer sessions per system at minimum, one for each compiler entry. Start without a previous CSE release, lane, personal compiler, Conda or Spack environment. Keep required site initialization. Read the recorded entrance root and exact compiler entry from the generated README or restricted publish output. Use a clean account with read access to the probe, or stage the reviewed probe in the approved team tools directory. No builder activation is required.

The [probe](scripts/qualify-foundation.py) checks initial search order, compiles without explicit include or library paths, inspects the header trace, linker trace and dynamic loader, and compares header and runtime versions for all three libraries. Use the selected compiler's reviewed equivalent tracing method if it cannot supply these traces. Keep an unsupported trace on hold. Do not treat it as successful resolution.

```bash
(
  set -eo pipefail
  umask 077
  read -r -p 'Restricted entrances root: ' entrances </dev/tty
  read -r -p 'Exact entry, e.g. cse/init-GCC: ' entry </dev/tty
  read -r -p 'Review tools directory containing qualify-foundation.py: ' tools </dev/tty
  [[ $entrances = /*/entrances && $entry == cse/* && -z ${STACK_INIT_MODULE:-} ]] || exit 1
  module use "$entrances"
  module load "$entry"
  module list
  log=$(mktemp "${WORKDIR:?}/foundation-consumer.XXXXXX")
  echo "Private evidence $log"
  python3 -B "$tools/qualify-foundation.py" 2>&1 | tee "$log"
)
```

### Exercise NetCDF and switching

Run this block in a fresh shell for each binding, generation, compiler and lane being qualified. Select **C**, **Fortran** or **CXX**, then **older** or **current**. The block uses a subshell to avoid carrying state to the next test. Confirm the listed modules, origin directories and dependency paths against the audit JSON. A zero exit code alone does not establish runtime selection.

```bash
(
  set -eo pipefail
  read -r -p 'Restricted entrances root: ' entrances </dev/tty
  read -r -p 'Exact entry, e.g. cse/init-CCE: ' entry </dev/tty
  read -r -p 'Lane (Serial or MPI): ' lane </dev/tty
  read -r -p 'Binding (C, Fortran or CXX): ' binding </dev/tty
  read -r -p 'Generation (older or current): ' generation </dev/tty
  [[ -z ${STACK_INIT_MODULE:-} && $entrances = /*/entrances && $entry == cse/* ]] || exit 1
  case "$lane" in Serial|MPI) ;; *) exit 1 ;; esac
  case "$generation" in
    older) nc=4.9.2; h5=1.10.6; nf=4.6.0 ;;
    current) nc=4.10.0; h5=2.1.0; nf=4.6.2 ;;
    *) exit 1 ;;
  esac
  case "$binding" in
    C) target=cse/netcdf-c/$nc ;;
    Fortran) target=cse/netcdf-fortran/$nf ;;
    CXX) target=cse/netcdf-cxx4/4.3.1-netcdf$nc-hdf5$h5 ;;
    *) exit 1 ;;
  esac
  module use "$entrances"
  module load "$entry"
  module load "$lane"
  module load "$target"
  [[ $STACK_INIT_MODULE == "$entry" && $STACK_LANE == "$lane" ]] || exit 1
  module list
  module show "$target"
  module show "cse/netcdf-c/$nc"
  module show "cse/hdf5/$h5"
  command -v nc-config
  nc-config --version
  nc-config --has-parallel4
  module unload "$target"
  module list
)
```

Run a second, isolated negative case with the opposite HDF5 preloaded. In the preceding block insert the following immediately before loading the target. Inspect any automatic replacement. On a rejected load, check that the surrounding session remains consistent. Retest in a fresh shell with the desired chain.

```bash
if [[ $h5 == 2.1.0 ]]; then other=1.10.6; else other=2.1.0; fi
module load "cse/hdf5/$other"
module list
```

Retain consumer evidence under the approved restricted location. Check HDF5 and NetCDF headers, final linked paths and loaded shared objects with a real application in both lanes. Run cross-node MPI and parallel I/O after installation. Keep source integrity review, hardening verification, SBOM validation, release membership and signing separate.

### Implementation references

- [Spack 1.2.2 view selection and regeneration](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/environment/environment.py) and [file merge behavior](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/filesystem_view.py)
- [Spack module eligibility and dependency selection](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/modules/common.py) and [Tcl rendering](https://github.com/spack/spack/blob/v1.2.2/share/spack/templates/modules/modulefile.tcl)
- [Compiler entry](templates/_partials/compiler-front-door.j2), [Serial selector](templates/_partials/serial-lane.j2), [MPI selector](templates/_partials/mpi-lane.j2) and [package view projections](templates/_partials/payload-spack.yaml.j2)
