# Inspect and recover the existing workspace

Read `BUILD-CONTEXT.yaml` for actual paths and compiler/environment names, then
`BUILD-AGENT.md` for the package correction procedure and scope boundaries.
Use this guide when setup fails, a teammate has used Spack directly, or work
resumes after an interrupted build. Keep findings in `BUILD-PROGRESS.md`.

Suggested agent prompt:

> Read WORKSPACE-RECOVERY.md, BUILD-CONTEXT.yaml and BUILD-AGENT.md, inspect this existing workspace and logs, diagnose the setup failure, then repair and resume only the assigned unfinished environments while preserving completed builds, pinned inputs and shared root specs, and record any needed repository updates with evidence.

## Establish the current state

1. Confirm the recorded system, workspace role, runtime pins and platform
   compiler. Identify the unfinished environments from the operator's
   assignment, installation status and recent logs; their names are not assumed.
   Inspect all platform environments for pending overlay impacts, but keep the
   retry queue limited to the assignment. Report other affected environments
   separately. Check with the other builder that no Spack operation is active.
2. Retain checksums of every existing `spack.yaml` and `spack.lock`, the current
   overlay inventory/journal and the original failing command/output. Identify
   intentional local recipe edits before refreshing or registering anything.
   Record paths to retained evidence rather than dumping the full environment,
   credentials or large unrelated logs.
3. From the workspace root on the selected node, run:

   ```bash
   ./cse-build login overlay status
   ./cse-build login status --surface platform
   ```

   Keep the first failure in order. If entry fails before Spack starts, inspect
   the launcher and recorded setup/module/group/cache paths. On the native host,
   `./cse-agent-workspace` handles the recorded group for an hpc-workspace
   container; inside that container use `cse-build` directly. Missing sources
   on a restricted host need the source-transfer procedure, not a new solve.

Completion: the progress log identifies the failing command, the selected
environments, preserved locks and the first substantive error, or the exact
missing live evidence needed to reproduce it.

## Adopt current controls, then make the smallest repair

An older launcher needs the existing-trial **startup** refresh from Stack
Content's `pilots/cse-pilot/STARTUP-PERMISSIONS.md`. Restore this workspace's saved
operator session, select `codex/cse-fast-login`, preview with `--scope startup
--dry-run`, and apply only after that succeeds. Exit old prepared shells and
stop writers first. A source checkout update alone does not update this
workspace. Keep the original values, catalog, specs, locks, padding and pins;
Composer and Inspector need no rebuild for this startup update.

After entry works, follow `BUILD-AGENT.md`:

- An unchanged accepted lock needs `resume --environment COMPILER/LANE`.
  Matching installed hashes are reused after interruption.
- An intentional live recipe edit needs a package-selected `overlay reconcile`
  preview and registration. A new fix needs a complete `overlay prepare`
  candidate and reviewed `overlay apply`. Inspect the reported affected locks.
- A missing lock needs selected `concretize`; a pending recipe impact needs
  selected `concretize --reconcretize`. Inspect its graph delta before resuming.
  A direct Spack solve does not clear CSE's pending recovery record.

For HDF5/NetCDF compression errors, compare the exact HDF5 hash/variants/prefix
in NetCDF's existing concrete graph with the HDF5 prefix in its configure log.
Inspect that installation's compression configuration. Multiple installed HDF5
hashes are normal; zlib installed elsewhere does not prove compression support.
Establish the selected producer and actual discovery paths before editing a
recipe or rebuilding the affected dependency chain.

Completion: the original selected operation passes, each recipe correction has
its package diff and recovery record, and every changed lock has an explained
graph delta. Retain successful earlier environments.

## Use Spack directly with an explicit boundary

Enter `./cse-build login shell` for the recorded Spack runtime and configuration.
Spack's `find`, `config get`, `config blame` and `location` commands can inspect
the selected environment; specify its directory explicitly. Use `find` to read
the accepted concretization before asking `spec` for a fresh resolution.

Raw Spack commands bypass CSE's preflight, operation lock, recovery journal,
pending-overlay bookkeeping and automatic batch sharing. A prepared shell
provides configuration; it cannot prevent arbitrary manual mutations.

Use CSE's selected solve/resume commands for changes to this managed workspace.
For experiments with different specs, versions, repository/configuration edits,
uninstall or garbage collection, use a separate scratch environment **and**
private install tree, views/modules, caches and user configuration. A new
environment directory alone still shares the configured store. Never run
uninstall/GC against the trial's shared store as a learning exercise.

If manual mutations already occurred, stop writers, retain the changed files
and logs, inspect overlay status and compare saved locks, then reconcile only
reviewed changes through the selected CSE recovery route. With writers stopped,
each owning builder runs `./cse-build login permissions` before handoff.

## Finish the handoff

Run selected status after recovery. Use `./cse-build login verify` for the full
release gate once all required environments are ready; it checks permissions
without repairing them. Record unfinished environments or unresolved impacts
explicitly rather than declaring release acceptance from a selected success.

Update `BUILD-PROGRESS.md` with the exact next command, completed hashes, changed
files, validation and any infrastructure blocker. For reusable fixes, list the
owning repository, package paths, supporting evidence and remaining compiler
validation. A launcher defect belongs in Stack Content; a renderer defect in
Stack Composer; observed profile defects in Cluster Inspector; contracts and
common procedures in Stack Planning. Preserve unrelated local edits when
preparing those updates.
