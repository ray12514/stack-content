"""Exercise the team handoff with real offline Git, synthetic locks and fetch receipts."""
import grp
import json
import os
import runpy
import subprocess
import re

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
    root = tmp_path.resolve() / "restricted"
    monkeypatch.setenv("CSE_RESTRICTED_ROOT", str(root))
    monkeypatch.setenv("CSE_TOOLS_ROOT", str(tools))
    monkeypatch.setenv("HOME", str(tmp_path / "personal"))
    api = API["recipe_api"]()
    pin = git(source, "rev-parse", "HEAD")
    for key, value in (("PIN", pin), ("ORIGIN", ORIGIN)):
        monkeypatch.setitem(api["prepare"].__globals__, key, value)
    monkeypatch.setitem(migrate.__globals__, "recipe_api", lambda: api)
    parent = root / "workspaces" / site / "initial-conversion-trials"
    if site == "blueback":
        parent = parent / "seed-recovery"
    parent.mkdir(parents=True)
    ws, evidence, script = legacy(parent, site)
    repo = ws / api["CONFIG"]
    example = yaml.safe_load((PILOT / "site-values.example.yaml").read_text())
    seed = example["package_repo"]
    initial = re.sub(r"# CSE versioned recipes v2.*?# End CSE versioned recipes v2\n", "", script.read_text(), flags=re.S)
    script.write_text(initial.replace(seed["local_checkout"], str(source.resolve()))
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
    return ws, evidence, script, repo, source, root / "recipes/spack-packages" / pin


@pytest.mark.parametrize("trial", ["blueback", "raider", "fran", "wheat"], indirect=True)
def test_relocate_and_resume(trial, recipes):
    ws, evidence, script, repo, source, dest = trial
    _, state, run, values = recipes
    (source / ".git/private").write_text("must stay private")
    before = {p: digest(p) for p in ws.glob("environments/*/*/spack.*")}
    original = script.read_bytes(), repo.read_bytes()
    cache = str(dest.parents[2] / "cache/source")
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
    if reason in ("linked", "existing"):
        dest.parent.mkdir(parents=True)
        for d in (dest.parent.parent, dest.parent):
            d.chmod(0o750)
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


def receiver(script, dest, source):
    # Force Git's foreign-owner code path even on a single-user test host.
    env = dict(os.environ, GIT_TEST_ASSUME_DIFFERENT_OWNER="1", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="test.keep",
               GIT_CONFIG_VALUE_0="retained", CSE_WORKSPACE_ROOT=str(script.parent), other=str(source))
    fail = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], env=env, capture_output=True)
    assert fail.returncode and b"dubious ownership" in fail.stderr
    text = script.read_text()
    block = text[text.index("readonly CSE_BUILTIN_REPO_PATH="):text.index('source "$SPACK_ROOT/share/spack/setup-env.sh"')]
    return subprocess.run(["bash", "-eu", "-c", '''
fail() { echo "$*" >&2; exit 2; }
CSE_RECORDED_GROUP=$(id -gn)
''' + block + '''
[[ $(git config test.keep) == retained ]]
[[ $(git -C "$CSE_BUILTIN_REPO_CHECKOUT" config --get-all safe.directory) == "$CSE_BUILTIN_REPO_CHECKOUT" ]]
if git -C "$other" rev-parse HEAD >/dev/null 2>&1; then exit 7; fi
'''], capture_output=True, text=True, env=env)


@pytest.mark.parametrize("trial", ["fran", "blueback", "raider", "wheat"], indirect=True)
def test_upgrade_from_tools_and_foreign_owner(trial):
    ws, evidence, script, repo, source, dest = trial
    control = API["CONTROL"]
    api = migrate.__globals__["recipe_api"]()
    old = script.read_text()
    tools = api["legacy_target"](old)
    api["publish"](source.resolve(), tools, os.getegid(), True)
    stages = []
    for path, raw in [(script, api["relocate"](old).encode()),
                      (repo, api["config_bytes"](repo.read_bytes(), source.resolve(), tools))]:
        stage = evidence / path.name
        stage.write_bytes(raw)
        stage.chmod(path.stat().st_mode & 0o777)
        stages.append((path.relative_to(ws), stage))
    guards = control["_input_guards"](ws, recipe_config=[
        control["_fingerprint"](p) for p in (repo, stages[1][1])])
    control["_apply_transaction"](ws, stages,
        control["_workspace_identity"](yaml.safe_load((ws / "workspace-manifest.yaml").read_bytes())),
        "recipe-location", path_policy="recipe-location", guards=guards)
    assert "# CSE versioned recipes v2" not in script.read_text()
    cache = str(dest.parents[2] / "cache/source")
    lane = "gcc/core"
    BUILD["fetch_receipt"](ws, lane, "begin", cache)
    (ws / ".cse-source-fetch" / lane / "fetch.log").write_text("OK")
    BUILD["fetch_receipt"](ws, lane, "complete", cache)
    source.rename(source.with_name("unavailable"))
    for _ in range(2):
        migrate(ws, evidence, True, foundation=True)
        migrate(ws, evidence, True, share_recipes=True)
    assert str(tools) not in script.read_text() and str(dest) in script.read_text()
    assert yaml.safe_load(repo.read_bytes())["repos"]["builtin"]["destination"] == str(dest)
    result = receiver(script, dest, tools)
    assert result.returncode == 0, result.stderr
    (dest / ".git/config").chmod(0o660)
    assert receiver(script, dest, tools).returncode != 0


def test_git_pack_modes_and_private_cleanup(tmp_path, monkeypatch):
    api = API["recipe_api"]()
    gid = os.getegid()
    with pytest.raises(RuntimeError, match="original failure"):
        with api["_staging"](tmp_path, gid) as stage:
            assert stage.stat().st_gid == gid and not stage.stat().st_mode & 0o077
            pack = stage / ".git/objects/pack"
            pack.mkdir(parents=True)
            rev = pack / "pack-test.rev"
            rev.write_bytes(b"test")
            rev.chmod(0o440)
            chmod = type(rev).chmod

            def deny_redundant_chmod(path, mode, **kwargs):
                if path == rev:
                    raise PermissionError(13, "permission denied", str(path))
                return chmod(path, mode, **kwargs)

            monkeypatch.setattr(type(rev), "chmod", deny_redundant_chmod)
            api["access"](stage, gid, seal=True)
            api["access"](stage, gid)
            raise RuntimeError("original failure")
    assert not stage.parent.exists()


def test_original_error_wins_over_rev_cleanup(tmp_path, monkeypatch, capsys):
    api = API["recipe_api"]()

    def cleanup_error(private):
        raise PermissionError(13, "permission denied", str(private / "checkout/.git/objects/pack/pack-x.rev"))

    monkeypatch.setitem(api["_discard_private"].__globals__, "_discard_private", cleanup_error)
    with pytest.raises(ValueError, match="original stage failure"):
        with api["_staging"](tmp_path, os.getegid()):
            raise ValueError("original stage failure")
    assert "Secondary recipe cleanup failure" in capsys.readouterr().out


def test_readonly_pack_group_change_is_staged(tmp_path, monkeypatch):
    api = API["recipe_api"]()
    path = tmp_path / "pack-test.rev"
    path.write_bytes(b"test")
    path.chmod(0o440)
    seen = []

    def chown(target, uid, gid):
        assert target == path and uid == -1
        assert target.stat().st_mode & 0o200
        seen.append(gid)

    monkeypatch.setattr(os, "chown", chown)
    other = path.stat().st_gid + 1
    api["_set_staged_access"](path, path.stat(), other, 0o440)
    assert seen == [other] and path.stat().st_mode & 0o777 == 0o440


def test_stage_error_does_not_change_active_inputs(trial, monkeypatch):
    ws, evidence, script, repo, source, dest = trial
    api = migrate.__globals__["recipe_api"]()
    before = {p: digest(p) for p in [repo, script, *ws.glob("environments/*/*/spack.lock")]}
    original = api["_set_staged_access"]

    def deny(path, info, gid, mode):
        if path.name == "config" and path.parent.name == ".git":
            raise PermissionError(13, "permission denied", str(path))
        original(path, info, gid, mode)

    with monkeypatch.context() as patch:
        patch.setitem(original.__globals__, "_set_staged_access", deny)
        with pytest.raises(ValueError, match="seal and check staged checkout"):
            migrate(ws, evidence, True, share_recipes=True)
    assert not dest.exists() and not list(dest.parent.glob(".recipe-*"))
    assert all(digest(path) == sha for path, sha in before.items())
    migrate(ws, evidence, True, share_recipes=True)
    assert git(dest, "rev-parse", "HEAD") == git(source, "rev-parse", "HEAD")
    assert not list((dest / ".git/objects/pack").glob("*.rev"))


def test_packed_checkout_does_not_need_reverse_index(recipes, monkeypatch):
    source, _, run, _ = recipes
    # Exceed Git's small-fetch threshold so this exercises real packfiles.
    for index in range(130):
        (source / f"file-{index}").write_text(str(index))
    git(source, "add", ".")
    git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "-qm", "packed fixture")
    pin = git(source, "rev-parse", "HEAD")
    api = API["recipe_api"]()
    monkeypatch.setitem(api["publish"].__globals__, "PIN", pin)
    monkeypatch.setitem(api["publish"].__globals__, "ORIGIN", ORIGIN)
    dest = run.resolve() / pin
    api["publish"](source.resolve(), dest, os.getegid(), True)
    pack = dest / ".git/objects/pack"
    assert list(pack.glob("*.pack")) and list(pack.glob("*.idx"))
    assert not list(pack.glob("*.rev"))
    api["access"](dest, os.getegid())
    assert git(dest, "rev-parse", "HEAD") == pin
