"""Run the Fran handoff against real synthetic fetch receipts and a stand-in launcher."""
import os
from pathlib import Path
import runpy
import subprocess

import pytest

PILOT = Path(__file__).resolve().parents[1]
BUILD = runpy.run_path(str(PILOT / "templates/scripts/workspace-build.py"))
HANDOFF = (PILOT / "TRIAL-002-HANDOFF.md").read_text()
CHECK = HANDOFF.split("## 3. Fran teammate login check")[1].split("```bash\n")[1].split("\n```")[0]


def put(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


@pytest.fixture
def shared(tmp_path):
    root = tmp_path.resolve() / "restricted"
    ws = root / "workspaces/fran/initial-conversion-trials/fran-trial-002"
    cache = root / "cache/source"
    cache.mkdir(parents=True)
    (root / "releases/fran/fran-trial-002").mkdir(parents=True)
    put(ws / "workspace-manifest.yaml", "synthetic")
    put(ws / "cse-build", """#!/bin/bash
readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"
# CSE merged Foundation v1
echo "$*" >> calls
[[ "$*" = "login status" || "$*" = "login verify" ]] || exit 9
[[ "$*" != "login verify" || -z "$FAIL_VERIFY" ]]
""")
    (ws / "cse-build").chmod(0o770)
    for compiler in ("gcc", "cce"):
        for lane in ("core", "common", "serial", "mpi-cray-mpich"):
            name = compiler + "/" + lane
            for f in ("spack.lock", "spack.yaml"):
                put(ws / "environments" / name / f, "{}")
            BUILD["fetch_receipt"](ws, name, "begin", str(cache))
            put(ws / ".cse-source-fetch" / name / "fetch.log", "synthetic fetch")
            BUILD["fetch_receipt"](ws, name, "complete", str(cache))
    return ws


def run(ws, fail=""):
    return subprocess.run(["bash", "-c", CHECK.replace("</dev/tty", "")], input=str(ws) + "\n",
                          text=True, capture_output=True,
                          env=dict(PATH=os.environ["PATH"], WORKDIR=str(ws.parents[4]), FAIL_VERIFY=fail))


def test_check_all_without_install(shared):
    result = run(shared)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("Receipt OK") == 8 and "FRAN ACCESS OK" in result.stdout
    assert (shared / "calls").read_text().splitlines() == ["login status", "login verify"]


@pytest.mark.parametrize("target", [
    ".cse-source-fetch/cce/mpi-cray-mpich/fetch.log",
    ".cse-source-fetch/gcc/serial/receipt.json",
    "environments/gcc/common/spack.lock",
    "environments/cce/core/spack.yaml",
])
def test_stale_evidence_stops(shared, target):
    (shared / target).write_text("changed")
    result = run(shared)
    assert result.returncode and "HOLD" in result.stderr and "FRAN ACCESS OK" not in result.stdout


def test_access_or_group_gate_stops(shared):
    assert run(shared, "yes").returncode
    (shared.parents[3] / "cache/source").rmdir()
    result = run(shared)
    assert result.returncode and "shared source cache" in result.stderr


def test_owner_and_builder_blocks_are_bash():
    for section in HANDOFF.split("```bash\n")[1:]:
        subprocess.run(["bash", "-n"], input=section.split("\n```")[0], text=True, check=True)
