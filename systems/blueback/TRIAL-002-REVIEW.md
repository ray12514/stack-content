# Blueback Trial 002 review log

**2026-12-15 · In progress**

Workspace `blueback-trial-002` · Catalog `blueback-catalog-002` · [Resume in MONDAY.md](MONDAY.md#refresh-the-catalog-and-concretize)

Keep the previous workspace usable while qualifying compiler hardening and the approved Miniforge recipe. This log tracks decisions and open checks. Keep site paths, inventories, logs, local patches and host evidence in the restricted run directory.

## Overlay carryover

Start with the [tracked trial recipes](../../pilots/cse-pilot/templates/package-repos/spack_repo/cse_trials/packages) ahead of builtin in the [repository configuration](../../pilots/cse-pilot/templates/configs/common/repos.yaml.j2). The new workspace renders these inputs from the pinned candidate. The [pre-solve check](MONDAY.md#blueback-overlay-decisions) can carry verified Blueback HDF5 and Netlib LAPACK corrections into the rendered workspace.

| Recipe | What to retain or verify |
| --- | --- |
| CCE | External compiler definitions. Confirm the selected compiler and wrappers. |
| CMake | Additional release definitions and preferred version. Check the resolved version. |
| Dakota | Boost.System compatibility patch for releases 6.23.0 through 6.24.0. |
| HDF5 | Parallel Fortran module directory fix for 2.1.0 with MPI, Fortran and high-level support. Defer cross-node execution to post-build testing. |
| Netlib LAPACK | Carry over a verified site-only package directory, including its patches. Verify the CCE and GCC consumers separately. |
| ncurses | Linker workaround for ncurses 6.6 under CCE. Check the final link command alongside hardening flags. |
| zlib | CCE version map patch for shared zlib 1.2.13 through 1.3.2. |
| Miniforge3 | Approved pinned installer recipe. Verify the installer digest and runtime separately from compiler hardening. |

**Before solving** the [launcher](refresh.sh) writes `overlays.json` using the [workspace comparison](../../pilots/cse-pilot/scripts/compare-trial-workspaces.py). Compare complete recipe directories, including patches. A recipe can be present without its version, compiler or variant conditions being met.

| Result | Decision |
| --- | --- |
| `unchanged` | Retain and check applicability against the new locks. |
| `retained_only` | Preview and apply an admitted Netlib LAPACK correction before any candidate locks exist. Stop on other missing inputs. |
| `candidate_only` or `changed` | Keep pinned Miniforge. Keep the pinned HDF5 addition if no earlier overlay existed. Prefer a verified earlier HDF5 correction over the unmodified candidate template when they differ. Stop on other differences. |
| Unexpected Miniforge recipe | Stop and reconcile with the approved source. |

For each discrepancy record the package, reason, affected environments, reviewed change and validation result. Follow [overlay recovery](../../pilots/cse-pilot/OVERLAY-RECOVERY.md) for inspection. Reconcile the inputs and repeat the comparison before solving. A written exception alone does not clear a blocking difference. Never overwrite the reference workspace or bypass the check.

## Lessons from the restart

| Area | Change or finding | Follow-up |
| --- | --- | --- |
| Reconnect | [Use a dedicated tmux session](MONDAY.md#reconnect-in-tmux) after the clean probe. The refresh restores saved inputs. | Check reattachment on the same host, interrupted solves and safe handling of a leftover guard. |
| Login and Python | A fresh login can select Python without PyYAML. Save the reviewed interpreter and check it on resume. | Exercise reconnect with the approved Miniforge interpreter. |
| Reference inputs | Older runs can lack historical digests. Preserve that limitation and record the current baseline separately. | Check the original manifests and eight locks again after solving. Old locks inform comparisons and hardening scope. Generate fresh locks from new manifests. |
| Catalog | Use a clean login observation and preserve the previous node definitions. Keep the new catalog separate. | Distinguish unrelated inventory changes from missing providers that the trial uses. Record retained node facts as carried forward. |
| Build values, December 15 | The closure generator referenced an undefined compiler variable before writing values. It now uses the Spack package names in the shared and platform compiler records. | Verify the saved pre-render session, preserve its receipt and record the corrected revision. Check both compiler inventories and all eight reference digests before rendering. |
| Compilers | Distinguish the selected seed, the compiler built by the trial and historical external offers. | Confirm compiler, MPI and external identities per environment after solving. |
| Overlay review, December 15 | The live pre-solve check flagged HDF5 and Netlib LAPACK. Earlier messages combined missing, added and changed recipes. | Capture both comparisons and file digests. Test the actual variants and include local patches in source intake review. An absent historical inventory requires local review. |
| Local recipes | A recipe checkout is separate from Spack and trial overlays. Several caches can hold the same revision. | Confirm one verified selection is recorded and reused on resume. Test missing and stale checkouts without changing the pin. |
| Diagnostics | Generic shell failures can hide the actionable stop. | Show the failed check, local evidence location and recovery step together. |

## Compiler flag qualification

The [policy](../../pilots/cse-pilot/hardening-policy.yaml) and [template](../../pilots/cse-pilot/templates/_partials/root-hardening.j2) select flags per package version, target and compiler provider. Each of the eight environments includes the hardening configuration for its compiler family. Named requirements cover eligible source builds from the reference locks, including build dependencies. Review new dependencies and recipes without declared compiler edges separately.

| Provider | C and C++ | Fortran stack protector | Link options | Linux evidence still needed |
| --- | --- | --- | --- | --- |
| Cray CCE | Both flags | Omitted pending qualification | Both | Blueback direct drivers and actual PE wrapper paths used by the build |
| GCC | Both flags | Requested | Both | Blueback seed, managed GCC and consumers. Keep earlier trial evidence separate. |
| Intel oneAPI | Both flags | Requested | Both | Qualify on the target system before claiming coverage. |
| AOCC | Both flags | Omitted pending qualification | Both | Qualify on the target system, including the actual Fortran driver. |

- C and C++ request `-fstack-protector-strong` and `-D_FORTIFY_SOURCE=2`. Check effective optimization and libc support. Fortran requests only `-fstack-protector-strong` where enabled.
- Link steps request `-Wl,-z,relro` and `-Wl,-z,now`. Inspect the linked ELF file where applicable. Record static archives separately. Preserve recipe-specific PIE and PIC behavior.
- Distinguish packages built **with** a site compiler from the preinstalled compiler itself. External providers including site CCE, Cray MPICH and prebuilt Miniforge do not receive local compilation flags.

The [lock verifier](../../pilots/cse-pilot/templates/scripts/verify-lockfiles.py.j2) checks required flags in the resolved specs. Synthetic checks of the closure template and verifier covered GCC, CCE 20 and 21, Intel oneAPI and AOCC. These checks did not run the compilers. An omitted flag is an open qualification item, not evidence of a compiler rejection.

### Build evidence to retain

For each primary package, record the environment, package version and hash, actual language driver and version, effective compile and link commands, warnings, relevant artifact checks and disposition. Summarize dependency coverage and list exceptions individually. Keep raw records on the restricted system.

1. During the Linux compute build, compare actual compiler and linker invocations to the lock. Include the MPI wrapper path when used. Review configure probes separately from the final build.
2. Distinguish rejected, ignored, overridden, omitted by policy, inapplicable and unverified flags. A successful build alone cannot close these entries. Preserve the first diagnostic and affected package before changing anything.
3. Verify applicable protections in representative objects and linked outputs. A missing stack check in a function that does not qualify for instrumentation is inconclusive. Check eligible code before reporting failure.
4. Document any narrow exception, rationale and retest. Recheck affected locks if inputs change. Keep the original evidence and avoid globally weakening unrelated builds.

References for review include the [HPE compiler overview](https://cpe.ext.hpe.com/docs/latest/getting_started/CPE-CCE-Overview.html) and [Clang option reference](https://clang.llvm.org/docs/ClangCommandLineReference.html). The installed Blueback toolchain and build logs determine the outcome.

## Trial 002 verification stop

The operator reported missing C, C++ and linker flags after the solve loop. The report includes the managed GCC and recurring dependencies across lanes. Repeated short hashes suggest shared nodes. Confirm this against full hashes with the [read-only diagnostic](MONDAY.md#diagnose-missing-hardening-flags). The follow-up diagnostic counted eight locks, seven distinct affected nodes and zero outside the GCC compiler tree. Six dependencies referenced historical GCC 12.2.0 for the affected coordinates. The selected and observed seed was GCC 12.3. The GCC 12.5.0 producer had a matching rendered rule but lacked recorded flags. The reason that rule did not take effect remains open. No compiler rejection or build outcome can be inferred from lock verification.

- Preserve the failed candidate and its receipts. Compare the reference inventory, rendered rules and actual compiler edges for each affected node, including the external seed used to build the managed compiler. Keep eligible source-built dependencies in scope.
- If coordinates match, check effective Spack requirements and flag serialization before changing policy. If they differ, review the actual compiler and target against the catalog before changing selectors. Record the correction, regenerate affected inputs separately and verify all eight locks before source intake.
- Before the next site, distinguish a completed solve loop from an accepted verification in status reporting. Record affected full-hash counts separately from repeated failures across environments. Keep detailed evidence restricted.

### GCC recovery decision

Use the [separate recovery render](MONDAY.md#recover-gcc-bootstrap-flags) with the same trial and catalog identities. Reuse the verified external seed. Apply C and link requirements to Automake, GMP, MPFR and MPC, with additional C++ flags for zlib and Zstandard where declared. Derive fields from the original compiler edges. These six GCC-surface rules match the reviewed package version and CPU target across providers. Check actual bootstrap providers separately against the approved seed. Give the managed GCC producer explicit C, C++ and link flags in the four compiler groups. The external compiler installation is unchanged.

Retain original lock digests and regenerated selectors in the restricted bootstrap record. Require a GCC Core check before running the full closure verification. Bind the new workspace, build inputs, record digest, overlays, catalog and eight lock hashes to the successful handoff. The live retry, compiler commands, artifacts and two-node validation remain pending.

## Before moving to Raider

- [ ] Confirm the selected local builtin checkout, catalog and workspace receipts. Exercise a clean restart without replacing prior evidence.
- [ ] Record the live overlay comparison and dispositions. Check the selected recipes and relevant conditions across both compiler families and all eight environments.
- [ ] Verify eight fresh locks and review `changes.json`, `external-delta.json`, `locks.sha256` and `provenance.json`. Reconcile new dependencies and source requirements before prefetch.
- [ ] Prefetch approved sources. Build on Linux compute nodes using CSE Build. Record actual outbound restrictions and any unexpected fetch attempts. Do not claim enforced isolation without evidence.
- [ ] Verify hardening on eligible compiled dependencies and roots from actual compile and link evidence. Summarize by compiler and primary package. Record rejected, ignored or overridden flags, externals and prebuilt payloads separately.
- [ ] Check staged modules and the actual serial and MPI root roster. Run baseline tests and two-node MPI checks after building. Record failures and fixes before module publication.
- [ ] Verify the earlier workspace and catalog remain usable. Rehearse switching back and forward without stale modules, paths or locks. Review exceptions, SBOM validation and release membership before signing.
- [ ] Decide which fixes belong in shared tooling and which remain site-specific before repeating on Raider, Wheat and Fran.

**Verification so far** — Workflow tests covered the tracked inventory and comparison logic. Synthetic checks accepted identical recipes and the approved Miniforge replacement, and blocked missing, added, modified-patch and unapproved Miniforge cases. The first solve reached verification. Acceptance of the corrected locks, overlay parity on retry and actual build results remain open.
