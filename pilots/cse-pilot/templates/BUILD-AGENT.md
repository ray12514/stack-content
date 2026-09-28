# Continue the existing CSE build

Read `BUILD-CONTEXT.yaml` first. It maps this workspace's actual system,
compiler surfaces, environment order, deployment roots, snapshots and journals.
Resolve its relative paths from this directory. It is a navigation index;
the referenced manifests and configuration remain authoritative. For this
delegation, finish the existing **platform/CCE build on the login node** and
leave module presentation for the next phase. Confirm `workspace.role: build`
and that the recorded platform compiler is the requested one before proceeding.

The operator's instruction to finish the build authorizes diagnosing failures,
preparing and editing complete package overlays, applying reviewed corrections,
selected reconcretization and retries. Carry out those routine steps without
asking for confirmation for every package. Do not broaden that instruction to
changing compiler/package versions, root specs, target, Spack/builtin pins,
deployment paths, install-tree padding, or completed shared/GCC locks. If the
evidence requires a change to those inputs, report the exact proposed change
and reason to the operator.

## Start and retain a checkpoint

Run commands from this existing workspace. Do not initialize a replacement
workspace or regenerate its catalog. `cse-build` prepares each finite command's
Spack, stages, modules and paths; no interactive shell automation or prior Spack
activation is needed. The site must provide `WORKDIR` and the recorded group.
Inside `hpc-workspace`, use these same direct commands; do not nest `ws enter`.
With non-setuid Apptainer, supplementary groups can appear as `nogroup`. If CSE
reports that the recorded group is missing but native membership is correct,
the container must be started on the native host with that existing group as
its primary group. Run `./cse-agent-workspace` on the native host; it selects
the recorded group and preserves the native module/environment setup. This
cannot be repaired by changing ACLs,
weakening CSE checks, or starting another container inside the current one.

```bash
./cse-build login overlay status
./cse-build login status --surface platform
```

If status reports intentional unregistered live overlays, inspect their diff
against the inventory/journal and register only the named packages as described
below before retrying status. An inventory failure alone does not mean that
the files are missing or that permissions caused it.

Create or continue `BUILD-PROGRESS.md`: record the initial shared/GCC lock
checksums, current platform queue, each failing package/error and hypothesis,
changed recipe/support files, overlay/build record paths, validation and next
command. Retain prior evidence when resuming another agent's work. This log is
for recovery and handoff; it must not supply replacement Spack configuration.

## Build and correction loop

1. Visit the environments in `surfaces.platform.environments` order. Inspect
   overlay records for pending solves. For an unchanged environment with a lock,
   run `./cse-build login resume --environment COMPILER/LANE`. For a missing lock,
   first run `./cse-build login concretize --environment COMPILER/LANE`.
   Matching installed hashes are reused. Do not force a new solve merely because
   an install was interrupted. Run one finite workspace operation at a time,
   including operations from other builders or agents.
2. On failure, read the reported `.cse-build-recovery/.../recovery.json`, its
   command logs, and any package build log/stage referenced there. Find the
   first substantive compiler/linker/configuration error, not just trailing
   `make: Error 1`. Identify the exact package/version/compiler and active
   recipe. Distinguish recipe defects from unavailable modules, network,
   disk/quota, licenses or group access; infrastructure failures do not justify
   speculative recipe changes.
3. For a new recipe correction, obtain a complete editable copy without an
   editor prompt:

   ```bash
   ./cse-build login overlay prepare --package PACKAGE --environment COMPILER/LANE
   ```

   Read the printed candidate path and its sibling `candidate.json`. Preparation
   copies the existing local overlay if present; otherwise it locates and checks
   the pinned builtin recipe. Edit that candidate directory with the agent's
   file tools. Keep all needed patches/support files. Make the smallest fix
   supported by the failure, conditioned on CCE/version where appropriate.
   Inspect related inherited recipe code when the recipe subclasses builtin.
   Never edit a builtin checkout, installed prefix, or `.spack-env/repos`
   snapshot. Package names such as `netlib-lapack` use module directories such
   as `netlib_lapack`; use the returned path instead of guessing.
4. Review the candidate diff and apply preview. Replace the uppercase arguments
   below with the actual package, selected environment, and printed directory:

   ```bash
   ./cse-build login overlay apply --package PACKAGE --environment COMPILER/LANE --from /complete/candidate/directory --dry-run
   ./cse-build login overlay apply --package PACKAGE --environment COMPILER/LANE --from /complete/candidate/directory
   ```

   The apply operation validates the complete recipe, updates live files and
   inventory together, journals the change and reports affected locks. Review
   that report yourself within the delegated scope. Do not hand-edit inventory
   hashes. Preparation alone does not register or apply anything.
5. After apply, reconcretize the selected affected environment:

   ```bash
   ./cse-build login concretize --environment COMPILER/LANE --reconcretize
   ```

   Inspect `graph_delta` in the printed recovery record. Verify that root
   intent, compiler, target and provider choices remain appropriate; distinguish
   expected recipe/dependency hash changes from unrelated drift. If a forced
   solve fails, correct the cause and rerun that selected solve before resume.
   A direct `spack concretize` does not finish the managed recovery bookkeeping.
6. Resume that environment, then continue the queue. **Every later correction
   can affect earlier environments.** Add all affected platform environments
   back to the queue for selected solves and resumes. Leave completed shared/GCC
   locks untouched; if they are reported affected, record the pending impact
   for the operator without marking it resolved or rebuilding GCC. Never use
   `concretize --surface platform --reconcretize`; forced solves select one
   environment at a time.

If a teammate already intentionally changed or added live overlays, inspect
those complete directories, then use the existing registration path. Name
each changed package, including any required new overlay:

```bash
./cse-build login overlay reconcile --package PACKAGE --dry-run
./cse-build login overlay reconcile --package PACKAGE
```

Repeat `--package` for multiple intentional changes. An already-recorded package
needs no registration. Reconciliation preserves recipe files and conservatively
marks existing locks affected; continue with selected platform solves. Do not
register unexplained changes by another active builder without understanding
them. Do not mark records resolved by hand.

## Recovery and completion

A repeated failure needs new evidence or a different justified hypothesis;
do not loop the same unsuccessful command indefinitely. After two unchanged
failures, retain logs and narrow the cause before another retry. Continue other
independent work if a package needs operator information.

If another finite operation is active, leave it running and coordinate with its
owner. A persistent `.cse-maintenance.lock` file is normal; do not delete it or
kill processes by guessing. Recovery records describe interrupted operations.
Use the helper's recorded restore/retry path. If that cannot settle safely,
report the record and error instead of editing the journal. Overlay restore is
guarded against later changes; after a later solve, an old recipe may need to be
applied as a new complete correction rather than rewinding history.

Completion requires successful resumes of all platform environments against
their **current** locks and final reviewed overlay inventory, with no pending
platform solves. Run `./cse-build login verify` and
`./cse-build login status --surface platform`, check that initial shared/GCC
lock checksums are unchanged, and record the results in `BUILD-PROGRESS.md`.
The full verifier expects all eight locks; a missing shared lock is an
incomplete prior handoff to report, not permission to rebuild that surface.
Existing shared locks may remain recorded as affected by an overlay; report
that separately instead of claiming the shared surface was revalidated.

Use selected `resume` throughout this task: whole-surface `install` also
refreshes views/modules. Module preview, publication, cache export and transfer
tests belong to the next requested phase. Report the completed environments,
remaining blockers/impact, corrections and evidence paths. Retain complete
tested package directories and a diff for return to authored Stack Content;
do not commit or push from the build system unless the operator requests it.
