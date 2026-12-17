# One build workflow for CSE users

## Same source, same commands

Start in a clean consumer shell with the site's CSE entrance directory registered.
For a given project, **only the first line changes** when switching compilers.
Use the exact entry available for your release. The Trial 002 Cray choices are
`cse/init-GCC` and `cse/init-CCE`. Start a fresh shell for each choice.

**Trial availability.** The GCC plus external Cray MPICH selector is a restricted
qualification candidate. The current publisher withholds it. Use the MPI example
only where the selector has been qualified and exposed. An unavailable selector
is a stop. Ask the release owner to check its status. Avoid adding a second MPI
provider or pointing users at a workspace directory.

### Serial project

For an existing C source in the current directory, run these lines together.
Substitute the CCE entrance for the first line to repeat on CCE.

```bash
module load cse/init-GCC &&
module load Serial &&
"$CSE_CC" -c example.c -o "example-$CSE_COMPILER-serial.o"
```

### MPI project

Use the same pattern in a fresh shell with an MPI source file.

```bash
module load cse/init-CCE &&
module load MPI &&
"$CSE_MPICC" mpi_hello.c -o "mpi_hello-$CSE_COMPILER"
```

Use the site's approved job launcher in an allocation. The compiler choice
does not select a launcher. An MPI compile alone cannot qualify the runtime.

| Language | Serial | MPI |
|---|---|---|
| C | `"$CSE_CC"` | `"$CSE_MPICC"` |
| C++ | `"$CSE_CXX"` | `"$CSE_MPICXX"` |
| Fortran | `"$CSE_FC"` | `"$CSE_MPIFC"` |

### One build script for both compilers

After selecting either entrance and one lane, use this same block for a project
whose Makefile accepts CC, CXX and FC. Run in a fresh project build tree per
compiler and lane. The assignments apply to this invocation only.

```bash
(
  set -eu
  case "${CSE_LANE:-}" in
    Serial) make CC="$CSE_CC" CXX="$CSE_CXX" FC="$CSE_FC" ;;
    MPI)    make CC="$CSE_MPICC" CXX="$CSE_MPICXX" FC="$CSE_MPIFC" ;;
    *) echo 'Load Serial or MPI first' >&2; exit 1 ;;
  esac
)
```

For a CMake project use a distinct directory per release, compiler and lane.
CMake caches the compiler on the first configure. Check the project's own
MPI detection if it explicitly sets different wrappers.

```bash
(
  set -eu
  case "${CSE_LANE:-}" in
    Serial) export CC="$CSE_CC" CXX="$CSE_CXX" FC="$CSE_FC" ;;
    MPI)    export CC="$CSE_MPICC" CXX="$CSE_MPICXX" FC="$CSE_MPIFC" ;;
    *) echo 'Load Serial or MPI first' >&2; exit 1 ;;
  esac
  build="build-$STACK_RELEASE-$CSE_COMPILER-$CSE_LANE"
  cmake -S . -B "$build"
  cmake --build "$build"
)
```

### Load only the package you need

For example, after selecting either lane, load the same Fortran NetCDF module.

```bash
module load cse/netcdf-fortran/4.6.2 && module list
```

Expect NetCDF-C 4.10.0 and HDF5 2.1.0 from **that compiler and lane**.
The [package inventory](MOCK-LOAD-INVENTORY.md) maps both supported NetCDF
chains. Use your project's usual library discovery or link options. A module
load does not insert library arguments into arbitrary compile commands.
Foundation comes from the compiler entry. Core and Common packages can be
loaded individually. Serial and MPI are mutually exclusive.

## What the selectors handle

| Selection | Serial compiler commands | MPI compiler commands |
|---|---|---|
| Managed GCC on Cray | gcc, g++, gfortran | Recorded Cray MPICH mpicc, mpicxx, mpifort paths bound to that GCC with MPICH overrides |
| Site CCE | The reviewed compiler commands. A PrgEnv chain selects cc, CC, ftn. Direct CCE selects craycc, crayCC, crayftn | cc, CC, ftn with the exact reviewed Cray MPICH module |
| Other site compilers | Commands from the approved compiler entry | The lane's approved provider wrappers |

The public contract is the six CSE variables above. A bare `mpicc` can resolve
differently on each system. CSE adds no global compiler aliases. The existing
GCC MPI wrapper exports remain in place. Compiler-specific optimization options
and Fortran module files can differ across compilers.

The CCE entry owns its compiler chain. The MPI selector checks other recorded
prerequisites, rejects a conflicting Cray MPICH version and requests the exact
provider through the module system. If a clean shell cannot load it, stop and
review the site module chain with the release owner. The user should never need
to guess a PrgEnv, add manual MPI flags or choose an MPI version.

## Release checks on each Cray system

1. Run the [clean Linux checks](FOUNDATION-AND-MODULES.md#qualify-in-a-clean-linux-consumer-shell)
   for both compilers. Verify the selected compiler backend, Foundation headers,
   library links and runtime paths. Exercise the site module tool's load, unload
   and reload behavior with no provider, the matching provider and a conflicting
   provider. Confirm the previous shell state is restored after unload.
2. Check C, C++ and Fortran serial and MPI builds with the same scripts on each
   surface. Confirm the actual MPI wrapper backend and linked libraries against
   the reviewed compiler and provider. Check NetCDF and HDF5 versions and paths
   in fresh shells, including after changing compiler or lane.
3. In the restricted qualification environment run MPI across two distinct
   compute nodes using the approved launcher. Record rank placement, compiler,
   MPI and library provenance, collective results and parallel I/O. Keep GCC
   MPI withheld until site qualification and a reviewed publication change.
   The mock exercises module selection and command routing only.

References include the [modulefile dependency commands](https://modules.readthedocs.io/en/latest/modulefile.html),
[GNU Make command-line variables](https://www.gnu.org/software/make/manual/html_node/Overriding.html)
and [CMake compiler selection](https://cmake.org/cmake/help/latest/variable/CMAKE_LANG_COMPILER.html).

## Update an existing Cray workspace before module exposure

**Owner only, Blueback or Fran, once per workspace.** Complete
[handoff section 1](TRIAL-002-HANDOFF.md#1-enable-login-and-compute-builds)
for the Foundation and launcher correction first. If already complete, start here.
Wait until all writers are idle and any interrupted recovery is finished. Use the
same clean login Bash and original WORK_ROOT as in the handoff. Paste this
whole block and enter the system name. It uses the saved preparation Python,
checks eight locks against solve evidence and stages only the native CCE MPI
selector under the workspace maintenance lock. The permissions pass maintains
the existing shared access policy. This does not solve, fetch sources, install
or publish anything. Raider and Wheat need no selector migration.

```bash
(
  set -eo pipefail
  umask 077
  stop() { printf 'HOLD — %s\n' "$*" >&2; exit 1; }
  [[ -z ${SPACK_ENV:-} && -z ${CONDA_PREFIX:-} && -z ${VIRTUAL_ENV:-} ]] || stop 'Use a clean login Bash shell.'
  read -r -p 'Current Cray system (fran or blueback): ' site </dev/tty
  case "$site" in fran|blueback) ;; *) stop 'Check the Cray system name.' ;; esac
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
  locks=(environments/{gcc,cce}/{core,common,serial,mpi-cray-mpich}/spack.lock)
  found=(environments/*/*/spack.lock)
  [[ ${#found[@]} == 8 ]] || stop 'Expected eight existing locks. Do not solve here.'
  for lock in "${locks[@]}"; do
    [[ -s $lock && ! -L $lock ]] || stop "Missing or linked $lock"
  done
  private=$(mktemp -d "${WORK_ROOT:?}/$release-selector.XXXXXX")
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
  pin=89dda4b33c8fe6666d3f56f32bdd6c3611b0478b
  dir="$WORK_ROOT/selector-controls-$pin"
  export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=false PYTHONDONTWRITEBYTECODE=1
  if [[ ! -e $dir && ! -L $dir ]]; then
    echo 'Getting pinned selector controls from public stack-content'
    git -c credential.helper= clone --no-checkout --single-branch --branch codex/cse-trial-closure-restart \
      https://github.com/ray12514/stack-content.git "$dir"
    git -C "$dir" checkout --detach "$pin"
  fi
  [[ -O $dir && ! -L $dir && -d $dir/.git && ! -L $dir/.git ]] || stop 'Check the separate controls checkout.'
  actual=$(git -C "$dir" rev-parse HEAD)
  changes=$(git -C "$dir" status --porcelain --untracked-files=all)
  [[ $actual == "$pin" && -z $changes ]] || stop 'Keep changed checkout for review. Use the exact pinned controls.'
  echo "Controls commit $pin" | tee "$private/selector-update.log"
  grep -Fxq '# CSE merged Foundation v1' cse-build || stop 'Complete handoff section 1 first.'
  ./cse-build login verify 2>&1 | tee "$private/verify-before.log"
  helper="$dir/pilots/cse-pilot/scripts/refresh-cray-selector.py"
  "$CSE_PYTHON" -B "$helper" --workspace "$PWD" --apply 2>&1 | tee -a "$private/selector-update.log"
  ./cse-build login permissions 2>&1 | tee "$private/permissions.log"
  ./cse-build login verify 2>&1 | tee "$private/verify-after.log"
  sha256sum -c "$private/locks.sha256"
  echo "CHECKED $release | CCE MPI selector ready for restricted staging | 8/8 locks unchanged"
  echo "Private evidence $private"
)
```

Expect a refresh record or `CCE MPI selector already current`, then the final
`8/8 locks unchanged`. Keep the private evidence and record. If the helper
reports a mismatch, compare the CCE MPI lock, the catalog's versioned module
and the selector's prerequisite. Preserve any local edits. Avoid substituting
a default provider or editing lock files. For rollback use the recorded
transaction with [control restore](CONTROL-REFRESH.md) from this selector
checkout. An already staged copy needs a separate publication pass.

When installations are complete, continue with
[Audit the installed modules](FOUNDATION-AND-MODULES.md#audit-the-installed-modules).
That step copies the workspace presentation files into the restricted module
tree. Use the release checks above before exposing the release to users.
