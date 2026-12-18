"""Check both CMake releases and replay the GitHub maintenance block on synthetic sites."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

PILOT = Path(__file__).resolve().parents[1]
DOC = (PILOT / "TRIAL-002-CMAKE.md").read_text()
CODE = DOC.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
RECIPE = Path("package-repos/spack_repo/cse_trials/packages/cmake/package.py")
CURRENT = (PILOT / "templates" / RECIPE).read_text()
BASE = CURRENT.split("\n    def bootstrap_args")[0]
VERSIONS = ("3.31.12", "4.4.2")


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def setup_site(tmp_path, name="raider", rendered=False):
    root = tmp_path / "restricted"
    ws = root / "workspaces" / name / "initial-conversion-trials"
    if name == "blueback":
        ws /= "seed-recovery"
    ws /= name + "-trial-002"
    put(ws / RECIPE, CURRENT if rendered else BASE)
    put(ws / RECIPE.parents[2] / "repo.yaml", "repo:\n  namespace: cse_trials\n  api: v2.0\n")
    put(ws / "configs/common/repos.yaml", "repos:\n  cse_trials: ../../package-repos/spack_repo/cse_trials\n")
    put(ws / "configs/common/config.yaml", "config:\n  install_tree: /accepted/store\n")
    put(ws / "workspace-manifest.yaml", "schema_version: 1\n")
    run = "import runpy; m=runpy.run_path(%r); " % str(PILOT / "templates/scripts/workspace-overlay.py")
    subprocess.run([sys.executable, "-c", run +
                    "from pathlib import Path; p=Path('package-repos'); "
                    "Path(m['INVENTORY']).write_bytes(m['recovery'].json_bytes(m['gate'].snapshot(p)))"],
                   cwd=ws, check=True)
    put(ws / "env/select-build-context.sh", "CSE_LOGIN_STAGE_CANDIDATES=(\n '$WORKDIR'\n)\n")
    flags = ["-fstack-protector-strong", "-D_FORTIFY_SOURCE=2"]
    platform = {"fran": "cce", "blueback": "cce", "raider": "aocc", "wheat": "intel-oneapi-compilers"}[name]
    for surface in ("gcc", platform):
        for lane in ("core", "common", "serial", "mpi-cray-mpich" if platform == "cce" else "mpi-openmpi"):
            d = ws / "environments" / surface / lane
            put(d / "spack.yaml", "spack:\n  specs: [cmake]\n")
            nodes = {k * 32: {"name": "cmake", "version": version, "namespace": "cse_trials",
                              "parameters": {"cflags": flags, "cxxflags": flags}}
                     for k, version in zip("bc", VERSIONS)}
            put(d / "spack.lock", json.dumps({"_meta": {"lockfile-version": 7},
                "roots": [{"group": "core", "hash": h, "spec": "cmake"} for h in nodes],
                "concrete_specs": nodes}))
    put(ws / "cse-build", """#!/bin/bash
set -e
readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"
# source_fetch_receipt "$environment" check
echo "$*" >> calls
export CSE_BUILD_WORKSPACE="$PWD"
case "$2" in
  overlay) shift 2; exec "$PY" "$HELPER" "$@" ;;
  concretize)
    [[ ! -e interrupt || "$4" == gcc/core ]] || exit 7
    sed 's/bbbbbbbb/dddddddd/g;s/cccccccc/eeeeeeee/g' "environments/$4/spack.lock" > updated
    mv updated "environments/$4/spack.lock"
    exec "$PY" "$HELPER" resolved --environment "$4" ;;
  fetch) exec "$PY" simulate.py "$CACHE" "${4:-}" ;;
  permissions|verify) exit 0 ;;
  *) exit 22 ;;
esac
""")
    (ws / "cse-build").chmod(0o700)
    put(ws / "simulate.py", """import sys, runpy
from pathlib import Path
fn=runpy.run_path(%r)['fetch_receipt']
for p in Path('environments').glob('*/*/spack.lock'):
    lane=p.parent.relative_to('environments').as_posix()
    if not sys.argv[2] or lane == sys.argv[2]:
        for mode in ('begin','complete'):
            fn(Path.cwd(),lane,mode,sys.argv[1])
""" % str(PILOT / "templates/scripts/workspace-build.py"))
    return ws


def check(ws, answer="apply"):
    root = next(p for p in ws.parents if p.name == "restricted")
    env = dict(os.environ, PY=sys.executable, HELPER=str(PILOT / "templates/scripts/workspace-overlay.py"),
               WORKDIR=str(root.parent), CACHE=str(root / "cache/source"))
    block = CODE.replace('with open("/dev/tty") as tty:\n        return tty.readline().strip()', 'return input().strip()')
    return subprocess.run([sys.executable, "-I", "-B", "-c", block], text=True,
                          input=str(ws) + "\n" + answer + "\n", env=env, capture_output=True)


@pytest.mark.parametrize("system", ["raider", "fran", "blueback", "wheat"])
def test_deploy_without_failure_on_any_system(tmp_path, system):
    ws = setup_site(tmp_path, system)
    result = check(ws)
    assert result.returncode == 0, result.stderr + result.stdout[-1400:]
    assert (ws / RECIPE).read_text() == CURRENT
    calls = (ws / "calls").read_text().splitlines()
    assert sum("concretize --environment" in c for c in calls) == 8
    assert calls[-3:] == ["login permissions", "login verify", "login fetch"]
    assert not any("install" in c or "resume" in c for c in calls)


def test_preview_and_unknown_input(tmp_path):
    ws = setup_site(tmp_path)
    stage = tmp_path / ("spack-stage-cmake-3.31.12-" + "b" * 32)
    put(stage / "spack-build-01-bootstrap-out.txt", "warning: _FORTIFY_SOURCE requires optimization [-Wcpp]")
    result = check(ws, "")
    assert result.returncode == 0 and "Preview only" in result.stdout, result.stderr
    assert (ws / RECIPE).read_text() == BASE and "Saved phase logs 1" in result.stdout
    (ws / RECIPE).write_text("# local changes")
    assert "local CMake recipe" in check(ws).stderr


def test_already_rendered_and_reentry(tmp_path):
    ws = setup_site(tmp_path, rendered=True)
    for _ in range(2):
        result = check(ws)
        assert result.returncode == 0, result.stderr + result.stdout
    assert (ws / "calls").read_text().splitlines() == ["login verify", "login fetch", "login verify"]


def test_interrupted_after_first_solve(tmp_path):
    ws = setup_site(tmp_path)
    (ws / "interrupt").touch()
    first = check(ws)
    assert first.returncode and "launcher stopped" in first.stderr
    assert "login fetch" not in (ws / "calls").read_text()
    (ws / "interrupt").unlink()
    result = check(ws)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "Already resolved gcc/core" in result.stdout
    assert (ws / "calls").read_text().count("concretize --environment gcc/core ") == 1


@pytest.mark.parametrize("version", VERSIONS)
def test_cmake_bootstrap_flags(version, monkeypatch):
    class Builtin:
        def bootstrap_args(self):
            return [*self.extras, "--", "-DCMAKE_BUILD_TYPE=Release"]

    ns = {"BuiltinCmake": Builtin, "version": lambda *a, **kw: None}
    exec(CURRENT[CURRENT.index("class Cmake("):], ns)
    obj = ns["Cmake"]()
    obj.extras = []
    flags = ["-D_FORTIFY_SOURCE=2", "-fstack-protector-strong"]
    obj.spec = type("Spec", (), {"compiler_flags": {"cflags": flags, "cxxflags": flags}})()
    obj.spec.version = version
    obj.spec.satisfies = lambda s: s == "platform=linux"
    monkeypatch.setenv("CFLAGS", "-g")
    monkeypatch.delenv("CXXFLAGS", raising=False)
    assert obj.bootstrap_args() == ["CFLAGS=-g -O1", "CXXFLAGS=-O1", "--", "-DCMAKE_BUILD_TYPE=Release"]
    obj.extras = ["CXXFLAGS=-diag-disable=2196"]
    monkeypatch.setenv("CFLAGS", "-O2")
    assert obj.bootstrap_args() == ["CXXFLAGS=-diag-disable=2196 -O1", "--", "-DCMAKE_BUILD_TYPE=Release"]
    obj.spec.compiler_flags["cxxflags"] = flags + ["-O3"]
    assert obj.bootstrap_args() == Builtin.bootstrap_args(obj)
    obj.spec.compiler_flags = {}
    monkeypatch.delenv("CFLAGS")
    assert obj.bootstrap_args() == Builtin.bootstrap_args(obj)
    obj.spec.compiler_flags = {"cflags": flags}
    obj.spec.version = "3.30.9"
    assert obj.bootstrap_args() == Builtin.bootstrap_args(obj)
