"""Exercise the Fran review against actual CSE overlay transactions."""
import json
import runpy
import shutil
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[3]
PILOT = ROOT / "pilots/cse-pilot"
TEMPLATES = PILOT / "templates"
RECIPES = Path("package-repos/spack_repo/cse_trials/packages")
GATE = runpy.run_path(str(TEMPLATES / "scripts/verify-overlay-inputs.py"))
API = runpy.run_path(str(ROOT / "systems/fran/review-overlays.py"))


def record(root):
    repo = root / "package-repos"
    (repo / "overlay-inventory.json").write_text(json.dumps(GATE["snapshot"](repo)))


@pytest.fixture
def pair(tmp_path, monkeypatch):
    for key in ("CSE_BUILD_WORKSPACE", "CSE_MAINTENANCE_LOCK_FD", "CSE_OUTPUT_RECEIPT"):
        monkeypatch.delenv(key, raising=False)
    old, new = tmp_path / "old", tmp_path / "trial"
    for root in (old, new):
        shutil.copytree(TEMPLATES / "package-repos", root / "package-repos")
    env = new / "environments/cce/common"
    env.mkdir(parents=True)
    (env / "spack.yaml").write_text("spack: {specs: [netlib-lapack]}")
    (new / "configs/common").mkdir(parents=True)
    (new / "configs/common/repos.yaml").write_text("repos: {cse_trials: ../../package-repos/spack_repo/cse_trials}")
    (new / "workspace-manifest.yaml").write_text("schema_version: 1")
    (new / "scripts").symlink_to(TEMPLATES / "scripts", target_is_directory=True)
    entry = new / "cse-build"
    entry.write_text("#!/bin/sh\n[ \"$1 $2 $3\" = 'login overlay apply' ] || exit 2\n"
                     "shift 2\nexport CSE_BUILD_WORKSPACE=\"$PWD\"\nexec '" + sys.executable + "' scripts/workspace-overlay.py \"$@\"\n")
    entry.chmod(0o700)
    lapack = old / RECIPES / "netlib_lapack"
    lapack.mkdir()
    (lapack / "package.py").write_text("class NetlibLapack:\n    patch('site.patch')\n")
    (lapack / "site.patch").write_text("original site patch")
    record(old)
    return old, new



@pytest.fixture
def fran(pair, tmp_path, monkeypatch):
    old, ws = pair
    builtin = tmp_path / "builtin"
    monkeypatch.setenv("FRAN_PIN", "a" * 40)
    monkeypatch.setenv("FRAN_REVIEW_PIN", "b" * 40)
    monkeypatch.setenv("CSE_BUILTIN_REPO_PATH", str(builtin))
    for package in ["gsl", "netcdf_c", "netcdf_cxx", "netcdf_cxx4", "netcdf_fortran", "netlib_lapack"]:
        ref = builtin / "packages" / package
        ref.mkdir(parents=True)
        (ref / "package.py").write_text("class Recipe:\n    value = 1\n")
        if package == "netlib_lapack":
            continue
        site = old / RECIPES / package
        shutil.copytree(ref, site)
        if package == "netcdf_c":
            (site / "package.py").write_text("# local note\nclass Recipe:\n    value = 1\n")
        elif package in ("netcdf_cxx4", "netcdf_fortran"):
            (site / "package.py").write_text("class Recipe:\n    value = 2\n")
    (old / RECIPES / "dakota/package.py").write_text("class Dakota:\n    pass\n")
    record(old)
    return old, ws, tmp_path / "log", API["delta"](old, ws)


def test_fran_review(fran, monkeypatch):
    old, ws, log, _ = fran
    snap = GATE["snapshot"](old / "package-repos")
    answers = iter(["SHOW", "REVIEWED"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    proof = API["carry"](*fran)
    assert proof["decisions"]["cse_trials/packages/netcdf_c"]["status"] == "same-syntax"
    assert proof["decisions"]["cse_trials/packages/gsl"]["status"] == "identical"
    assert {Path(k).name for k in proof["carried"]} == {"netlib_lapack", "netcdf_cxx4", "netcdf_fortran"}
    assert (ws / RECIPES / "dakota/package.py").read_bytes() == (TEMPLATES / RECIPES / "dakota/package.py").read_bytes()
    assert not (ws / RECIPES / "gsl").exists()
    assert (ws / RECIPES / "netcdf_fortran/package.py").is_file()
    assert GATE["snapshot"](old / "package-repos") == snap
    assert API["carry"](*fran) == proof
    assert GATE["check"](ws / "package-repos") == []


@pytest.mark.parametrize("answer", ["KEEP netcdf_cxx4", "PINNED"])
def test_explicit_selection(fran, monkeypatch, answer):
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    proof = API["carry"](*fran)
    assert proof["carried"] == ([] if answer == "PINNED" else ["cse_trials/packages/netcdf_cxx4"])


@pytest.mark.parametrize("reason", ["cancel", "bad-input", "changed", "lock", "unlisted", "target"])
def test_holds(fran, monkeypatch, reason):
    old, ws, log, before = fran
    answer = {"cancel":"", "bad-input":"KEEP dakota"}.get(reason, "REVIEWED")
    monkeypatch.setattr("builtins.input", lambda prompt: answer)
    if reason == "changed":
        (old / RECIPES / "gsl/package.py").write_text("# tampered")
    if reason == "lock":
        (ws / "environments/cce/common/spack.lock").touch()
    if reason == "unlisted":
        (old / RECIPES / "zlib/package.py").write_text("# another edit")
        record(old)
        before = API["delta"](old, ws)
    if reason == "target":
        (ws / RECIPES / "hdf5/package.py").write_text("# another edit")
        record(ws)
    initial = GATE["snapshot"](ws / "package-repos")
    with pytest.raises(ValueError):
        API["carry"](old, ws, log, before)
    assert GATE["snapshot"](ws / "package-repos") == initial


def test_recover_line_71_and_recheck_after_solve(fran, monkeypatch):
    old, ws, log, before = fran
    run = log.parent / "private"
    lock = old / "environments/cce/serial/spack.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text(json.dumps(dict(concrete_specs={"test": dict(name="netcdf-cxx4")})))
    attempt = run / "overlay-review/attempt.prior"
    attempt.mkdir(parents=True)
    (attempt / "overlays-before.json").write_text("untouched")
    monkeypatch.setattr("builtins.input", lambda prompt: "REVIEWED")
    api = runpy.run_path(str(ROOT / "systems/fran/solve.py"))
    base = dict(workspace=str(old), overlays=before)
    first = api["verify_overlays"](run, ws, base, "workspace")
    proof = json.loads((run / "overlay-review/overlays.json").read_text())
    assert proof["decisions"]["cse_trials/packages/netcdf_cxx4"]["prior_lanes"] == ["cce/serial"]
    assert (attempt / "overlays-before.json").read_text() == "untouched"
    (ws / "environments/cce/common/spack.lock").touch()
    for phase in ("workspace", "core", "finish", "intake", "fetched"):
        assert api["verify_overlays"](run, ws, base, phase) == first
    (ws / RECIPES / "netcdf_cxx4/package.py").write_text("# changed")
    with pytest.raises(ValueError, match="Changed overlay evidence"):
        api["verify_overlays"](run, ws, base, "finish")


def test_restart_after_interrupted_apply(fran, monkeypatch):
    import subprocess
    old, ws, log, _ = fran
    invoke = subprocess.run
    applied = []

    def interrupt(command, **kwargs):
        if "--dry-run" not in command:
            if applied:
                raise RuntimeError("interrupted")
            applied.append(command)
        return invoke(command, **kwargs)

    monkeypatch.setattr("builtins.input", lambda prompt: "REVIEWED")
    monkeypatch.setattr(subprocess, "run", interrupt)
    with pytest.raises(RuntimeError, match="interrupted"):
        API["carry"](*fran)
    monkeypatch.setattr(subprocess, "run", invoke)
    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("duplicate prompt"))
    assert len(API["carry"](*fran)["carried"]) == 3


def test_preventive_cmake_update_keeps_exact_pinned_recipe(pair, tmp_path, monkeypatch):
    monkeypatch.setenv("FRAN_PIN", "a" * 40)
    old, ws = pair
    path = RECIPES / "cmake/package.py"
    (old / path).write_bytes((ws / path).read_bytes().split(b"\n    def bootstrap_args")[0])
    key = "cse_trials/packages/cmake"
    for valid in (True, False):
        retained, pinned = API["packages"](old), API["packages"](ws)
        def run():
            return API["select"](old, pinned, retained, tmp_path,
                                 {"changed": [key], "candidate_only": [], "retained_only": []}, tmp_path, False)
        if valid:
            assert run()["decisions"][key]["action"] == "pinned"
            (old / path).write_text("# site edit")
        else:
            with pytest.raises(ValueError, match="Unrecognized Fran overlays"):
                run()
