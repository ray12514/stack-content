# CSE trial module exercise handoff

## Starting point

The operator reports that the packages are already built on **Blueback**.
Confirm the trial release, saved operator session, completed
environment locks, and installed prefixes before treating that report as an
accepted build. This pass is for the **consumer module entrance and module
layout**. It starts with a private preview of the existing build.

Use the matching `codex/recovery-hardening` branches of `stack-content`,
`stack-composer`, and `stack-planning`. The preview helper and its procedure are
in this repo. Stack Composer is needed only if the workspace must adopt newly
rendered controls or policy. The current trial workspace, its recorded Spack,
locks, install tree, and selected build values remain the source of truth.

Read [Module presentation previews](MODULE-PRESENTATION.md) first, then
[Updating an existing trial](CONTROL-REFRESH.md). For the intended entrance
contract and release gates, read Stack Planning's
`docs/cse_validation_flux_and_module_activation_plan_v1.md`, section 4 and
Phase 0 in section 8.

## Work on the target system

1. Restore Blueback's recorded `activate.sh`, run `cse_session_status`, and
   record the actual release, workspace, build-values path, Spack
   identity, content/tool revisions, and module implementation. Inspect
   `./cse-build --help`, `login status`, and `login verify`. Record hashes of
   every retained `spack.lock` before changing workspace controls.
2. Inspect the effective `modules.yaml`, named views, workspace `modulefiles/`,
   and selected public entrance names. In the retained prepared build shell,
   run the standalone `module-preview.py --check-only` from the reviewed
   `stack-content` checkout. Resolve or report each prerequisite failure using
   the scoped procedure; an older launcher lacking a `modules` action is not by
   itself a reason to replace it.
3. Generate a new private preview outside the workspace and publication roots
   using the completed environments. Begin with the existing lane layout.
   Inspect `preview.json`, names, dependency rules, included packages, and
   source hashes. If an environment is incomplete, select completed
   environments explicitly and label that result as a partial presentation
   check.
4. From fresh consumer shells on the site's actual module engine, add only the
   preview's `entrances/` to `MODULEPATH`. For each compiler surface, exercise
   `cse/<recorded-name>` → `Serial` and, in a separate clean shell,
   `cse/<recorded-name>` → `MPI` → representative package modules. Confirm
   Core/Common **packages** appear after entrance load without a Core/Common
   selector; lane packages appear only after lane load. Check exact compiler,
   MPI provider, package prefix, dependency loads, lane conflicts, unload, and
   a real consumer program. Record actual `module show`, `module list`, and
   command output. Run the native multi-node MPI gate where required before
   marking that selector publishable.
5. If names or dependencies are wrong, edit only a copied preview policy or
   presentation tree and generate a second new private preview. Compare and
   repeat the clean-shell tests. Do not copy a preview into the release root:
   its paths point to the preview and existing build views.
6. After acceptance, propose the exact authored policy/presentation changes
   and use `CONTROL-REFRESH.md` for any scoped workspace adoption, package
   module refresh, and restricted trial publication. Verify lock hashes again.
   Keep the CSE GCC/external Cray MPICH MPI selector withheld until its native
   multi-node gate passes. Treat public site registration as a separate release
   decision.

## Report back

Give the operator a short result for each surface and lane: `pass`, `fail`, or
`blocked`, with the tested entrance/package names and evidence paths. State
which preview was accepted, any authored files or workspace controls proposed
for adoption, lock-hash comparison, remaining runtime or publication gates, and
the exact next command. Do not infer consumer readiness from package builds or
`module avail` alone.
