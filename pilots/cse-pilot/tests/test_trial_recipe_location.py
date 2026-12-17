"""Exercise the team handoff with real offline Git, synthetic locks and fetch receipts."""
import grp
import json
import os
import runpy

import pytest
import yaml

from test_blueback_recipes import recipes, git, refresh, ORIGIN
from test_foundation_views import legacy
from test_trial_contexts import API, PILOT, digest, migrate

BUILD = runpy.run_path(str(PILOT / "templates/scripts/workspace-build.py"))


@pytest.fixture
def trial(tmp_path, monkeypatch, recipes, request):
    site = getattr(request, "param", "fran")
    source, state, run, values = recipes
    tools = tmp_path.resolve() / "shared"
    tools.mkdir()
    group = grp.getgrgid(os.getegid()).gr_name
    monkeypatch.setenv("CSE_GROUP", group)
    monkeypatch.setenv("CSE_RESTRICTED_ROOT", str(tmp_path.resolve()))
    monkeypatch.setenv("CSE_TOOLS_ROOT", str(tools))
    monkeypatch.setenv("HOME", str(tmp_path / "personal"))
    api = API["recipe_api"]()
    pin = git(source, "rev-parse", "HEAD")
    for key, value in (("PIN", pin), ("ORIGIN", ORIGIN)):
        monkeypatch.setitem(api["prepare"].__globals__, key, value)
    monkeypatch.setitem(migrate.__globals__, "recipe_api", lambda: api)
    parent = tmp_path / "seed-recovery" if site == "blueback" else tmp_path
    parent.mkdir(exist_ok=True)
    ws, evidence, script = legacy(parent, site)
    repo = ws / api["CONFIG"]
    example = yaml.safe_load((PILOT / "site-values.example.yaml").read_text())
    seed = example["package_repo"]
    script.write_text(script.read_text().replace(seed["local_checkout"], str(source.resolve()))
                      .replace(seed["git"], ORIGIN).replace(seed["commit"], pin)
                      .replace("/shared/cse/tools", str(tools))
                      .replace('CSE_RECORDED_GROUP="cse"', "CSE_RECORDED_GROUP=" + group))
    repo.write_text("repos:\n  cse_trials: ../../package-repos/spack_repo/cse_trials\n"
                    f"  builtin:\n    git: {ORIGIN}\n    commit: {pin}\n    destination: {source.resolve()}\n")
    repo.chmod(0o660)
    proof = evidence / "render-verification.json"
    history = evidence / "provenance.json"
    rendered = json.loads(proof.read_bytes())
    rendered["rendered_files"].update({"cse-build": digest(script), str(api["CONFIG"]): digest(repo)})
    proof.write_text(json.dumps(rendered))
    history.write_text(json.dumps(dict(json.loads(history.read_bytes()), render_verification_sha256=digest(proof))))
    if site == "blueback":
        proof.unlink()
        seed = tmp_path / "bootstrap.json"
        seed.write_text("{}")
        path = tmp_path / "values.yaml"
        path.write_text(yaml.safe_dump(dict(
            package_repo=dict(local_checkout=str(source.resolve()), local_path=str(source.resolve() / api["BUILTIN"]),
                              git=ORIGIN, commit=pin),
            permissions=dict(group=group), spack=dict(shared_root=str(tools / "spack/1.2.2")))))
        monkeypatch.setenv("BUILD_VALUES", str(path))
        manifest = ws / "workspace-manifest.yaml"
        manifest.write_text(yaml.safe_dump(dict(yaml.safe_load(manifest.read_bytes()),
                            input_digests=dict(values="sha256:" + digest(path)))))
        history.write_text(json.dumps(dict(json.loads(history.read_bytes()),
            workspace_manifest_sha256=digest(manifest), workspace=str(ws), bootstrap_record_sha256=digest(seed),
            hardening_scope="closure", recipe_commit=pin)))
    migrate(ws, evidence, True, foundation=True)
    return ws, evidence, script, repo, source, tools / ("spack-packages-" + pin)


@pytest.mark.parametrize("trial", ["blueback", "raider", "fran", "wheat"], indirect=True)
def test_relocate_and_resume(trial, recipes):
    ws, evidence, script, repo, source, dest = trial
    _, state, run, values = recipes
    (source / ".git/private").write_text("must stay private")
    before = {p: digest(p) for p in ws.glob("environments/*/*/spack.*")}
    original = script.read_bytes(), repo.read_bytes()
    cache = str(dest.parent.parent / "cache/source")
    lanes = [str(p.parent.relative_to(ws / "environments")) for p in before if p.name == "spack.lock"]
    for lane in lanes:
        BUILD["fetch_receipt"](ws, lane, "begin", cache)
        (ws / ".cse-source-fetch" / lane / "fetch.log").write_text("OK")
        BUILD["fetch_receipt"](ws, lane, "complete", cache)
    migrate(ws, evidence, share_recipes=True)
    assert not dest.exists() and original == (script.read_bytes(), repo.read_bytes())
    migrate(ws, evidence, True, share_recipes=True)
    assert git(dest, "rev-parse", "HEAD") == git(source, "rev-parse", "HEAD")
    assert not (dest / ".git/private").exists() and (source / ".git/private").exists()
    assert not any(p.stat().st_mode & 0o227 for p in [dest, *dest.rglob("*")])
    assert str(dest) in script.read_text() and str(source.resolve()) not in script.read_text()
    assert yaml.safe_load(repo.read_bytes())["repos"]["builtin"]["destination"] == str(dest)
    for lane in lanes:
        with pytest.raises(BUILD["BuildError"], match="does not match"):
            BUILD["fetch_receipt"](ws, lane, "check", cache)
    values["package_repo"]["local_checkout"] = str(source)
    assert refresh["builtin"](state, values, run) == dest / "repos/spack_repo/builtin"
    extra = ws / "configs/common/unexpected.yaml"
    extra.write_text("{}")
    with pytest.raises(ValueError, match="Additional input drift"):
        migrate(ws, evidence, True, share_recipes=True)
    extra.unlink()
    source.rename(source.with_name("unavailable"))
    migrate(ws, evidence, True, foundation=True)
    migrate(ws, evidence, True, share_recipes=True)
    assert all(digest(p) == sha for p, sha in before.items())
    record, = [r for r in ws.glob(".cse-control-refresh/*/record.json")
               if json.loads(r.read_text())["scope"] == "recipe-location"]
    API["CONTROL"]["restore_control_files"](workspace=ws, record_path=record)
    assert original == (script.read_bytes(), repo.read_bytes())


@pytest.mark.parametrize("reason", ["dirty", "configuration", "linked", "existing", "lock"])
def test_fail_closed(trial, reason):
    ws, evidence, script, repo, source, dest = trial
    if reason == "dirty":
        (source / "unexpected").touch()
    if reason == "configuration":
        repo.write_text(repo.read_text() + "# unexpected\n")
    if reason == "linked":
        dest.symlink_to(source, target_is_directory=True)
    if reason == "existing":
        dest.mkdir()
    if reason == "lock":
        next(ws.glob("environments/*/*/spack.lock")).write_text("changed")
    before = script.read_bytes(), repo.read_bytes()
    with pytest.raises(ValueError):
        migrate(ws, evidence, True, share_recipes=True)
    assert before == (script.read_bytes(), repo.read_bytes())
