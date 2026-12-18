"""Trial 002 pre-solve overlay carryover using the actual CSE overlay transaction code."""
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
API = runpy.run_path(str(ROOT / "systems/blueback/refresh-catalog.py"))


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


def run(pair, name="first"):
    old, new = pair
    logs = new.parent / name
    logs.mkdir()
    API["carry_overlays"](old, new, logs)
    return json.loads((logs / "overlays.json").read_text())


@pytest.mark.parametrize("hdf5", ["candidate_only", "changed", "unchanged"])
def test_carry_and_resume(pair, hdf5):
    old, new = pair
    recipe = old / RECIPES / "hdf5"
    if hdf5 == "candidate_only":
        shutil.rmtree(recipe)
    if hdf5 == "changed":
        (recipe / "package.py").write_text("class Hdf5:\n    pass\n")
    (old / RECIPES / "miniforge3/package.py").write_text("# previous installer")
    record(old)
    before = GATE["snapshot"](old / "package-repos")
    result = run(pair)
    assert len(result["carried"]) == (2 if hdf5 == "changed" else 1)
    assert (new / RECIPES / "netlib_lapack/site.patch").read_text() == "original site patch"
    source = TEMPLATES if hdf5 == "candidate_only" else old
    assert (new / RECIPES / "hdf5/package.py").read_bytes() == (source / RECIPES / "hdf5/package.py").read_bytes()
    assert GATE["snapshot"](old / "package-repos") == before
    assert GATE["check"](new / "package-repos") == []
    assert (new / RECIPES / "miniforge3/package.py").read_bytes() == (TEMPLATES / RECIPES / "miniforge3/package.py").read_bytes()
    (new / "environments/cce/common/spack.lock").write_text("{}")
    assert run(pair, "again")["carried"] == []


@pytest.mark.parametrize("danger", ["other", "tamper", "lock", "candidate", "symlink", "miniforge"])
def test_no_partial_admission(pair, danger):
    old, new = pair
    if danger == "other":
        (old / RECIPES / "cmake/package.py").write_text("# other change")
        record(old)
    if danger == "tamper":
        (old / RECIPES / "netlib_lapack/site.patch").write_text("unrecorded")
    if danger == "lock":
        (new / "environments/cce/common/spack.lock").touch()
    if danger == "candidate":
        (new / RECIPES / "hdf5/package.py").write_text("# local edit")
        record(new)
    if danger == "symlink":
        (old / RECIPES / "netlib_lapack/link").symlink_to("site.patch")
    if danger == "miniforge":
        (new / RECIPES / "miniforge3/package.py").write_text("# local edit")
        record(new)
    original = GATE["snapshot"](new / "package-repos")
    with pytest.raises(ValueError):
        run(pair)
    assert GATE["snapshot"](new / "package-repos") == original
    assert not (new / ".cse-overlay").exists()


@pytest.mark.parametrize("approve", [False, True])
def test_legacy_needs_local_review_without_editing_old_inventory(pair, monkeypatch, approve):
    old, new = pair
    inventory = old / "package-repos/overlay-inventory.json"
    inventory.unlink()
    builtin = new.parent / "builtin"
    src = builtin / "packages/netlib_lapack"
    src.mkdir(parents=True)
    (src / "package.py").write_text("# builtin")
    monkeypatch.setenv("CSE_BUILTIN_REPO_PATH", str(builtin))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "ADMIT " + prompt.split("ADMIT ")[1].split()[0]
                        if approve else "")
    if approve:
        assert run(pair)["legacy_admission_sha256"]
        assert (new / RECIPES / "netlib_lapack/site.patch").is_file()
    else:
        with pytest.raises(ValueError, match="cancelled"):
            run(pair)
        assert not (new / RECIPES / "netlib_lapack").exists()
    assert not inventory.exists()
    assert "original site patch" in (new.parent / "first/local-recipe-review.diff").read_text()


def test_only_exact_cmake_upgrade_is_admitted(pair):
    old, new = pair
    path = RECIPES / "cmake/package.py"
    (old / path).write_bytes((new / path).read_bytes().split(b"\n    def bootstrap_args")[0])
    record(old)
    proof = run(pair)
    assert "cse_trials/packages/cmake" in proof["overlays"]["changed"]
    assert (new / path).read_bytes() == (TEMPLATES / path).read_bytes()
