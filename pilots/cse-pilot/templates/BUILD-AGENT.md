# Continue the existing CSE build

For a setup failure, interrupted teammate handoff or prior manual Spack changes,
start with `WORKSPACE-RECOVERY.md` to establish the current state and retry queue.

Read `BUILD-CONTEXT.yaml` first. It maps this workspace's actual system,
compiler surfaces, environment order, deployment roots, snapshots and journals.
Resolve its relative paths from this directory. It is a navigation index;
the referenced manifests and configuration remain authoritative. Use the
operator's selected compiler surface, environments and node context. The
platform/CCE login-node loop below applies when that is the requested task;
substitute the selected surface/context for other assignments. Confirm
`workspace.role: build` and the requested recorded compiler before proceeding.

The operator's instruction to finish the build authorizes diagnosing failures,
preparing and editing complete package overlays, applying reviewed corrections,
selected reconcretization and retries. Carry out those routine steps without
asking for confirmation for every package. Do not broaden that instruction to
changing compiler/package versions, root specs, target, Spack/builtin pins,
deployment paths, install-tree padding, or completed shared/GCC locks. If the
evidence requires a change to those inputs, report the exact proposed change
and reason to the operator.

Keep the shared root spec representation in `environments/*/*/spack.yaml`.
System-specific configuration comes from recorded includes. Recipe overlays
correct package behavior across every environment using that repository; they
are not a place to disguise machine-specific root-spec changes or dependency
policy. For HDF5/zlib failures, inspect the selected inherited recipe, concrete
compression provider and first configure/link error before proposing a fix.
`^zlib` constrains a dependency; it does not embed zlib inside HDF5 or prove
that a new zlib build is needed.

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
   recipe. Trace dependent failures to the package that owns the defect: a
   missing shared library may require fixing its producer, not the consumer
   that first fails. Distinguish recipe defects from unavailable modules, network,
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
   file tools. Preserve existing corrections and all needed patches/support
   files. Inspect related inherited recipe and builder code when subclassing
   builtin. Fix the responsible package's source/build logic or recipe.
   Keep compiler recipes, wrappers, global flags and compiler configuration
   unchanged during routine package recovery. If independent reproducers from
   unrelated packages establish a shared compiler defect, report that evidence
   and proposed compiler change under the scope boundary above.

   Establish applicability from source inspection, release history, upstream
   fixes and reproducers: affected package versions, compiler versions,
   variants, build system and dependencies. Cover the full justified range;
   separate known affected/unaffected cases, unknown boundaries and cases
   actually tested in `BUILD-PROGRESS.md`. A generic package defect should not
   acquire a CCE-only guard just because CCE exposed it. Exclude known fixed
   versions; where evidence supports only one combination, record that limit.
   Prefer an applicable upstream fix adapted to the pinned inputs, recording
   its exact revision. Keep site paths and module policy out of the correction.

   Never edit a builtin checkout, installed prefix, or `.spack-env/repos`
   snapshot. Package names such as `netlib-lapack` use module directories such
   as `netlib_lapack`; use the returned path instead of guessing.
4. Review the candidate diff and run the preview. Replace the uppercase arguments
   below with the actual package, selected environment, and printed directory:

   ```bash
   ./cse-build login overlay apply --package PACKAGE --environment COMPILER/LANE --from /complete/candidate/directory --dry-run
   ```

   The preview validates the complete recipe and reports affected locks. Review
   every affected environment and the package's dependents/shared hashes,
   including completed environments. The report is conservative recipe/graph
   impact, not proof that every listed version has the original defect. A
   version/compiler guard alone does not prove unchanged hashes or clear a
   stale lock. Record the cause, scope rationale, complete diff, expected graph
   impact, validation commands and upstream reference/removal condition before
   applying. Do not hand-edit inventory hashes. Preparation alone does not
   register or apply anything.

   Apply the reviewed candidate. This updates live files and inventory together
   and journals the change:

   ```bash
   ./cse-build login overlay apply --package PACKAGE --environment COMPILER/LANE --from /complete/candidate/directory
   ```
5. After apply, reconcretize the selected affected environment:

   ```bash
   ./cse-build login concretize --environment COMPILER/LANE --reconcretize
   ```

   Inspect `graph_delta` in the printed recovery record. Verify that root
   intent, compiler, target and provider choices remain appropriate; distinguish
   expected recipe/dependency hash changes from unrelated drift. If a forced
   solve fails, correct the cause and rerun that selected solve before resume.
   A direct `spack concretize` does not finish the managed recovery bookkeeping.
6. Resume that environment and retain the original failure's before/after
   evidence. Run applicable existing package checks and, where available, an
   unaffected case or version-boundary check. Changes to dependency contracts,
   APIs, ABI or runtime behavior need the relevant dependent/consumer check;
   one successful compile is insufficient for those claims. Record unavailable
   combinations as coverage gaps without changing accepted versions or GCC
   locks just to expand the test matrix.

   Continue the queue. **Every later correction can affect earlier
   environments.** Add all affected platform environments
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

If reconciliation reports changes outside the selected packages, review every
listed directory. Restore unintended edits from retained original sources, or
include all reviewed packages in one preview and one reconcile call. A passing
inventory check proves recorded bytes and support-file completeness, not that
the correction fixes the build or preserves other environments' hashes.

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

Routine actions repair only recorded written paths and their ancestors,
including the current transaction's metadata/logs and child Spack cache writes.
Failed preflight and actions that produce no outputs run no permission repair.
No routine permission repair walks historical journals or unrelated caches/views/modules.
Status and shell exit perform no recursive maintenance. Before
another builder resumes, stop writers and run `./cse-build login permissions`
as each owner of changed shared files. Keep the handoff explicit; detaching
tmux does not stop its writers. `verify` checks permissions without repairing.

Completion requires successful resumes of all platform environments against
their **current** locks and final reviewed overlay inventory, with no pending
platform solves. With writers stopped, run `./cse-build login permissions`,
then `./cse-build login verify` and
`./cse-build login status --surface platform`, check that initial shared/GCC
lock checksums are unchanged, and record the results in `BUILD-PROGRESS.md`.
The full verifier expects all eight locks; a missing shared lock is an
incomplete prior handoff to report, not permission to rebuild that surface.
Existing shared locks may remain recorded as affected by an overlay; report
that separately instead of claiming the shared surface was revalidated.
Distinguish completed CCE build recovery from demonstrated version/compiler
coverage and full-stack acceptance. Preserve unresolved cross-surface impact
and missing validation in the handoff.

Use selected `resume` throughout this task: whole-surface `install` also
refreshes views/modules. Module preview, publication, cache export and transfer
tests belong to the next requested phase. Report the completed environments,
remaining blockers/impact, corrections and evidence paths. Retain complete
tested package directories and a diff for return to authored Stack Content;
do not commit or push from the build system unless the operator requests it.
