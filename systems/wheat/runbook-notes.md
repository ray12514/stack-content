# Wheat system notes

Start with [the copy-and-paste update for Wheat](UPDATE.md) for the current launcher, build and module pass.

For the current update, follow [the four-system readiness procedure](../../pilots/cse-pilot/SYSTEM-READINESS.md).
Verify Intel/GCC identities, the recorded external module chains and the built MPI provider before cache admission.

Use `stack-planning/docs/runbook.md` for every common command and gate. This
file records only Wheat-specific facts and open checks.

## System identity

- Platform: generic Linux.
- Scheduler: PBS.
- GPU builds: outside the Initial Conversion Trials.

## Provisional module snapshot (2026-08-12)

The screenshot shows the following baseline. Cluster Inspector must verify the
driver family, versions, prefixes, and complete module chains before they are
used in values files.

- `intel/2024.2.1/compiler/latest`
- `intel/2024.2.1/compiler-rt/latest`
- `intel/2024.2.1/tbb/latest`
- `gcc/12.2.1` as a loaded default

The module names suggest the LLVM-based oneAPI compiler, but the profile must
decide from the actual drivers. Report `oneapi` for `icx`, `icpx`, and `ifx`;
report Classic Intel only if `icc`, `icpc`, and `ifort` are the provided
drivers.

## Trial surfaces

| Surface | Compiler | MPI |
|---|---|---|
| Shared CSE | GCC 12.5.0 | CSE-built OpenMPI 4.1.8 |
| Platform | Intel 2024.2.1 provider verified by drivers | CSE-built OpenMPI 4.1.8 |

The static scope path retains the observed provider identity. The values file
uses the manifest's Spack `package` identity. Build OpenMPI separately with
each compiler surface.

For an LLVM-based oneAPI platform surface, the generated workspace also
includes the verified GCC seed scope. That GCC is present only to provide the
`gcc-runtime` dependency required by `intel-oneapi-runtime`; Wheat payload roots
remain bound to the oneAPI compiler.

## Verify or recover the GCC `+binutils` producer

The complete GCC 12.5.0 policy is owned by the CSE trial blueprint in Stack
Content. It requires `+binutils` on the producer and prefers that provider for
C/C++/Fortran. Foundation, Core, build-tool, MPI, and payload groups order and
expose the producer through `needs: [compiler]` and select it through the
conditional `%cse_shared` toolchain. `needs` and soft preferences alone do not
select the producer; they can leave Wheat's older external GCC eligible for
downstream roots. The older bootstrap GCC remains available only to build the
managed producer. This policy is not supplied by Cluster Inspector,
`render-static`, or the static catalog.

After loading the Wheat operator session, verify the source, generated
environment inputs, and concrete locks in that order:

```bash
source "$CSE_OPERATOR_SESSION_FILE"

git -C "$CONTENT" pull --ff-only origin codex/simplified-render-plan
git -C "$CONTENT" log -1 --oneline

grep -R -n --include=spack.yaml \
  "gcc@12.5.0+binutils languages='c,c++,fortran'" \
  "$BUILD_WORKSPACE/environments/gcc"

grep -R -n --include=spack.yaml \
  '%cse_shared' \
  "$BUILD_WORKSPACE/environments/gcc"

grep -n '%c=gcc@12.5.0+binutils' \
  "$BUILD_WORKSPACE/configs/surfaces/shared/toolchains.yaml"

"$CSE_PYTHON" \
  "$BUILD_WORKSPACE/scripts/verify-lockfiles.py" \
  --workspace-only

cd "$BUILD_WORKSPACE"
./cse-build login verify
```

The first `grep` must show one managed producer in each GCC environment. The
second must show the toolchain selector on every downstream root group, and the
third must show the generated C-language binding. The workspace-only gate
checks the producer, all required `needs` relationships, and the conditional
toolchain. After concretization, `verify` also checks that every GCC-surface
root uses the one producer hash.

If the managed producer, toolchain include, `%cse_shared` selectors, or `needs`
relationships are absent, or verification reports mixed compiler hashes, a
controls-only refresh is insufficient because it preserves the old environment
YAML and lockfiles.

If the failure is instead a second builder's permission error in the workspace,
source or misc cache, views, modules, or file-backed build cache, use the common
runbook's shared generated-content permission recovery. That controls-only
refresh is sufficient for this distinct issue: it installs the shared
finite-command permission repair and explicit `permissions` handoff, and keeps
the mutable misc cache in a builder-named
partition, while preserving Wheat's environment YAML, existing locks, and
installed packages. If a recursive `chmod 660` removed directory search bits,
the owning builder must first use the runbook's exact-root repair. Do not run
the full reset below for a permission error alone.

### Current Wheat pre-install reset

Use this exact quick fix when Wheat reports two GCC 12.5.0 hashes, a producer
hash mismatch, or an old `gcc@12.5.0~binutils` hash and no package installation
from those locks has been accepted. Stop any running concretization with
`Ctrl-C`, then replace the generated workspace inputs and locks from the current
Stack Content blueprint:

```bash
source "$CSE_OPERATOR_SESSION_FILE"

git -C "$CONTENT" pull --ff-only origin codex/simplified-render-plan
git -C "$CONTENT" log -1 --oneline

"$CSE_PYTHON" "$STACK_COMPOSER" init-workspace \
  --blueprint "$CONTENT/pilots/cse-pilot" \
  --catalog "$CATALOG" \
  --values "$BUILD_VALUES" \
  --output "$BUILD_WORKSPACE" \
  --overwrite

cd "$BUILD_WORKSPACE"
./cse-build login concretize
./cse-build login verify
```

This reset does not regenerate the Wheat profile or static catalog and does not
remove an older GCC prefix from the shared Spack store. `concretize --fresh`
does not reuse installed dependencies; the conditional toolchain selects the
managed `+binutils` producer in all four GCC environments. If installation from
the old locks was already attempted or accepted, preserve its lock evidence and
use the main runbook's release recovery policy instead of this pre-install
reset.

Do not select an arbitrary latest external GCC for that runtime dependency.
The helper reuses the same newest verified compiler older than GCC 12.5.0 that
the reviewed catalog selects to build the GCC 12.5.0 producer. Use
`CSE_SHARED_COMPILER_SEED_REF` only when catalog review deliberately selects a
different installed GCC scope.

For Step 7, use `gcc@12.5.0` and build-sourced `openmpi@4.1.8` for the shared
surface. For the platform surface, copy the exact provider reference reported
by the live profile: `oneapi@...` for `icx`/`icpx`/`ifx`, or `intel@...` for
`icc`/`icpc`/`ifort`. Do not translate the module suite label into a compiler
product version by guess. Both MPI selections use `openmpi@4.1.8` with
`source=build`. Record the reviewed node contexts with the other Step 7
selections:

```bash
export CSE_LOGIN_NODE_TYPE="login"
export CSE_COMPUTE_NODE_TYPE="cpu_compute"
```

These values assume the standard context keys. Replace either value when
Wheat's catalog uses a different exact key.

## Required profile and catalog checks

- Verify whether the compiler drivers are oneAPI or Classic Intel.
- Preserve the complete Intel runtime/compiler module chain.
- Capture the supported fabric userspace and choose an explicit OpenMPI fabric
  policy before the build solve.
- Confirm the platform compiler scope contains exact driver paths.
- Confirm no site MPI is selected merely because it is loaded by default.

For the LLVM-based oneAPI 2024.2.1 surface, the reviewed profile and generated
catalog deliberately use two related prefixes. Name the reviewed suite root
once and derive the verified driver component from it:

```bash
export WHEAT_ONEAPI_SUITE_ROOT="<profile-selected oneAPI suite root>"
export WHEAT_ONEAPI_DRIVER_ROOT="$WHEAT_ONEAPI_SUITE_ROOT/compiler/2024.2"
```

The profile retains `$WHEAT_ONEAPI_DRIVER_ROOT` as the verified compiler
component. The generated `intel-oneapi-compilers` external must use
`$WHEAT_ONEAPI_SUITE_ROOT`.

Its `extra_attributes.compilers` entries must point to `icx`, `icpx`, and
`ifx` below the verified component directory exactly once. Reject the catalog
if any compiler scope contains
`compiler/2024.2/compiler/2024.2`. Spack's oneAPI package appends the component
directory to its external prefix; using the component directory as that prefix
causes the repetition.

This correction does not require a new Cluster Inspector profile: the observed
profile fact is valid. After updating and rebuilding Stack Composer, rerun the
common runbook's Step 6 `render-static` command with `--overwrite`, inspect the
oneAPI compiler scope, and rerun `init-workspace --overwrite` before creating
new lockfiles. Do not edit the generated catalog or workspace YAML by hand.

## Current run record

- Profile release/date:
- Catalog release/path:
- Restricted build values/workspace:
- Selected Intel provider/package identity:
- Selected Intel module chain and driver paths:
- Selected OpenMPI fabric policy:
- CSE roots and build stage:
- Work-tree review status:
- Exact next command:
