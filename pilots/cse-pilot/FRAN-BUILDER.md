# Fran Trial 002 builder handoff

## Owner checklist

With other writers stopped, open [Trial 002 fetch and builder handoff](TRIAL-002-HANDOFF.md).
Run **1. Enable login and compute builds** on Fran as the original owner. Enter
`fran`. Keep both the workspace path and builder group printed at the end.
Expect `8/8 locks unchanged` and `8/8 fetch receipts`. Review **2. Review the
VCS archive warning** for every affected cached object, including the earlier
warning. A successful receipt alone cannot clear that warning.

Section 1 verifies the shared Spack default and writes a private
`fran-builder-email.txt` under the printed evidence directory. The draft
contains the real workspace path. Send it only through the approved internal
channel after your own commands have stopped. It asks the builder to wait for
your go-ahead before installing. Keep the group name for access troubleshooting.
Never forward the operator activation, credentials or private evidence directory.

## Email to the receiving builder

The owner block fills in both paths. To use this copy manually, replace both
instances of `<shared workspace path>` with the absolute path printed in Section 1.
Only the text in the box goes to the builder.

```text
Subject: Fran Trial 002 – first CSE build

Hi,

Please use the existing Fran workspace below. CSE Build selects our shared Spack automatically and uses your own WORKDIR for staging. You don't need to load Spack, source my environment or create a workspace.

First, log in to Fran with a clean Bash shell under your own account and run:

cd -- "<shared workspace path>" &&
./cse-build login verify &&
./cse-build login status

If both checks pass, let me know. Please wait for my go-ahead before installing so we have just one person writing to the workspace.

Once I give you the go-ahead, get a compute allocation and open a shell on the allocated node. Start with GCC Core:

cd -- "<shared workspace path>" &&
./cse-build compute install --environment gcc/core

If that finishes successfully, continue in the same directory:

./cse-build compute install &&
./cse-build compute status

This continues through the GCC and CCE environments and reuses completed installs. Please let me know when it finishes.

If anything fails, stop there and send me the environment, package, first error and log location. Please leave the workspace, locks and cache as they are. I'll handle any configuration changes and module publication.

Thanks,
Ravon
```

## What the handoff checks

- The owner block runs `./cse-build login permissions` and `./cse-build login verify`.
  The repair handles eligible shared files owned by the person running it and
  reports exceptions owned by another account. It checks the install root and
  leaves individual package prefixes under Spack's permissions policy.
- The receiving account runs the two login commands in the email.
  The launcher checks actual group membership, executable staging, approved
  Spack, the recorded builtin checkout and shared permissions. For deeper troubleshooting, the [optional Section 3 block](TRIAL-002-HANDOFF.md#3-fran-teammate-login-check) also
  checks the current account's directory access and reads all eight receipt
  records, lockfiles, manifests and fetch logs. A missing output directory is
  checked through its nearest existing parent.
- The install command checks the selected node context, locks and the full intake snapshot before
  starting. A successful login check cannot guarantee node-specific filesystem
  access, archive availability, build success or network isolation.
- The shared workspace, restricted views, module trees, install store and source
  cache stay in place. Staging, bootstrap, signing state and user caches belong
  to the individual builder. The launcher selects a per-user, per-overlay
  miscellaneous cache under the shared cache root.

## CSE Build and Spack reference

The email is sufficient for the first build. Owners can use Section 4 for logged retries. The table explains the main Spack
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
