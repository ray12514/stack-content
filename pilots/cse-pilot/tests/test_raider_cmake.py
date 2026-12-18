"""Exercise the exact Raider runbook with real overlay transactions and simulated solves."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

PILOT = Path(__file__).resolve().parents[1]
DOC = (PILOT / "TRIAL-002-CMAKE.md").read_text()
CODE = DOC.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
HASH = "b" * 32
RECIPE = Path("package-repos/spack_repo/cse_trials/packages/cmake/package.py")
MESSAGE = "error: #warning _FORTIFY_SOURCE requires compiling with optimization (-O) [-Werror=cpp]"


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture()
def site(tmp_path):
    ws = tmp_path / "restricted/workspaces/raider/initial-conversion-trials/raider-trial-002"
    put(ws / RECIPE, (PILOT / "templates" / RECIPE).read_text())
    put(ws / RECIPE.parents[2] / "repo.yaml", "repo:\n  namespace: cse_trials\n  api: v2.0\n")
    put(ws / "configs/common/repos.yaml", "repos:\n  cse_trials: ../../package-repos/spack_repo/cse_trials\n")
    put(ws / "configs/common/config.yaml", "config:\n  install_tree: /accepted/store\n")
    put(ws / "workspace-manifest.yaml", "schema_version: 1\n")
    run = "import runpy; m=runpy.run_path(%r); " % str(PILOT / "templates/scripts/workspace-overlay.py")
    subprocess.run([sys.executable, "-c", run +
                    "from pathlib import Path; p=Path('package-repos'); "
                    "Path(m['INVENTORY']).write_bytes(m['recovery'].json_bytes(m['gate'].snapshot(p)))"],
                   cwd=ws, check=True)
    stage = tmp_path / ("spack-stage-cmake-3.31.12-" + HASH)
    put(stage / "spack-build-out.txt", MESSAGE)
    put(stage / "spack-build-01-bootstrap-out.txt", MESSAGE)
    put(ws / "env/select-build-context.sh", "CSE_LOGIN_STAGE_CANDIDATES=(\n '$WORKDIR'\n)\n")
    flags = ["-fstack-protector-strong", "-D_FORTIFY_SOURCE=2"]
    gcc = "a" * 32
    for surface in ("gcc", "aocc"):
        for lane in ("core", "common", "serial", "mpi-openmpi"):
            d = ws / "environments" / surface / lane
            put(d / "spack.yaml", "spack:\n  specs: [cmake]\n")
            put(d / "spack.lock", json.dumps({"_meta": {"lockfile-version": 7},
                "roots": [{"group": "core", "hash": HASH, "spec": "cmake"}],
                "concrete_specs": {
                    gcc: {"name": "gcc", "version": "12.5.0"},
                    HASH: {"name": "cmake", "version": "3.31.12", "parameters": {
                        "cflags": flags, "cxxflags": flags, "build_type": "Release"},
                        "dependencies": [{"hash": gcc, "parameters": {"virtuals": ["c", "cxx"]}}]}}}))
    put(ws / "cse-build", """#!/bin/bash
readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"
echo "$*" >> calls
export CSE_BUILD_WORKSPACE="$PWD"
case "$2" in
  overlay) shift 2; exec "$PY" "$HELPER" "$@" ;;
  concretize) exec "$PY" "$HELPER" resolved --environment "$4" ;;
  verify|fetch) exit 0 ;;
  *) exit 22 ;;
esac
""")
    (ws / "cse-build").chmod(0o700)
    return ws, stage


def check(site, answer="apply"):
    ws, stage = site
    env = dict(os.environ, PY=sys.executable, HELPER=str(PILOT / "templates/scripts/workspace-overlay.py"),
               WORKDIR=str(stage.parent))
    return subprocess.run([sys.executable, "-c", CODE.replace('open("/dev/tty") as tty', 'open(0, closefd=False) as tty')
                           .replace("return tty.readline().strip()", "return input().strip()")],
                          text=True, input=str(ws) + "\n" + answer + "\n", env=env, capture_output=True)


@pytest.mark.parametrize("kind", ["warning", "build", "earlier", "different"])
def test_hold_before_writes(site, kind):
    ws, stage = site
    phase = stage / "spack-build-01-bootstrap-out.txt"
    if kind == "warning":
        phase.write_text(MESSAGE.replace("error:", "warning:").replace("-Werror=cpp", "-Wcpp"))
    if kind == "build":
        phase.rename(stage / "spack-build-02-build-out.txt")
    if kind == "earlier":
        phase.write_text("fatal error: missing file\n" + MESSAGE)
    if kind == "different":
        (ws / RECIPE).write_text("# existing change\n")
    result = check(site)
    assert result.returncode and "HOLD" in result.stderr
    assert not (ws / "calls").exists()


def test_preview_apply_and_reentry(site, monkeypatch):
    ws, _ = site
    preview = check(site, "")
    assert preview.returncode == 0 and "Preview only" in preview.stdout, preview.stderr + preview.stdout
    assert (ws / RECIPE).read_bytes() == (PILOT / "templates" / RECIPE).read_bytes()
    result = check(site)
    assert result.returncode == 0, result.stderr + result.stdout
    calls = (ws / "calls").read_text().splitlines()
    assert sum("concretize --environment" in c for c in calls) == 8
    assert calls[-2:] == ["login verify", "login fetch"]
    assert not any("install" in c or "resume" in c for c in calls)
    again = check(site)
    assert again.returncode == 0 and again.stdout.count("Already resolved") == 8, again.stderr + again.stdout
    method = (ws / RECIPE).read_text().split("    def bootstrap_args(self):", 1)[1]

    class Base:
        def bootstrap_args(self):
            return ["--prefix=X", "--", "-DCMAKE_BUILD_TYPE=Release"]

    ns = {"Base": Base}
    exec("class Candidate(Base):\n    def bootstrap_args(self):" + method, ns)
    obj = ns["Candidate"]()
    obj.spec = type("Spec", (), {"compiler_flags": {"cflags": ["-D_FORTIFY_SOURCE=2"],
                                                     "cxxflags": ["-D_FORTIFY_SOURCE=2"]}})()
    obj.spec.satisfies = lambda s: True
    monkeypatch.setenv("CFLAGS", "-g")
    monkeypatch.delenv("CXXFLAGS", raising=False)
    assert obj.bootstrap_args() == ["--prefix=X", "CFLAGS=-g -O1", "CXXFLAGS=-O1", "--", "-DCMAKE_BUILD_TYPE=Release"]
    monkeypatch.setenv("CFLAGS", "-O2")
    assert obj.bootstrap_args()[1] == "CXXFLAGS=-O1"
    for skip in ("@=3.31.12", "%c=gcc", "%cxx=gcc"):
        obj.spec.satisfies = lambda s: skip not in s
        assert obj.bootstrap_args() == Base().bootstrap_args()


def test_interrupted_after_first_solve(site):
    ws, _ = site
    launcher = ws / "cse-build"
    prior = launcher.read_text()
    launcher.write_text(prior.replace('concretize) exec', 'concretize) [[ "$4" == gcc/core ]] || exit 7; exec'))
    first = check(site)
    assert first.returncode and "launcher stopped" in first.stderr
    assert "login fetch" not in (ws / "calls").read_text()
    launcher.write_text(prior)
    result = check(site)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "Already resolved gcc/core" in result.stdout
    assert (ws / "calls").read_text().count("concretize --environment gcc/core ") == 1
