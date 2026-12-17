# Fran Trial 002 builder handoff

**Personal checkout or Git dubious ownership under tools?** With writers stopped, run [1. Enable login and compute builds](TRIAL-002-HANDOFF.md#1-enable-login-and-compute-builds) once and enter `fran`. Skip the diagnostic below if you already know the location. The receiving builder waits for the new handoff.

For an unknown location, start with [Fran recipe access check](#fran-recipe-access-check).

## Owner checklist

With other writers stopped, open [Trial 002 fetch and builder handoff](TRIAL-002-HANDOFF.md).
Run **1. Enable login and compute builds** on Fran as the original owner. Enter
`fran` for initial handoff or repair. Expect a pinned checkout under `restricted/recipes/spack-packages`. Keep global Git settings unchanged. Keep both the workspace path and builder group printed at the end.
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

## Fran recipe access check

**Stop before install** if either status or verify reports
`admitted local builtin package repository is unavailable`. Unloading an
ambient Cray programming environment is expected. The following error exits
the launcher with status 2 before it lists the environments. The shared Spack
runtime, the builtin recipes, the CSE overlays and the source cache are separate.

**Owner first. Run this entire block from any directory on Fran.** Use the
same account that prepared Trial 002. No activation, checkout or directory
change is needed. This reads the saved solve record or operator session as
data. If you customized `FRAN_RUN` or `WORK_ROOT`, retain those settings.
If no saved location is available, paste the absolute **Shared workspace**
printed by the handoff when prompted. The block also works directly in the
shared workspace for a second builder without an operator session.

The old `HOLD WRONG_WORKSPACE` meant the check had not yet read a recipe
path. This version prints `FRAN WORKSPACE` before checking the recorded
builtin directory. It does not run the launcher, Git or Spack. Keep paths
private and compare only the result codes. If your account passes, you can
send just the block to the second builder internally.

```bash
python3 -B - <<'CSE_RECIPE_CHECK'
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import sys

def hold(code, path):
    print("HOLD", code, "| local path", path)
    sys.exit(2)

def field(key):
    prefix = "readonly " + key + "="
    rows = [line[len(prefix):] for line in lines if line.startswith(prefix)]
    if len(rows) != 1:
        hold("LAUNCHER_FIELD_" + key, launcher)
    tokens = shlex.split(rows[0])
    if len(tokens) != 1 or not Path(tokens[0]).is_absolute():
        hold("UNEXPECTED_PATH_" + key, launcher)
    return Path(tokens[0])

def probe(path, kind):
    for parent in reversed(path.parents):
        info = parent.stat()
        if not stat.S_ISDIR(info.st_mode) or not os.access(str(parent), os.X_OK):
            hold("PARENT_TRAVERSAL", parent)
    info = path.stat()
    if kind == "git":
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            hold("GIT_TYPE", path)
    elif kind == "file" and not stat.S_ISREG(info.st_mode):
        hold("FILE_TYPE", path)
    elif kind == "directory" and not stat.S_ISDIR(info.st_mode):
        hold("DIRECTORY_TYPE", path)
    flags = os.R_OK | (os.X_OK if stat.S_ISDIR(info.st_mode) else 0)
    if not os.access(str(path), flags):
        hold("ACCESS", path)
    if stat.S_ISREG(info.st_mode):
        with path.open("rb") as stream:
            stream.read(1)

run = Path(os.environ.get("FRAN_RUN") or Path.home() / "STACK_TESTING/fran-trial-002")
record = run / "recipe-selection.json"
trial = "fran-trial-002"
relative = Path("restricted/workspaces/fran/initial-conversion-trials") / trial

def locate():
    saved = run / "verified-locks.json"
    if saved.is_file():
        info = json.loads(saved.read_text())
        proof = Path(info["provenance"])
        evidence = proof.parent.parent
        if (not proof.is_absolute() or proof.name != "provenance.json" or
                tuple(evidence.parts[-4:]) != ("restricted", "evidence", "fran", trial)):
            hold("CHECK_SOLVE_RECORD", saved)
        raw = proof.read_bytes()
        if hashlib.sha256(raw).hexdigest() != info["sha256"]:
            hold("CHECK_SOLVE_RECORD", proof)
        solved = json.loads(raw)
        if solved.get("trial") != trial or solved.get("stage") != "verified-locks":
            hold("CHECK_SOLVE_RECORD", proof)
        if record.is_file() and hashlib.sha256(record.read_bytes()).hexdigest() != solved.get("recipe"):
            hold("CHECK_RECIPE_RECORD", record)
        return evidence.parents[3] / relative, "saved solve"
    work = Path(os.environ.get("WORK_ROOT") or Path.home() / "STACK_TESTING")
    session = work / "operator-sessions/fran" / trial / "activate.sh"
    if session.is_file():
        if session.is_symlink() or session.stat().st_uid != os.geteuid():
            hold("CHECK_SESSION", session)
        prefix = "export CSE_TRIAL_ROOT="
        roots = [shlex.split(s[len(prefix):]) for s in session.read_text().splitlines()
                 if s.startswith(prefix)]
        if len(roots) != 1 or len(roots[0]) != 1 or not Path(roots[0][0]).is_absolute():
            hold("CHECK_SESSION", session)
        return Path(roots[0][0]) / relative, "saved session"
    here = Path.cwd()
    if tuple(here.parts[-5:]) == relative.parts:
        return here, "shared workspace"
    print("No saved location. Paste the absolute Shared workspace from the Fran handoff:", flush=True)
    try:
        with open("/dev/tty") as tty:
            path = Path(tty.readline().strip())
    except OSError:
        hold("NEED_SHARED_WORKSPACE", saved)
    if not path.is_absolute() or tuple(path.parts[-5:]) != relative.parts:
        hold("CHECK_SHARED_WORKSPACE", path)
    return path, "handoff"

try:
    ws, source = locate()
    launcher = ws / "cse-build"
    print("FRAN WORKSPACE", source, "| local path", ws)
    if ws.is_symlink() or launcher.is_symlink() or not launcher.is_file():
        hold("LAUNCHER_MISSING_OR_INACCESSIBLE", launcher)
    lines = launcher.read_text().splitlines()
    repo = field("CSE_BUILTIN_REPO_PATH")
    checkout = field("CSE_BUILTIN_REPO_CHECKOUT")
    if checkout not in repo.parents and checkout != repo:
        hold("RECIPE_OUTSIDE_CHECKOUT", repo)
    if record.is_file() and not record.is_symlink():
        selected = json.loads(record.read_bytes())
        if selected.get("path") != str(repo) or selected.get("checkout") != str(checkout):
            pin = selected.get("commit")
            previous = field("CSE_RECORDED_SHARED_SPACK_ROOT").parent.parent / ("spack-packages-" + str(pin))
            dest = ws.parents[3] / "recipes/spack-packages" / str(pin)
            active = hashlib.sha256(launcher.read_bytes()).hexdigest()
            config = hashlib.sha256((ws / "configs/common/repos.yaml").read_bytes()).hexdigest()
            if checkout not in (dest, previous) or repo != checkout / "repos/spack_repo/builtin":
                hold("RECORD_PATH_MISMATCH", record)
            for journal in (ws / ".cse-control-refresh").glob("*/record.json"):
                row = json.loads(journal.read_bytes())
                if (row.get("workspace") == str(ws) and row.get("status") == "applied"
                        and row.get("path_policy") == "recipe-location"
                        and [(entry["path"], entry["new"]["sha256"]) for entry in row["entries"]]
                        == [("cse-build", active), ("configs/common/repos.yaml", config)]):
                    print("SHARED_RECIPE_RELOCATION | original selection retained as history")
                    break
            else:
                hold("RECORD_PATH_MISMATCH", record)
        print("SETUP_SOURCE", selected.get("selected_from", "unknown"))
        print("RECORDED_PIN", selected.get("commit", "unknown"))
    else:
        print("NO_OPERATOR_RECORD | checking launcher paths only")
    local = any(part in (".spack", "cse-spack", "package_repos") for part in checkout.parts)
    location = "CURRENT_HOME" if Path.home() in checkout.parents else "CACHE_PATTERN" if local else "OTHER"
    if checkout.parent == ws.parents[3] / "recipes/spack-packages":
        location = "VERSIONED_RECIPES"
    elif checkout.name.startswith("spack-packages-"):
        location = "LEGACY_CHECKOUT | owner repeat Section 1"
    print("LOCATION", location, "| recorded checkout", checkout)
    for label, path, kind in (
        ("REPO_YAML", repo / "repo.yaml", "file"),
        ("PACKAGES", repo / "packages", "directory"),
        ("GIT_METADATA", checkout / ".git", "git"),
    ):
        try:
            probe(path, kind)
        except FileNotFoundError as exc:
            hold(label + "_MISSING", exc.filename)
        except PermissionError as exc:
            hold(label + "_DENIED", exc.filename)
        print("OK", label)
except (OSError, ValueError, AttributeError, KeyError, TypeError) as exc:
    hold("INSPECTION_ERROR", str(exc))
print("RECIPE_PATHS_OK | current account only | run the launcher checks next")
CSE_RECIPE_CHECK
```

| Result | Next action |
|---|---|
| `CHECK_SOLVE_RECORD`, `CHECK_SESSION`, `CHECK_RECIPE_RECORD` or `LAUNCHER_MISSING_OR_INACCESSIBLE` | Check the original Fran run location and mount. Keep the evidence intact. These results precede recipe access checks. |
| `RECORD_PATH_MISMATCH` | Confirm the original Fran run directory and workspace. Preserve the original evidence. |
| Owner gets `CURRENT_HOME` or `CACHE_PATTERN` | If the printed location is personal, use **1. Enable login and compute builds** with `fran`. Keep your home and WORKDIR private. |
| Owner passes, receiver gets `PARENT_TRAVERSAL`, `ACCESS` or `*_DENIED` | For a shared checkout, have its owner or administrator check group traversal through the reported parent and read/search access to the recipe checkout and Git metadata. Confirm group membership in a fresh session. Keep the checkout read-only for builders. |
| `*_MISSING` | Compare the same workspace, mount and login host. If both users see missing files, have the tool owner restore the admitted checkout at its recorded location and verify the pin. |
| Both get `RECIPE_PATHS_OK` | Repeat the two commands below. They also verify the repository origin, revision, cleanliness and workspace. For Git ownership errors, use [Shared recipe repair](TRIAL-002-HANDOFF.md#shared-recipe-repair). Keep global Git settings unchanged. |

Changing Spack mode cannot change these two recorded recipe paths. The
permissions action manages generated workspace outputs and does not grant
access through another user's private directories. A location change requires
review of both the launcher and `configs/common/repos.yaml`, the recorded
inputs and affected fetch receipts. Preserve the original solve. Do not
edit the pin, redirect the checkout with a symlink or reconcretize as a shortcut.

**Retry under the receiving account** in the same workspace after the repair,
with other writers stopped. Send the following directly to the builder.

```bash
./cse-build login status &&
./cse-build login verify &&
echo 'Fran login checks passed'
```

Only proceed when both commands succeed and the owner has cleared the sources
and handed over the build. A path check alone cannot approve an install.

## What the handoff checks

- The owner block runs `./cse-build login permissions` and `./cse-build login verify`.
  The repair handles eligible shared files owned by the person running it and
  reports exceptions owned by another account. It checks the install root and
  leaves individual package prefixes under Spack's permissions policy.
- The receiving account runs the two login commands in the email.
  The launcher checks actual group membership, executable staging, approved
  Spack, the recorded builtin checkout and shared permissions. For deeper troubleshooting, the [optional Section 3 block](TRIAL-002-HANDOFF.md#3-teammate-login-check) also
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
