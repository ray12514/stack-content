# Fran Trial 002 builder handoff

## Owner checklist

With other writers stopped, open [Trial 002 fetch and builder handoff](TRIAL-002-HANDOFF.md).
Run **1. Enable login and compute builds** on Fran as the original owner. Enter
`fran`. Keep both the workspace path and builder group printed at the end.
Expect `8/8 locks unchanged` and `8/8 fetch receipts`. Review **2. Review the
VCS archive warning** for every affected cached object, including the earlier
warning. A successful receipt alone cannot clear that warning.

Send the exact shared workspace path and group through the approved internal
channel. Keep the private session, credentials, logs and per-user state with
their owner. The receiving account can check access before intake review is
complete. Explicitly confirm source clearance and who has the next write turn
before installation. One writer at a time.

## Email to the receiving builder

Copy this message into the approved internal email system. Send the path and
group separately through the approved channel.

```text
Subject: Fran Trial 002 | Access check and first CSE build

Hi,

Please use the shared fran-trial-002 workspace. I'll send you the path and builder group separately. You can check access as soon as I release the workspace. Please wait for my source clearance and go-ahead before installing anything.

Open TRIAL-002-HANDOFF.md on GitHub:
https://github.com/ray12514/stack-content/blob/codex/cse-trial-closure-restart/pilots/cse-pilot/TRIAL-002-HANDOFF.md

1. In a clean Bash login under your own account, run “3. Fran teammate login check.” Paste the shared workspace path when prompted. Use your own WORKDIR. No clone, operator activation or new solve is needed. Please confirm you see “FRAN ACCESS OK” and eight successful receipt checks.

2. After I confirm clearance and hand over the build, enter an allocated compute node. Run “4. Start or continue a build.” Choose compute, enter the same workspace path, select one and enter gcc/core. Keep the private log path printed by the block.

3. Once you see “Finished one on compute,” repeat Section 4 and choose compute, the same workspace and all. That reuses completed installs and continues through GCC and CCE. Login builds are also supported where permitted. Use Section 5 before moving a running build or changing builders.

4. If a check fails, stop and let me know the lane, failed package, first error and log location through our internal channel. Leave the stage, manifests, locks and cache intact. Please don't run a second build, reconcretize, change permissions recursively or publish modules.

Use cse-build for the trial. The command mapping and troubleshooting notes are here:
https://github.com/ray12514/stack-content/blob/codex/cse-trial-closure-restart/pilots/cse-pilot/FRAN-BUILDER.md

Thanks,
Ravon
```

## What the handoff checks

- The owner block runs `./cse-build login permissions` and `./cse-build login verify`.
  The repair handles eligible shared files owned by the person running it and
  reports exceptions owned by another account. It checks the install root and
  leaves individual package prefixes under Spack's permissions policy.
- The receiving account runs [Section 3](TRIAL-002-HANDOFF.md#3-fran-teammate-login-check).
  The launcher checks actual group membership, executable staging, approved
  Spack, the recorded builtin checkout and shared permissions. The block also
  checks the current account's directory access and reads all eight receipt
  records, lockfiles, manifests and fetch logs. A missing output directory is
  checked through its nearest existing parent.
- [Section 4](TRIAL-002-HANDOFF.md#4-start-or-continue-a-build) verifies again in
  the selected node context. Install checks the full intake snapshot before
  starting. A successful login check cannot guarantee node-specific filesystem
  access, archive availability, build success or network isolation.
- The shared workspace, restricted views, module trees, install store and source
  cache stay in place. Staging, bootstrap, signing state and user caches belong
  to the individual builder. The launcher selects a per-user, per-overlay
  miscellaneous cache under the shared cache root.

## CSE Build and Spack reference

Use the **Section 4 block** for execution. The table explains the main Spack
operations for GCC Core. The build wrapper also prepares configuration,
checks inputs, serializes writers, tracks outputs and handles group permissions.
A direct Spack invocation would omit those controls.

| CSE action in the workspace | Underlying operation |
|---|---|
| `./cse-build login status` | Runs `spack -e <environment> find -lv` for each selected lock. |
| `./cse-build login verify` | Checks workspace configuration, locks and permission policy. No single Spack command covers these checks. |
| `./cse-build compute install --environment gcc/core` | Runs `spack -e <workspace>/environments/gcc/core install --only-concrete --use-buildcache=never -j <configured-jobs> --fail-fast` through the output tracker, regenerates the view and refreshes restricted Tcl module sets. |
| `./cse-build compute install` | Repeats the locked install for GCC then CCE, each in Core, Common, Serial and Cray MPICH order. |
| `./cse-build compute resume --environment gcc/core` | Checks the selected solve and receipt, uses the recovery helper for a locked source install and restores the manifest. Section 4 refreshes the selected modules after success. |
| `./cse-build login permissions` | Performs the shared handoff repair with writers stopped. No direct Spack equivalent. |

The source cache stores source archives. The install flag disabling the binary
build cache still allows approved source-cache reuse. An interrupted package
can restart even when completed dependencies are reused. Installation refreshes
restricted modules only. Public exposure and multi-node MPI acceptance are separate.

## If the first build stops

| First symptom | Next step |
|---|---|
| Group, traversal or write denial | Stop writers. Confirm the recorded group is active in the receiving login. After any membership change, log in again. Have the owner of the affected generated files run the permissions block in [Section 5](TRIAL-002-HANDOFF.md#5-move-a-running-build-from-login-to-compute), then repeat Section 3. A parent directory ACL or missing membership needs the responsible administrator. |
| Missing runtime, bootstrap dependency, builtin checkout or unsafe Git ownership | Check the recorded path and pinned revision with the owner. Use the site's approved tool admission process. Avoid broad Git trust exceptions and private checkout sharing. |
| Missing archive, receipt or digest mismatch | Preserve the logs. Return to owner intake in Sections 1 and 2. A valid receipt can outlive an archive. Keep network retrieval out of the build step. |
| Interrupted job, time limit or lost connection | Check for a surviving writer on the original node. Follow Section 5, then Section 4 with **resume** and the exact lane for an interrupted install. If a view or module refresh failed, inspect that failure separately before retrying. |
| Compiler, linker or package failure | Keep the private Section 4 log and the Spack build log named in the first error. Record the compiler, lane, package, version, hash, failed phase and first diagnostic. Preserve the stage. Review the selected environment's `spack.yaml`, included configuration, overlay and `spack.lock` read-only. |

If a package really requires a changed spec, flag or recipe, return the issue
to the owner. Use a reviewed correction with saved evidence, compare the
affected locks, recheck related environments and repeat any invalidated
intake before resuming. Do not edit a shared manifest or force a solve as a
first response. Keep diagnostics and internal paths off public GitHub.

Implementation references include the [launcher](templates/cse-build.j2),
[permissions helper](templates/env/share-generated-permissions.sh.j2),
[receipt and resume code](templates/scripts/workspace-build.py) and
[Spack command reference](https://spack.readthedocs.io/en/latest/command_index.html).
