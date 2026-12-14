# Blueback Trial 002 review log

**2026-12-14 · In progress**

Workspace `blueback-trial-002` · Catalog `blueback-catalog-002` · [Resume in MONDAY.md](MONDAY.md#refresh-the-catalog-and-concretize)

Keep the previous workspace usable while qualifying compiler hardening and the approved Miniforge recipe. This log tracks decisions and open checks. Keep site paths, inventories, logs, local patches and host evidence in the restricted run directory.

## Overlay carryover

Start with the [tracked trial recipes](../../pilots/cse-pilot/templates/package-repos/spack_repo/cse_trials/packages) ahead of builtin in the [repository configuration](../../pilots/cse-pilot/templates/configs/common/repos.yaml.j2). The new workspace renders these inputs from the pinned candidate. It does not automatically import edits from an older workspace.

| Recipe | What to retain or verify |
| --- | --- |
| CCE | External compiler definitions. Confirm the selected compiler and wrappers. |
| CMake | Additional release definitions and preferred version. Check the resolved version. |
| Dakota | Boost.System compatibility patch for releases 6.23.0 through 6.24.0. |
| HDF5 | Parallel Fortran module directory fix for 2.1.0 with MPI, Fortran and high-level support. Defer cross-node execution to post-build testing. |
| ncurses | Linker workaround for ncurses 6.6 under CCE. Check the final link command alongside hardening flags. |
| zlib | CCE version map patch for shared zlib 1.2.13 through 1.3.2. |
| Miniforge3 | Approved pinned installer recipe. Verify the installer digest and runtime separately from compiler hardening. |

**Before solving** the [launcher](refresh.sh) writes `overlays.json` using the [workspace comparison](../../pilots/cse-pilot/scripts/compare-trial-workspaces.py). Compare complete recipe directories, including patches. A recipe can be present without its version, compiler or variant conditions being met.

| Result | Decision |
| --- | --- |
| `unchanged` | Retain and check applicability against the new locks. |
| `retained_only` | Stop. Identify the old fix and its consumers. Preserve the complete package correction for review or document why it can retire. |
| `candidate_only` or `changed` | Stop for review except for the approved Miniforge update. The launcher checks the Miniforge recipe against the pinned template. |
| Unexpected Miniforge recipe | Stop and reconcile with the approved source. |

For each discrepancy record the package, reason, affected environments, reviewed change and validation result. Follow [overlay recovery](../../pilots/cse-pilot/OVERLAY-RECOVERY.md) for inspection. Reconcile the inputs and repeat the comparison before solving. A written exception alone does not clear a blocking difference. Never overwrite the reference workspace or bypass the check.

## Lessons from the restart

| Area | Change or finding | Follow-up |
| --- | --- | --- |
| Login and Python | A fresh login can select Python without PyYAML. Save the reviewed interpreter and check it on resume. | Exercise reconnect with the approved Miniforge interpreter. |
| Reference inputs | Older runs can lack historical digests. Preserve that limitation and record the current baseline separately. | Check the original manifests and eight locks again after solving. Old locks inform comparisons and hardening scope. Generate fresh locks from new manifests. |
| Catalog | Use a clean login observation and preserve the previous node definitions. Keep the new catalog separate. | Distinguish unrelated inventory changes from missing providers that the trial uses. Record retained node facts as carried forward. |
| Compilers | Distinguish the selected seed, the compiler built by the trial and historical external offers. | Confirm compiler, MPI and external identities per environment after solving. |
| Local recipes | A recipe checkout is separate from Spack and trial overlays. Several caches can hold the same revision. | Confirm one verified selection is recorded and reused on resume. Test missing and stale checkouts without changing the pin. |
| Diagnostics | Generic shell failures can hide the actionable stop. | Show the failed check, local evidence location and recovery step together. |

## Before moving to Raider

- [ ] Confirm the selected local builtin checkout, catalog and workspace receipts. Exercise a clean restart without replacing prior evidence.
- [ ] Record the live overlay comparison and dispositions. Check the selected recipes and relevant conditions across both compiler families and all eight environments.
- [ ] Verify eight fresh locks and review `changes.json`, `external-delta.json`, `locks.sha256` and `provenance.json`. Reconcile new dependencies and source requirements before prefetch.
- [ ] Prefetch approved sources. Build on Linux compute nodes using CSE Build. Record actual outbound restrictions and any unexpected fetch attempts. Do not claim enforced isolation without evidence.
- [ ] Verify hardening on eligible compiled dependencies and roots from actual compile and link evidence. Summarize by compiler and primary package. Record rejected, ignored or overridden flags, externals and prebuilt payloads separately.
- [ ] Check staged modules and the actual serial and MPI root roster. Run baseline tests and two-node MPI checks after building. Record failures and fixes before module publication.
- [ ] Verify the earlier workspace and catalog remain usable. Rehearse switching back and forward without stale modules, paths or locks. Review exceptions, SBOM validation and release membership before signing.
- [ ] Decide which fixes belong in shared tooling and which remain site-specific before repeating on Raider, Wheat and Fran.

**Verification so far** — Workflow tests covered the tracked inventory and comparison logic. Synthetic checks accepted identical recipes and the approved Miniforge replacement, and blocked missing, added, modified-patch and unapproved Miniforge cases. Live overlay parity, solves and build results remain open.
