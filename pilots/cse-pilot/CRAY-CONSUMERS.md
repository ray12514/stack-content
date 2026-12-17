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

Use [Trial 002 fetch and builder handoff, Section 1](TRIAL-002-HANDOFF.md#1-enable-login-and-compute-builds)
on every system. The owner runs one block. It selects the native CCE update
automatically on Blueback and Fran. Raider and Wheat use their OpenMPI
selectors and skip that update. There is no additional command here.

The native CCE update compares the reviewed module against the locked Cray
MPICH version. It journals changes to the workspace selector under the
maintenance lock. It leaves locks, installed packages and source receipts
intact. A separate Foundation manifest correction can invalidate Core receipts.

After installations, [audit the installed modules](FOUNDATION-AND-MODULES.md#audit-the-installed-modules)
in the restricted tree. Complete the live checks above before release.
