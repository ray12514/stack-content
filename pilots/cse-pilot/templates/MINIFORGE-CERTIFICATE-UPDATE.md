# Update Miniforge With the Existing Overlay

Use this procedure independently on **Blueback, Raider, Wheat and Fran** in
each system's existing, unfinished CSE trial workspace. No installed trial
application, Miniforge, Conda, Mamba, pip or trial Python is activated or run.
The commands use the existing Spack build tool and its maintenance interpreter.
An accepted/published release requires a new release candidate instead of
editing its recorded inputs.

The replacement is **miniforge3@26.9.4-1**, published October 26, 2026 and checked against the official release on November 4. Upstream
[security fix #910](https://github.com/conda-forge/miniforge/pull/910/files)
requires `ca-certificates >=2026.10.19`, `certifi >=2026.10.19` and
`pip >=26.2.2` in the installer. This refreshes Miniforge's own bundled trust
data. The system OpenSSL/curl trust update does not replace that payload.

This delivery contains a complete `cse_trials` recipe copied from the admitted
builtin commit `d4f7c711a6a42f1c4d551c8fd10fce9a11340a81`, with the new installer
checksums added and the existing installation behavior retained. It does not
advance Spack, builtin, compilers, MPI, the static catalog or workspace controls.
The trial roster selects the replacement for newly rendered workspaces; existing
workspaces also need the explicit root update in step 3.

If you arrived from a system's `UPDATE.md`, its startup block has already
updated the source checkout and opened the prepared shell. Use that page's
Miniforge blocks to apply this procedure; no second checkout or new maintenance
tool is needed.

| Linux installer | SHA-256 |
| --- | --- |
| x86_64 | `571b410272cc434f28bc6c5c49ca8ffd4a4d1bcba9f57f1b6baccdb46446cfcc` |
| aarch64 | `1f4e2f1898c054dd35133f778b92794116c28af330e5d5936d56d5f765401db4` |

Sources: [official release](https://github.com/conda-forge/miniforge/releases/tag/26.9.4-1),
[release assets and checksums](https://github.com/conda-forge/miniforge/releases/expanded_assets/26.9.4-1).
Spack installs this binary distribution; it does not compile Miniforge from
source. Reinstalling the old `26.1.1-3` installer would retain its old payload.


## What the certificate assessment found

The installer carries its own certificate packages. Batch installation installs
that payload even though it does not initialize Conda in the login shell.
Updating system OpenSSL or the system CA bundle does not replace Miniforge's
bundled files.

The checksum-verified Linux x86_64 installers were inspected without running
them. The original 26.1.1-3 carries ca-certificates/certifi 2026.2.25 and pip
26.0.1. Each of its three checked CA bundles trusted 8 of the 16 supplied
incident chains. The 26.9.4-1 installer carries ca-certificates/certifi
2026.10.23 and pip 26.2.2; all three bundles rejected all 16 chains.

See the [payload assessment](../MINIFORGE-PAYLOAD-ASSESSMENT.md) for hashes and
method. These are installer results, not measurements of the four live systems.
Inspect every installed prefix and any custom trust settings. Independent
Conda environments need their own assessment. The new installer also changes
base Python from the old 3.13 series to 3.14; preserve the trial's runtime
qualification boundary.

## 1. Receive the update and record the receiving workspace

Use the existing Stack Content checkout and trial workspace paths, never a
different system's lockfiles or build values. Stop/coordinate active builders
before changing their shared inputs. Older launchers/manual Spack commands do
not automatically participate in the newer helper's maintenance lock.

From the operator shell, update the clean rollout checkout:

```bash
export CONTENT="<absolute-existing-stack-content-checkout>"
git -C "$CONTENT" status --short --branch
git -C "$CONTENT" fetch origin codex/cse-system-readiness
# For a clean checkout already on this branch:
git -C "$CONTENT" merge --ff-only origin/codex/cse-system-readiness
git -C "$CONTENT" rev-parse HEAD
```

If the checkout is on another branch or has local changes, retain those changes
and obtain a separate clean checkout of the reviewed branch rather than forcing
a switch. Offline systems receive an exact export of that commit through the
normal transfer route. Keep the complete `pilots/cse-pilot/templates/scripts/`
directory together: the standalone helpers import their adjacent support files.
Keep the replacement package directory and this guide with the export. Stage
the matching installer in the normal source mirror if the target cannot fetch
GitHub assets; retain the checksum and keep checksum verification enabled.

Enter the existing prepared build session:

```bash
cd "<absolute-existing-trial-workspace>"
./cse-build login
```

Inside that prepared shell, restore `CONTENT` to the receiving checkout/export
path if the shell did not retain it. Set the first Core environment by its
recorded directory name; `gcc/core` is an example, not a universal path:

```bash
export CONTENT="<absolute-reviewed-stack-content-checkout-or-export>"
export ENVIRONMENT="gcc/core"
export ENV_DIR="$CSE_BUILD_WORKSPACE/environments/$ENVIRONMENT"
export UPDATE_SCRIPTS="$CONTENT/pilots/cse-pilot/templates/scripts"
export MINIFORGE_SOURCE="$CONTENT/pilots/cse-pilot/templates/package-repos/spack_repo/cse_trials/packages/miniforge3"
spack --version
spack -e "$ENV_DIR" config get repos
spack -e "$ENV_DIR" config get packages
spack -e "$ENV_DIR" find -c -d -L -N -v miniforge3
```

Record the system, workspace, source commit, Spack/builtin identities, old
Miniforge hashes/prefixes, current manifest/lock and any existing local
Miniforge overlay. The helpers retain input backups as part of the operations
below. Inspect existing local fixes before replacing that complete package
directory; merge any required local fixes into a separate reviewed correction
instead of discarding them. Other package overlays stay in place.

Also inspect all current trial locks for `miniforge3`, `python`, `openssl`,
`curl`, `py-certifi` and `py-pip` using Spack's metadata listings. Python's
presence alone does not establish that pip/certifi is installed. Standalone
Python using the admin-patched system OpenSSL/trust store has no interpreter
version change in this delivery. A Spack-built OpenSSL/CA bundle or independent
pip/certifi found on a receiving system requires a separate recorded correction;
do not declare that system fully remediated by this Miniforge update alone.

## 2. Preview and apply only the Miniforge overlay

The standalone route works with current and older `cse-build` launchers. It
uses their existing prepared shell without replacing controls or rendering a
new workspace:

```bash
spack python "$UPDATE_SCRIPTS/workspace-overlay.py" apply \
  --workspace "$CSE_BUILD_WORKSPACE" --environment "$ENVIRONMENT" \
  --package miniforge3 --from "$MINIFORGE_SOURCE" --dry-run
```

Review the complete package diff, current inventory and reported affected
environments. Then repeat the command without `--dry-run`. Existing inventories
must match their recipe bytes. On a legacy workspace with no inventory, explicit
apply validates the complete existing tree and admits its reviewed inventory;
it does not replace all overlays with those from the source checkout.

With a current launcher, the equivalent front door is
`./cse-build login overlay apply` with the same `--environment`, `--package`,
`--from` and preview options. Choose one route. Apply the overlay once per
workspace, then process each affected environment. If the exact overlay is
already present, compare the files/inventory and retain its existing admission
record rather than applying an identical correction again.

Prove the selected recipe comes from this workspace:

```bash
spack -e "$ENV_DIR" location --package-dir miniforge3
```

It must resolve to this workspace's
`package-repos/spack_repo/cse_trials/packages/miniforge3`, ahead of builtin.
No package has been installed or removed by this step.

## 3. Change the explicit version in each affected Core manifest

For the selected environment, preview the narrowly scoped change:

```bash
spack python "$UPDATE_SCRIPTS/update-miniforge-roots.py" \
  --workspace "$CSE_BUILD_WORKSPACE" --environment "$ENVIRONMENT"
```

Then repeat with `--apply`. The helper updates only explicit
`miniforge3@26.1.1-3` or `miniforge3@26.7.2-1` roots/definitions to `miniforge3@26.9.4-1` and removes an
explicit builtin namespace so the reviewed overlay can be selected. It preserves
other specs, variants, formatting, compiler/provider configuration and file
permissions. It retains the old manifest/lock in the printed `miniforge-update-*`
directory and never rewrites a lock. Already-updated roots are reported without
writing another record; that does not establish their lock or install status.
Unexpected versions or unsupported inline layouts stop for a manual review.

Repeat this step for the other compiler surface's Core environment if it
contains Miniforge, using its actual directory name. Do not replace all
environment manifests with newly rendered templates. An environment without
Miniforge needs no Miniforge root edit. Review any additional affected locks
reported by the overlay helper before building those environments again.

The two-Core root edit does not limit the full rebuild scope. Earlier shared
overlays found during CCE work can also change GCC Common, Serial and MPI hashes,
even if those environments built successfully beforehand. Blueback and Fran
need a complete four-environment GCC review/build pass and the corresponding
CCE review. Check all eight environments on Raider and Wheat as well through
the [shared overlay catch-up procedure](../SYSTEM-READINESS.md#check-earlier-overlays-in-all-eight-environments)
before emitting modules or accepting private-cache uploads.

## 4. Explicitly reconcretize and install the selected environment

For a current launcher:

```bash
./cse-build login concretize --environment "$ENVIRONMENT" --reconcretize
```

For an older launcher, use the companion helper in the prepared login shell:

```bash
spack python "$UPDATE_SCRIPTS/workspace-build.py" concretize \
  --workspace "$CSE_BUILD_WORKSPACE" --environment "$ENVIRONMENT" --reconcretize
```

Choose one solve route. Review the retained graph delta and confirm the selected
Miniforge namespace/version and unchanged system OpenSSL/curl externals. Explain
any other changed versions, variants or hashes before installation. A force
solve can change more nodes than Miniforge, even though only its root was edited.
Do not delete locks or bypass stale-lock gates. Fetch/stage the newly locked
installer through the existing source-mirror procedure before an offline build.

In the normal compute allocation, enter the existing prepared compute session
and restore the same `ENVIRONMENT`/`UPDATE_SCRIPTS` values. For a current launcher:

```bash
./cse-build compute resume --environment "$ENVIRONMENT"
```

For an older launcher, enter `./cse-build compute`, then run:

```bash
spack python "$UPDATE_SCRIPTS/workspace-build.py" resume \
  --workspace "$CSE_BUILD_WORKSPACE" --environment "$ENVIRONMENT"
```

Resume installs the reviewed lock and reuses matching installed hashes. It does
not install from the old lock, activate Miniforge, run application qualification
tests or publish modules. Do not add `--test` or run Conda/Mamba/pip/trial Python.
The installer itself necessarily runs as part of the authorized package build.

## 5. Inspect build records and retire the old installation

Use Spack metadata to record the new version/hash/prefix and successful install
log. Inspect the new prefix's `conda-meta/*.json` files with the maintenance
interpreter or a text reader to verify the bundled certificate and pip versions
against the minima above. Do not run that prefix's executables. Installation and
static payload checks do not establish runtime qualification; keep the result
unactivated until that use is permitted.

For the selected Core environment, this reads the package inventory and all
three CA bundles with the maintenance Python. It does not execute a program
from the installed prefix:

```bash
export ENV_DIR="$CSE_BUILD_WORKSPACE/environments/$ENVIRONMENT"
export MINIFORGE_PREFIX="$(spack -e "$ENV_DIR" location -i miniforge3@26.9.4-1)"
"$CSE_PYTHON" - "$MINIFORGE_PREFIX" <<'PY'
import hashlib, json, re, sys
from pathlib import Path
prefix = Path(sys.argv[1])
floors = {"ca-certificates": (2026, 10, 19),
          "certifi": (2026, 10, 19), "pip": (26, 2, 2)}
found = {}
for path in (prefix / "conda-meta").glob("*.json"):
    record = json.loads(path.read_text())
    name = record.get("name")
    if name in floors:
        version = record["version"]
        if not re.fullmatch(r"\d+(?:\.\d+){1,2}", version):
            raise SystemExit("Review unsupported version: " + version)
        if tuple(map(int, version.split("."))) < floors[name]:
            raise SystemExit("Certificate update incomplete: " + name + " " + version)
        found[name] = version
        print(name, version, record.get("build", ""))
if set(found) != set(floors):
    raise SystemExit("Missing package records: " + str(set(floors) - set(found)))
expected = {
    "ssl/cacert.pem": "2ef52ad56b4803e264045c915e55c236cbfa045b84b81efefc218a19eb44bd2b",
    "lib/python*/site-packages/certifi/cacert.pem": "2ef52ad56b4803e264045c915e55c236cbfa045b84b81efefc218a19eb44bd2b",
    "lib/python*/site-packages/pip/_vendor/certifi/cacert.pem": "50f79f98dac192b20dbf73f35c56f0b0c557ab267ff5199d1117cc1180b70785",
}
for pattern, digest in expected.items():
    paths = list(prefix.glob(pattern))
    if len(paths) != 1:
        raise SystemExit("Expected one bundle: " + pattern)
    actual = hashlib.sha256(paths[0].read_bytes()).hexdigest()
    print(paths[0], actual)
    if actual != digest:
        raise SystemExit("Bundle differs from the audited Linux x86_64 installer; review it.")
print("Package floors and audited Linux x86_64 CA bundle bytes match.")
PY
```

Repeat for the other Core environment. Matching hashes establish the audited
bundle bytes; they do not clear a custom CA-path override or update another
Conda environment. A modified bundle or another architecture needs its own
recorded assessment rather than suppressing this check. The replacement's
recorded offline chain checks are in the
[payload evidence](../evidence/miniforge-26.9.4-1-payload.json).

Update every current environment that references an old Miniforge hash before
removing its prefix. Miniforge is in the shared Spack install tree, not merely
inside one workspace directory. Inspect other trial workspaces using that store
as well as the two Core lanes. Remove obsolete module/view references through
the existing reviewed module/view maintenance procedure, without loading them;
this does not authorize user publication.

For each reviewed obsolete hash, from the prepared Spack shell with no active
environment selected, use the global-store commands below. Substitute the
actual full recorded old hash; do not use the example literally:

```bash
export OLD_HASH="<reviewed-old-full-miniforge-hash>"
find "$CSE_BUILD_WORKSPACE/environments" -name spack.lock -type f \
  -exec grep -lF "$OLD_HASH" {} +
```

Repeat that live-lock search for **every independent workspace sharing this
install tree**. Stop if any lock is printed or any directory cannot be read;
reconcile those references first. Also require no active workflow, view or module
to use the old prefix. Retained backup locks are historical evidence, not live
environments. Spack's uninstall guard checks registered environments and may
miss independent path-based CSE workspaces, so its guard does not replace this
explicit audit. Only after those checks:

```bash
spack -E find -lvp "/$OLD_HASH"
spack -E dependents --installed "/$OLD_HASH"
spack -E uninstall "/$OLD_HASH"
```

Spack's normal uninstall review and dependency/environment checks must also pass.
Do not use `--force`, `--all`, an unqualified `miniforge3` uninstall or `rm -rf`
on the prefix. If Spack reports another environment reference, reconcile it
before removing the exact hash. Recheck module/view links after removal and
retain the old input/lock/log records as evidence, not runnable fallback inputs.
If an old binary was placed in a build cache, also retire that exact cache entry
through its existing release procedure so it cannot be reintroduced.

## Completion record for the four systems

Record separately for Blueback, Raider, Wheat and Fran: delivered content
commit, receiving workspace, overlay receipt, selected environment names,
before/after manifest and lock hashes, new Miniforge hash/prefix, installer and
static payload evidence, admin-owned trust-update status, old-hash retirement,
and any independent Python/pip/certifi findings. Roll out to one system first,
then repeat the same reviewed files on the other three. The source checkout
alone cannot establish any target system's current remediation status.
