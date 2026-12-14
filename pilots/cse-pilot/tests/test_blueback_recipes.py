import json
from pathlib import Path
import runpy
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[3]
refresh = runpy.run_path(str(ROOT / "systems/blueback/refresh-catalog.py"))
ORIGIN = "https://example.invalid/spack-packages.git"


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def clone(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    git(target.parent, "clone", "--quiet", "--local", str(source), str(target))
    git(target, "remote", "set-url", "origin", ORIGIN)
    return target / "repos/spack_repo/builtin"


@pytest.fixture
def recipes(tmp_path, monkeypatch):
    for key in ("CSE_BUILTIN_REPO_PATH", "BB_BUILTIN", "BASELINE_WORKSPACE", "WORK_ROOT",
                "CSE_TOOLS_ROOT", "BB_RUN", "SPACK_USER_CACHE_PATH"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    source = tmp_path / "original"
    builtin = source / "repos/spack_repo/builtin"
    (builtin / "packages").mkdir(parents=True)
    (builtin / "packages/README").write_text("fixture")
    (builtin / "repo.yaml").write_text("repo: {namespace: builtin}")
    (source / "spack-repo-index.yaml").write_text("repo_index: {paths: [repos/spack_repo/builtin]}")
    git(source, "init", "-q")
    git(source, "remote", "add", "origin", ORIGIN)
    git(source, "add", ".")
    git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "fixture")
    monkeypatch.setitem(refresh["base"], "RECIPE_COMMIT", git(source, "rev-parse", "HEAD"))
    monkeypatch.setitem(refresh["base"], "RECIPE_ORIGIN", ORIGIN)
    state = tmp_path / "state"
    state.mkdir()
    run = tmp_path / "run"
    run.mkdir()
    return source, state, run, {"package_repo": {}}


def test_context_duplicates_choose_login_and_pin_on_resume(recipes):
    source, state, run, values = recipes
    clone(source, state / "cache/compute/gcc/package_repos/b")
    expected = clone(source, state / "cache/login/all/package_repos/a")
    assert refresh["builtin"](state, values, run) == expected.resolve()
    record = json.loads((run / "recipe-selection.json").read_text())
    assert len(record["equivalent_checkouts"]) == 2
    assert refresh["builtin"](state, values, run) == expected.resolve()
    (expected / "packages/README").write_text("modified")
    with pytest.raises(ValueError, match="Saved recipe"):
        refresh["builtin"](state, values, run)


def test_empty_and_rejected_are_distinct(recipes, capsys):
    source, state, run, values = recipes
    with pytest.raises(ValueError, match="No local recipe checkout"):
        refresh["builtin"](state, values, run)
    bad = clone(source, state / "cache/login/all/package_repos/a")
    git(bad, "remote", "set-url", "origin", "https://example.invalid/other")
    with pytest.raises(ValueError, match="No candidate passed"):
        refresh["builtin"](state, values, run)
    assert "origin differs" in capsys.readouterr().out
    other = clone(source, state / "cache/login/gcc/package_repos/b")
    assert refresh["builtin"](state, values, run) == other.resolve()


def test_explicit_override_never_falls_back(recipes, monkeypatch):
    source, state, run, values = recipes
    clone(source, state / "cache/login/all/package_repos/a")
    monkeypatch.setenv("BB_BUILTIN", str(source / "missing"))
    with pytest.raises(ValueError, match="BB_BUILTIN did not verify"):
        refresh["builtin"](state, values, run)
    monkeypatch.setenv("BB_BUILTIN", str(source))
    assert refresh["builtin"](state, values, run) == (source / "repos/spack_repo/builtin").resolve()


def test_saved_destination_and_default_cache(recipes, monkeypatch, tmp_path):
    source, state, run, values = recipes
    other = clone(source, tmp_path / ".spack/package_repos/id")
    config = tmp_path / "workspace/configs/common/repos.yaml"
    config.parent.mkdir(parents=True)
    config.write_text(f"repos:\n  builtin:\n    destination: {source}\n")
    monkeypatch.setenv("BASELINE_WORKSPACE", str(tmp_path / "workspace"))
    assert refresh["builtin"](state, values, run) == (source / "repos/spack_repo/builtin").resolve()
    assert str(other.resolve()) in (run / "recipe-selection.json").read_text()


def test_wrong_commit_is_rejected(recipes, monkeypatch):
    source, state, run, values = recipes
    clone(source, state / "cache/login/all/package_repos/a")
    monkeypatch.setitem(refresh["base"], "RECIPE_COMMIT", "0" * 40)
    with pytest.raises(ValueError, match="No candidate passed"):
        refresh["builtin"](state, values, run)
