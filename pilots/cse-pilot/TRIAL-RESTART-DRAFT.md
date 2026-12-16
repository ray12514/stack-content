# CSE initial conversion trials: closure-hardening restart

**Status: candidate implementation for controlled trial qualification, not an approved production release.** Preserve the original workspace, locks, catalogs, and installed trees. Use one new release on each target system. The operator selected explicit source prefetch plus compute-node builds for this trial; this is not enforced outbound network denial. Record that limitation in the review evidence and obtain the required disposition before any release that requires a stronger security boundary.

### Blueback Trial 002

Use [the Blueback launcher](../../systems/blueback/MONDAY.md#refresh-the-catalog-and-concretize) for this run. The restricted workspace, session, installation paths and evidence use `blueback-trial-002`. The separate static catalog and its snapshot use `blueback-catalog-002`. The launcher validates the saved clean profile and keeps the original node definitions. It records the previous release IDs as references and checks the new pair before solving.

Retain `refresh.json` with the catalog comparison and `solve.*/provenance.json` with each successful set of eight verified locks. Carry both IDs into the source, build, SBOM, validation and release records. A verified solve leaves package installation, validation and signing outstanding.

## 1. Recover and review the original inputs

- Source the existing saved operator session. Retain its workspace path, values, provider selections, catalog identifier and the eight locks. The original catalog is `$CATALOG`; the retained snapshot is `$BUILD_WORKSPACE/catalog`. Preserve both if available.
- Check the existing Spack/runtime/bootstrap identities and the admitted local builtin package-repository checkout. Do not download or upgrade them as part of the candidate build. In the authorized intake context, the existing workspace's pinned Spack can report its active builtin repository with `spack -e "$ENV_PATH" location --repo builtin`, using a real original environment path. That command can initialize an absent checkout; a missing admitted checkout must instead return to tool admission. Keep the actual repository path and its provenance on the target system.
- Use Cluster Inspector to validate the retained profile and collect current system/node observations, using the recorded hints and node types. Run `scripts/compare-platform-profile.py` on the two Inspector-validated profiles. Review `CHANGED`, `MISSING`, `ADDED`, and `UNVERIFIED` results. Reuse matching catalog facts; re-probe affected facts for drift and render a new catalog release if required. Never overwrite an old catalog.

## 2. Prepare a separate new release

For other systems, use the existing `create-operator-session.py` workflow with a fresh trial release and the selected reviewed catalog, compiler/MPI selections, architecture, tools, group, and paths policy. Restore the reviewed provider selections in that new session. If required, point `CATALOG` at the retained reviewed snapshot. The values and candidate workspace must have distinct paths; the admitted source cache can be shared.

In the **new** saved operator session, retain the following values (the first two paths refer to the verified old workspace and the approved existing builtin repository, respectively):

```sh
export CSE_HARDENING_REFERENCE_WORKSPACE="$BASELINE_WORKSPACE"
export CSE_BUILTIN_REPO_PATH="$ADMITTED_BUILTIN_REPO"
export CSE_HARDENING_SCOPE=closure
export BUILD_VALUES="$BUILD_EVIDENCE/inputs/build-values.yaml"
"$CSE_PYTHON" "$CONTENT/pilots/cse-pilot/scripts/create-build-values.py"
"$CSE_PYTHON" "$STACK_COMPOSER" init-workspace \
  --blueprint "$CONTENT/pilots/cse-pilot" \
  --catalog "$CATALOG" --values "$BUILD_VALUES" --output "$BUILD_WORKSPACE"
```

The values helper verifies the admitted builtin Git origin, commit and clean working tree. The workspace's builtin repository uses that existing local checkout as its Spack destination; the launcher verifies it on each closure-trial action. No automatic new Spack checkout is permitted for that candidate. The retained solver bootstrap must be available; check its identity and status in the intake context, not by provisioning during installation.

Run `scripts/compare-trial-workspaces.py OLD NEW --overlays-only` and keep the report. Retain reviewed site corrections using the existing package overlay process; review differing recipe/support directories rather than replacing the new repository wholesale. The approved Miniforge 26.9.4-1 overlay and installer evidence are already in the candidate content. Do not overwrite that correction with an older workspace copy. Keep the inventory and precedence verified after overlay adoption.

## 3. Resolve, review, and fetch

From the candidate workspace in the authorized intake context:

```sh
./cse-build login concretize
./cse-build login verify
```

Save `scripts/compare-trial-workspaces.py OLD NEW` output with the release evidence. A new DAG hash does not necessarily require a new source archive. Review changed package coordinates, graph structure, roots, variants, providers, target and overlays. The full-closure named policy is generated from all eight baseline locks. If a reference lock is missing, prepare a disposable baseline solve rather than change the old installation. If a new compiled coordinate appears, stop, review its policy and extend the candidate's recorded closure requirements before reconcretizing. Keep the original reference identities and review the complete new lock set. Source-built recipes that do not declare language edges need manual coverage classification; capture effective compiler commands and output-specific PIE/PIC, stack protection and linker evidence. A lock-only pass is not binary hardening acceptance.

Fetch all locked sources separately in the approved intake context:

```sh
./cse-build login fetch
```

Use the same launcher with the approved intake context when that is not the login node. For a disconnected system, use the established admitted-source transfer, then verify the completed source intake with an explicit fetch in the target workspace. The launcher retains `.cse-source-fetch/<environment>/receipt.json` and `fetch.log`; the receipt binds successful fetch execution to the lock, common workspace inputs and source-cache path. Changed inputs, incomplete fetch or changed log invalidate the checkpoint. The previous receipt/log is retained locally in the history directory. The checkpoint is not a signed admission record, immutable archive inventory or proof that every source is still cached. Perform the required source and scan review independently.

## 4. Build on login or compute

Use [the Trial 002 handoff](TRIAL-002-HANDOFF.md) to update existing launchers. With source review complete and site permission, a login build can start with `./cse-build login install`. For a compute build, enter a site allocation and use the same workspace:

```sh
./cse-build compute install
```

Both contexts require an explicit successful current fetch receipt for each selected environment. Installation does not issue a separate fetch. It requests source builds, not binary-cache installation. `compute` is an operator-selected context, not proof of residence in a scheduler allocation or egress enforcement. Spack's installer, bootstrap paths, or upstream build scripts could still attempt network access if an input is missing. Return missing content to the intake process; do not intentionally acquire new external inputs during the build. Record the actual node context, observed network restriction, and any exceptions with the build evidence.

To recover an affected environment, use the existing overlay and focused reconcretization workflow, repeat the source intake for changed inputs, and resume from either permitted context. Unrelated environments' locks are not overwritten. Keep the old release intact.

## 5. Private module and scientific acceptance

Generate and preview candidate modules with the existing launcher. Use `./cse-build compute test --environment COMPILER/LANE` with a real recorded environment name, then review retained JUnit and raw logs under `.cse-test-results`. The action selects installed delivered root hashes (not every dependency); missing, skipped and no-test results do not satisfy required functional checks. CMake and foundational dependencies need only applicable integrity/smoke checks and consumer coverage.

Do not require cross-node parallel tests during package builds. After installation and private module exposure, use the existing HPC validation checks with one and two physical nodes: mixed compiler/MPI language interfaces, collective MPI, HDF5 and NetCDF parallel data read/write, distributed FFTW inverse transform, Boost.MPI, Dakota, and other roster consumers. Confirm actual rank placement and the installed paths. Keep the approved Miniforge trust and offline base check. The HPC validation controller currently expects native job submission; its two-node allocation/launcher setup is still a site qualification task, not an implemented CSE Build `validate` action.

## 6. Provenance checkpoints and release decision

| Layer | Evidence |
| --- | --- |
| 1. Build-tool baseline | Verified Spack commit/runtime and admitted bootstrap record |
| 2. Platform | Retained or refreshed versioned catalog, live drift review, selected providers |
| 3. Recipes and overlays | Approved builtin commit/local checkout, overlay inventory, Miniforge approval and payload |
| 4. Resolved plan | Eight candidate locks, normalized graph comparison, hardening settings and scope |
| 5. Source/build | Source intake receipts and independent admission/scan evidence, actual commands, build logs, observed network limitation |
| 6. SBOM and validation | Inventory, effective hardening, linkage, module and user consumer results |
| 7. Release membership | Independent approval, artifact signatures and release membership, controlled publication and user checks |

Before promotion, obtain the responsible authority's disposition of any applicable requirement the trial has not demonstrated, including outbound network denial. The candidate is not a production-approved release merely because a fetch receipt or package test passed. Preserve the exact approved release record and the existing independent sign/publish process.

## Target qualification still required

- Exercise the pinned solver and real compiler commands first on a representative build slice. Verify every applicable flag and classify language-edge gaps, static/prebuilt artifacts and recipe-specific executable/shared-library behavior.
- Confirm the admitted local recipe and bootstrap inputs on each system, review carried-forward overlays and verify the approved Miniforge installer digest at intake.
- Confirm the standalone package test reports and perform actual native multi-node consumer testing on each system.
- Review the security evidence before signing or exposing modules outside the restricted trial team.
