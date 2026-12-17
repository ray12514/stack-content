# Trial 002 publication design and release checks

Applies to Blueback, Raider, Fran and Wheat. This is the release plan for an approved candidate. The [build handoff](TRIAL-002-HANDOFF.md) stops before promotion. No step in that handoff publishes a user release.

## What moves between the two workspaces

**Build once under restricted access.** The release operator packages the validated installations in a signed, release-specific binary cache. The publication operator renders a separate workspace, transfers all eight approved lockfiles, and installs the approved binaries at the final release prefixes. The publication workspace never solves or compiles packages.

| Object | Restricted preparation | Publication |
|---|---|---|
| Spack | Approved shared Spack 1.2.2 runtime | Same verified runtime |
| Upstream recipes | Read-only `restricted/recipes/spack-packages/<full-commit>` | Reference that exact checkout during installation and administration |
| CSE overlays | Review the actual workspace overlay tree, order and inventory after local fixes | Materialize the approved snapshot in the new workspace. Check its digest and keep `cse_trials` ahead of `builtin` |
| Platform | Freeze the restricted catalog, provider identities, compiler flags and selected scopes | Use the same reviewed inputs. The separately published catalog is for discovery |
| Manifests | Retain the reviewed `spack.yaml`, includes and effective configuration | Render with publication paths and permissions. Review the deployment differences and reject changes to solve intent |
| Locks | Freeze one `spack.lock` per environment and record its SHA-256 and concrete hashes | Copy the exact bytes to the matching environment. Check all eight before and after installation |
| Source archives | `restricted/cache/source` | No source intake or source fallback during publication |
| Binary cache | Signed candidate at `restricted/buildcache/<system>/<release>` | Read from the approved mirror. Keep signing credentials out of the installer |
| Installed tree | `restricted/releases/<system>/<release>/spack/opt` | Clean dedicated `published/releases/<system>/<release>/spack/opt` |
| Views and modules | Restricted consumer tests | Regenerate against the final prefixes. Expose entrances only after acceptance |

The roots above are relative to the site's approved CSE trial root. One system may support several recipe commits concurrently. The workspace selects a commit explicitly. Never move a branch, update a checkout in place, or select the newest available commit during promotion. Retain pinned checkouts while referenced by supported releases or rollback candidates. Users loading published modules need no access to the recipe store, either workspace, the private mirror, or builders' personal directories.

## Operator sequence

1. **Freeze the candidate.** Stop writers. Record the actual workspace, release, Spack and recipe commits, restricted catalog digest, overlay inventory, effective configuration, eight lock checksums and exact approved concrete hashes. Use the active `configs/common/repos.yaml` and recorded location history after a recipe migration. Preserve the original render and solve evidence.
2. **Qualify the restricted installations.** Check compiler hardening evidence, exemptions, source review, SBOMs, external identities and both compiler surfaces. Test the approved public roots, including two-node MPI where applicable. Resolve the Fran cached VCS archive warning before approval. Obtain the required review and authorization to sign.
3. **Create the signed cache from installed prefixes.** Use the [acceptance and push procedure](BUILDCACHE-ACCEPTANCE.md) for the reviewed environments. Run the signing step with the approved signing identity separately from build jobs. Include required non-external dependencies. Reconcile the union of approved hashes across the eight lanes and record any shared producers once. Confirm the index and required objects exist. A partial push cannot authorize installation.
4. **Prepare a new publication workspace.** Render `workspace.role: publish` under `published/workspaces/<system>/initial-conversion-trials/<release>`. Review the approved publication values, final paths, separate stage, group and Spack permissions (`read: world`, `write: group`). Preserve the exact reviewed overlays and compare all included scopes. Keep the candidate inaccessible to ordinary users until approved. On Blueback the validated build is under `seed-recovery`; the publication path has no such component.
5. **Transfer and verify the lockfiles.** Match GCC and the system compiler, each with Core, Common, Serial and the approved MPI lane. Match directories by identity, never by list position. Require exactly eight matching locks. Compare concrete hashes against an authenticated release membership record before installing. Verify the externally provided compilers, MPI, drivers and libraries separately. They do not come from the cache.
6. **Install only from the approved cache.** Check the effective mirror, bootstrap policy, signature verification, clean destination store and absence of unapproved upstream stores. Enroll only the approved public key after verifying its complete fingerprint independently. Ensure the verification keyring has no signing keys. The Spack installation policy is `--only-concrete --use-buildcache=only --fail-fast`. A missing object, signature failure or membership mismatch stops the operation. Return to restricted preparation. Never enable source fallback. A changed hash requires candidate review again.
7. **Validate the installed result.** Compare the installed hash set with the approved set, accounting separately for externals and build-only dependencies. Check relocated executables, library resolution, pkg-config, CMake metadata, symlinks, wrappers and modulefiles for references into restricted or personal paths. Regenerate both Foundation views and package modules. Test clean compiler entry, Serial/MPI exclusion, NetCDF and HDF5 pairing, and cross-node execution on each supported surface. Check management access with a second CSE account and read/execute access with writes denied for an ordinary user in a controlled test.
8. **Approve and expose.** Retain verification results, signatures, SBOM links and the release decision. Activate the versioned public entry only after authorization. Keep the preceding release available for rollback. Change the discovery pointer back if acceptance fails after exposure. Preserve failed evidence and prepare a new candidate for content changes.

## What the controls cover

- The candidate push wrapper checks the selected environment's manifest and lock around acceptance and push. Review included scopes, overlay hashes, external identities and the complete release set separately.
- A newly rendered Trial 002 closure publication launcher checks that its recipe checkout is under the matching restricted root and that its release destinations and file-backed mirror are distinct and correctly scoped. The recipe owner and group checks still apply. Have the original workspace owner prepare the publication workspace if those ownership checks require it. The operator may use a separate authorized account for installation.
- The launcher selects a separate per-operator, per-release verification keyring. The directory name does not prove which keys it contains. Check its contents before use.
- Ordinary `cse-build install`, `fetch`, `resume` and `concretize` remain disabled for a publication workspace. `publish-modules` places presentation modules under the configured root. It does not package binaries, verify release membership or authorize a release.
- This design does not automate the full release. Publication values, authenticated membership, signing, cache-only installation, relocation tests and final access approval still need the release procedure and site qualification. Do not run the build handoff on a publication workspace.

## Versioned references

[Spack 1.2.2 environments](https://github.com/spack/spack/blob/v1.2.2/lib/spack/docs/environments.rst) · [Binary caches and signing](https://github.com/spack/spack/blob/v1.2.2/lib/spack/docs/binary_caches.rst) · [Installation options](https://github.com/spack/spack/blob/v1.2.2/lib/spack/spack/cmd/install.py)
