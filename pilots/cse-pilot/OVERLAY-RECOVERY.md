# Correct a package and continue in the same workspace

**If your teammate already changed a package in an existing trial, start with
[Inspect an existing correction with the installed tools](templates/PACKAGE-OVERLAY-QUICKSTART.md#inspect-an-existing-correction-with-the-installed-tools).**
If entry instead stops at `could not select a cache for the reviewed overlay
inputs`, use the complete [startup update and registration instructions](STARTUP-PERMISSIONS.md#copy-and-paste-on-each-system).
They install the repair entry while preserving the intentional recipes. The
inspection procedure includes the CCE Core/GSL example and preserves GCC locks
during inspection/registration. Affected GCC locks still need an explicit solve
before the next build. Use the helper workflow below when those helpers are
available.

The normal loop is **edit/apply the complete package correction → explicitly
reconcretize the selected environment → resume that same environment**. Keep the
workspace, its recorded configuration and its existing installed prefixes. A new
workspace, full render, new static catalog, Composer upgrade or additional test
application is not required just to fix a package build. The corrected package
building successfully in its original compiler environment verifies that recovery
attempt. It does not establish wider version/compiler coverage or clear impact
on other environments. Later release module, MPI and publication acceptance
remain separate.

Applying an overlay changes only that package directory and the reviewed overlay
inventory. It never concretizes, installs, deletes an installed prefix, refreshes
modules/views or publishes anything. Other environments keep their lockfiles.
The helper reports their possible exposure to the recipe change and blocks a
future build with an affected stale lock until that environment is explicitly
reconcretized. Their existing installed prefixes and modules remain usable.

For the current four-system catch-up, check all eight environments. The operator
reported earlier shared CCE corrections on Blueback and Fran that were not
incorporated into the already-completed GCC builds. Include all four GCC
environments in their review/build pass, check CCE too, and apply the same review
to Raider and Wheat. Follow the [all-eight overlay checkpoint](SYSTEM-READINESS.md#check-earlier-overlays-in-all-eight-environments)
before module/cache acceptance. The Core-only Miniforge root edit does not
cover those earlier recipe changes.

## 1. Edit on the system or apply complete reviewed files

For a delegated agent build, point the agent at the generated `BUILD-AGENT.md`
and `BUILD-CONTEXT.yaml` in the actual workspace. To prepare a complete candidate
without opening an editor, either a builder or agent can run:

```bash
./cse-build login overlay prepare --package netlib-lapack --environment cce/common
```

The printed `.cse-overlay-candidates/.../netlib_lapack` directory contains the
whole local overlay or verified pinned builtin recipe, with its supporting
files. Its sibling `candidate.json` records the source and fingerprints.
Preparation makes only this copy writable and leaves live recipes, inventory
and locks unchanged. Edit the candidate with ordinary file tools, then use the
`apply --from` preview/application commands below with that exact directory.
Candidate preparation does not leave an unfinished overlay transaction or
hold the workspace lock while the agent edits the copy.

Use the existing workspace and its normal login context. Stop or coordinate any
already running older launcher or manual Spack command before changing recipes.
Current finite launcher actions share a workspace maintenance lock; an older
command does not participate automatically.

```bash
cd /absolute/path/to/existing-workspace
export EDITOR=vi
./cse-build login overlay edit --package netlib-lapack --environment cce/common
```

`edit` copies the existing local overlay package, including patches, into the
workspace's recovery journal and opens its `package.py` with `$EDITOR` (or
`$VISUAL` if `EDITOR` is unset). When no local overlay exists, it locates the
package with the selected environment's recorded Spack 1.2.2 and verifies the
builtin repository's source and commit/tag before copying it. Neither the pinned
builtin checkout nor the live overlay is edited in the editor. After a successful
editor exit, the complete corrected directory is validated and applied back into
**this workspace**. An unchanged edit is cancelled without changing the recipe.
No LLM is required.

To use a correction already prepared manually or with assistance, provide the
complete package directory, including every referenced local patch:

```bash
./cse-build login overlay apply \
  --environment cce/common --package netlib-lapack \
  --from /absolute/path/to/corrections/netlib_lapack --dry-run

./cse-build login overlay apply \
  --environment cce/common --package netlib-lapack \
  --from /absolute/path/to/corrections/netlib_lapack
```

`--dry-run` validates the proposed repository and prints lock impact without
changing recipes or creating an overlay transaction. `apply` is the explicit
admission of those reviewed files; it does not add another approval prompt.
`--package` can be omitted when it is unambiguous from the API v2 directory name
(`netlib_lapack` maps to `netlib-lapack`). `--environment` selects the recommended
next step, not the set of locks inspected. The namespace defaults to `cse_trials`;
`--repository NAME` selects another already registered local API v2 repository.

For subsequent corrections, use `edit` or a separate complete package directory
so the helper can retain and verify the previous recipe before changing it.
If intentional edits or additions already exist in the live tree, register them
explicitly together, naming every changed package:

```bash
(
  set -e
  ./cse-build login overlay reconcile --package netlib-lapack --package gsl --dry-run
  ./cse-build login overlay reconcile --package netlib-lapack --package gsl
)
```

Reconciliation validates complete current recipes and support files, rejects
changes outside the selected package directories, and changes only the inventory.
It reports packages already recorded rather than requiring them to change again.
Because historical recipe bytes are unavailable, it conservatively flags all
existing locks for later selected reconcretization. Its restore operation rolls
back only the inventory; it cannot recreate recipe files edited beforehand.
Interactive entry and this reconciliation action remain available with inventory
drift through a separate inspection cache; finite build commands still check it.

Existing local fixes and support files must be carried into the correction.
For an older workspace without an inventory,
explicit apply validates the complete existing tree and admits the corrected
inventory, retaining the original absence for restoration.

## 2. Reconcretize affected environments one at a time

Read the reported `affected`, `unchanged`, and not-yet-concretized environments.
The helper scans **all** recorded locks. Old and new local recipe imports, dynamic
lookups, or changed provider directives conservatively broaden the affected list.
This is a conservative recipe/graph impact set, not a list of versions proven
to contain the original bug. Review affected dependents and shared hashes;
version/compiler guards alone do not prove isolation. This report does not
start solves in other environments. Requeue every affected environment within
the delegated build scope, including earlier successful ones, and retain pending
impact outside that scope for its owner.

```bash
./cse-build login concretize --environment cce/common --reconcretize
```

Without `--reconcretize`, an existing lock is kept. A recipe change therefore
requires the explicit flag before its affected environment can build again.
The selected solve uses the existing workspace configuration and records the old
lock, the graph change and the new lock. A failed/interrupted solve retains its
recovery record and restores the selected manifest/lock before a safe retry.
Review unexpected version, variant, compiler, provider or dependency changes
before proceeding. The force solve may change more nodes than the corrected
package; it does not rebuild them by itself.

If the command reports `expected Spack 1.2.2 lockfile version 6` for a saved
`spack.lock.before`, the recovery helper needs the grouped-lockfile fix. Spack
1.2.2 uses version 7 for grouped environments. Apply the
[startup control update](STARTUP-PERMISSIONS.md#copy-and-paste-on-each-system),
then rerun the same selected reconcretize command. Keep the saved recovery
record and original lockfile header; the update preserves those files and the
verifier's recorded package policy.

Use the same explicit solve after changing a version or variant. `resume` checks
current root specifications against the lock, including grouped roots in older
workspaces. New solve records also detect selected manifest changes while
allowing module/view and operational settings to change independently. Edits
to included package/provider/concretizer policy files still require an explicit
solve: a historical lock cannot establish their previous contents.

A successful explicit solve clears pending recipe impact **only for this
environment**. Unselected affected locks remain marked stale for future builds.
A lock still having the same bytes does not automatically clear that state.
The internal `resolved --environment` acknowledgment is used by the successful
forced-solve operation; do not run it merely to bypass the build gate.

Direct `spack -e ... concretize` does not update this CSE completion record, even
when it produces the same lock hashes. If a teammate used that route and the
platform install reports pending overlays, use the complete
[CCE/platform reconcretize-and-install block](STARTUP-PERMISSIONS.md#direct-spack-solves-and-pending-cse-records).
That guide also distinguishes pending recipe records from an active workspace
operation lock.

## 3. Resume the same selected environment

Stay in the same login-node workspace when building there:

```bash
cd /absolute/path/to/existing-workspace
./cse-build login resume --environment cce/common
```

`resume` accepts both `login` and `compute`. For a compute-node build, use
`./cse-build compute resume --environment cce/common` from that context. Both
use the same recorded target, compiler, lock and install tree, with the selected
context's executable stage. Updating the controls is required if an older
launcher still reports `resume requires compute context`; follow
[the complete update procedure](BLUEBACK-UPDATE.md).

`resume` installs from that selected reviewed lock. Already installed matching
hashes are reused; corrected hashes build as needed. It does not reconcretize,
advance the rest of the trial stack, regenerate views/modules or publish them.
If another package fails, retain the log, correct its complete package directory,
then repeat the same edit/apply → selected reconcretize → selected resume loop.
Do not delete lockfiles or the install tree to restart this process.

No additional test program is needed merely to prove that the previously failing
package now builds. Reuse any applicable existing package checks and keep their
results. A change to dependency contracts, APIs, ABI or runtime behavior also
needs the relevant dependent/consumer check. Record tested combinations and
coverage gaps; the [package overlay workflow](PACKAGE-OVERLAY-WORKFLOW.md#4-prepare-and-manually-install-the-correction)
explains evidence-based scope. Release module/MPI acceptance remains separate.

## Working with an assisting agent

Start the agent with the existing workspace's `BUILD-AGENT.md` and
`BUILD-CONTEXT.yaml`; use this guide for detailed recovery commands.
For the Blueback source/tool update and login-node command sequence, start with
[Blueback update and build continuation](BLUEBACK-UPDATE.md). The source checkout
and generated workspace are different directories; a Git pull updates only the
source. A control refresh installs the new launcher into the existing workspace.

Have the agent record the failing environment, package, exact error and complete
recipe directory before editing. Use `overlay edit` or `apply` for new corrections;
use `reconcile` only when intentional changes are already present in the live
overlay, naming every changed package in one operation. Preserve existing fixes
and all referenced patch files. After explicit selected reconcretization, inspect
the reported graph change and resume that environment. A further failure repeats
the same loop. Use managed CSE commands for solves and builds so the overlay
journal records successful resolution.

Preserve the recorded install tree and padding, Spack and builtin-repository pins,
other environments' locks and existing installed prefixes. Do not reinitialize
the trial, update those pins, remove maintenance locks or mark journal entries
resolved as a workaround. `install --surface platform` checks all four platform
environments and refreshes their views/modules; use selected `resume` while
iterating on one failure. The full surface pass belongs after its pending
environments have been explicitly reconcretized.

## Records, interruption and restoration

```bash
./cse-build login overlay status
./cse-build login overlay status --record RECORD_ID_PRINTED_BY_APPLY
./cse-build login overlay restore --record RECORD_ID_PRINTED_BY_APPLY
```

Records live under `.cse-overlay/<id>/record.json` in this workspace. They retain
prior complete recipes and inventory, package file hashes, the affected old-lock
hashes, selected solve acknowledgments, and failed/replaced bytes. The package and
inventory are staged and promoted under the shared maintenance lock. A write
failure rolls them back; an unfinished transaction blocks further participating
build/overlay operations until recovered.

`restore` is a guarded recipe/inventory rollback. It refuses later recipe,
inventory, configuration, lock or presentation edits. Use it to cancel an overlay
before changing the solve. **After successful reconcretization, do not restore
the old recipe against the new lock.** Instead, apply the retained previous
complete package as a new correction, then reconcretize and resume the selected
environment again. When the record contains an older local overlay:

```bash
OLD_RECORD=RECORD_ID_WITH_THE_PREVIOUS_RECIPE
./cse-build login overlay apply --package netlib-lapack --environment cce/common \
  --from "$BUILD_WORKSPACE/.cse-overlay/$OLD_RECORD/original/package"
./cse-build login concretize --environment cce/common --reconcretize
./cse-build compute resume --environment cce/common
```

Supply `--package` explicitly for a retained backup directory. When the first
overlay was created from builtin, use the retained `edit-original/<package_dir>`
copy or another reviewed complete copy of that pinned recipe instead. The helper
never silently rolls back other environments' locks. Keep incomplete or failed
records for diagnosis.

If the editor or recipe validation fails, the editable copy remains under the
printed journal path. Correct those files, use `restore --record` to cancel the
unfinished edit, then `apply --from` that retained complete directory. This keeps
all work in the same operator workspace.

If an interrupted recipe/inventory promotion prevents `cse-build` from passing
its startup inventory gate, use the direct helper recovery path below. This
restores recorded bytes without going through that failing startup gate.

## Older launchers and direct recovery

For inspection and a manual selected-environment retry with the tools already
installed, use the [existing-tooling procedure](templates/PACKAGE-OVERLAY-QUICKSTART.md#inspect-an-existing-correction-with-the-installed-tools).
The following is an optional way to adopt the newer recovery helpers; it is
not a prerequisite for checking or retrying a teammate's correction.

An older launcher need not be replaced merely to apply a recipe. Enter its
default prepared tmux session with `./cse-build login`, then use the helper from
a reviewed current content checkout:

```bash
cd /absolute/path/to/existing-workspace
./cse-build login
OVERLAY_HELPER=/absolute/path/to/stack-content/pilots/cse-pilot/templates/scripts/workspace-overlay.py
spack python "$OVERLAY_HELPER" apply --environment cce/common \
  --from /absolute/path/to/corrections/netlib_lapack
```

The workspace defaults to `CSE_BUILD_WORKSPACE`; `--workspace` is also accepted.
Keep `workspace-build.py`, `overlay-recovery.py` and `verify-overlay-inputs.py`
adjacent to the helper. They are present together in the reviewed content tree.
The helpers retain the generated Python 3.6 floor. The previously sealed
`recovery.2` delivery predates these helpers; use a reviewed current checkout or
later delivery. Pulling source never updates an already generated workspace.

If the launcher lacks the selected solve/resume actions, use the companion helper
in the same prepared shell:

```bash
BUILD_HELPER=/absolute/path/to/stack-content/pilots/cse-pilot/templates/scripts/workspace-build.py
spack python "$BUILD_HELPER" concretize --workspace "$CSE_BUILD_WORKSPACE" \
  --environment cce/common --reconcretize
# In the existing prepared compute shell:
spack python "$BUILD_HELPER" resume --workspace "$CSE_BUILD_WORKSPACE" \
  --environment cce/common
```

For an interrupted overlay that blocks launcher startup, start from the saved
operator activation (which identifies `SPACK_ROOT` and `BUILD_WORKSPACE`) and use
the recorded runtime directly. Restore the helper's absolute path in this shell:

```bash
OVERLAY_HELPER=/absolute/path/to/stack-content/pilots/cse-pilot/templates/scripts/workspace-overlay.py
SPACK_DISABLE_LOCAL_CONFIG=true "$SPACK_ROOT/bin/spack" \
  -e "$BUILD_WORKSPACE/environments/cce/common" python "$OVERLAY_HELPER" restore \
  --workspace "$BUILD_WORKSPACE" --record RECORD_ID
```

This is recovery of recorded input bytes, not a build. If a selected build/solve
journal also reports live workers or incomplete restoration, resolve that journal
before changing recipes. Do not run an old broad `install` action while its lock
is reported stale, even if that old launcher lacks the new gate.

## Optional isolated candidate workflow

Use a separate candidate only when you deliberately want an isolated comparison
or expert test. `templates/scripts/overlay-recovery.py` retains the existing
`prepare → solve → retry → resume/export` interface. Its `--help` describes the
candidate path and explicit plan digest; invoke that helper directly rather than
the normal `cse-build overlay` front door. Candidate views and automatic module
generation remain disabled, and its focused retry tests the corrected hash.

Return accepted corrections to authored Stack Content and carry the complete
package directory plus evidence to another system. Apply it in that system's
own existing workspace, reconcretize its selected affected environment and resume
there. A correction bundle does not authorize copying another system's lockfile
or replacing its accepted publication. Public production activation remains a
separate decision.
