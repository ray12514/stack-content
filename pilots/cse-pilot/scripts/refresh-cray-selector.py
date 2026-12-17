"""Refresh only an existing CCE MPI selector between Trial 002 commands."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile

import yaml

PILOT = Path(__file__).resolve().parents[1]
CONTROL = runpy.run_path(str(PILOT / "scripts/refresh-workspace-controls.py"))
BUILD = runpy.run_path(str(PILOT / "templates/scripts/workspace-build.py"))
SELECTOR = Path("modulefiles/cce/lanes/MPI")
START = "# CSE native MPI dependency v1"
END = "# End CSE native MPI dependency"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def upgrade(text, version):
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version), "Invalid Cray MPICH version")
    name = "cray-mpich/" + version
    anchor = "prereq " + name + "\n"
    lines = text.splitlines()
    require(lines[:2] == ["#%Module1.0", "# CSE-PRESENTATION-MODULE: 1"] and
            "conflict Serial" in lines and "setenv STACK_MPI_INTERFACE \"platform-module-chain\"" in lines
            and [line for line in lines if line.startswith("prereq cray-mpich")] == [anchor.strip()],
            "Expected a reviewed CCE selector with one exact Cray MPICH prerequisite")
    for var, command in (("CSE_MPICC", "cc"), ("CSE_MPICXX", "CC"), ("CSE_MPIFC", "ftn")):
        values = [line.split(maxsplit=2)[-1] for line in lines if line.startswith(f"setenv {var} ")]
        require(len(values) == 1 and values[0] in (command, f'"{command}"', f"'{command}'"),
                "Check native compiler command " + var)
    template = (PILOT / "templates/_partials/mpi-lane.j2").read_text()
    snippet = template[template.index(START):template.index(END) + len(END)]
    updated = snippet.replace("{{ module }}", name) + "\n" + anchor
    if START in text or END in text:
        require(text.count(START) == 1 and updated in text, "Unexpected MPI dependency block")
        return text
    require(text.count(anchor) == 1, "Unknown MPI prerequisite layout")
    return text.replace(anchor, updated)


def refresh(workspace, apply):
    require(workspace.is_absolute() and not workspace.is_symlink(), "Use the shared workspace path")
    ws = workspace.resolve(strict=True)
    with CONTROL["_refresh_access"](ws, not apply):
        def safe(path):
            return CONTROL["_safe_path"](ws, Path(path))

        identity = CONTROL["_workspace_identity"](yaml.safe_load(safe("workspace-manifest.yaml").read_bytes()))
        site = identity[1]
        require(site in ("blueback", "fran") and ws.name == site + "-trial-002" and
                identity[2] == site + "-catalog-002", "Unexpected workspace identity")
        require("# CSE merged Foundation v1" in safe("cse-build").read_text(),
                "Run Trial 002 handoff section 1 first")
        BUILD["require_recovery_idle"](ws)
        BUILD["_reject_unfinished_overlay"](ws)
        require(len(list(ws.glob("environments/*/*/spack.lock"))) == 8, "Expected eight locks")
        lock = json.loads(safe("environments/cce/mpi-cray-mpich/spack.lock").read_bytes())
        mpi = [spec for spec in lock["concrete_specs"].values() if spec["name"] == "cray-mpich"]
        require(len(mpi) == 1 and mpi[0].get("external"), "Expected one external Cray MPICH provider")
        file = safe(SELECTOR)
        require(file.stat().st_uid == os.geteuid(), "Run as the original selector owner")
        before = file.read_bytes()
        after = upgrade(before.decode(), str(mpi[0]["version"])).encode()
        if after == before:
            print("CCE MPI selector already current")
            return
        print("CCE MPI selector will request the locked cray-mpich/" + str(mpi[0]["version"]))
        if not apply:
            print("Preview only")
            return
        guards = CONTROL["_input_guards"](ws)
        with tempfile.TemporaryDirectory() as tmp:
            staged = Path(tmp) / "MPI"
            staged.write_bytes(after)
            staged.chmod(stat.S_IMODE(file.stat().st_mode))
            require(file.read_bytes() == before, "Selector changed during review")
            record = CONTROL["_apply_transaction"](ws, [(SELECTOR, staged)], identity,
                                                    "presentation", guards=guards)
        print("CCE selector refresh record", record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o007)
    try:
        refresh(args.workspace, args.apply)
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError,
            CONTROL["RefreshError"], BUILD["BuildError"]) as error:
        sys.exit("HOLD — CCE MPI selector | " + str(error))
