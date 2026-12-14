import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

import pytest
import yaml


PILOT = Path(__file__).resolve().parents[1]
BLUEBACK = PILOT.parents[1] / "systems/blueback"
spec = importlib.util.spec_from_file_location("restart", BLUEBACK / "check-restart.py")
restart = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restart)


def test_copy_blocks_parse():
    blocks = re.findall(r"```bash\n(.*?)```", (BLUEBACK / "MONDAY.md").read_text(), re.S)
    assert len(blocks) >= 10
    for block in blocks:
        subprocess.run(["bash", "-n"], input=block, text=True, check=True)


def setup_pair(tmp_path, monkeypatch):
    old = tmp_path / "previous"
    new = tmp_path / "candidate"
    values = restart.read(PILOT / "site-values.example.yaml")
    values.update(release=old.name, system={"name": "blueback"})
    values["platform"]["compiler"].update(name="cce", public_name="init-CCE")
    for key in ("shared", "platform"):
        values[key]["mpi"].update(name="cray-mpich", source="external")
    for root in (old, new):
        (root / "catalog").mkdir(parents=True)
        (root / "catalog/manifest.yaml").write_text("system: {name: blueback}")
        for compiler in ("gcc", "cce"):
            for lane in ("core", "common", "serial", "mpi-cray-mpich"):
                d = root / "environments" / compiler / lane
                d.mkdir(parents=True)
                node = {"name": "miniforge3", "version": "26.9.4-1"}
                (d / "spack.lock").write_text(json.dumps({
                    "concrete_specs": {"sample": node}, "roots": [{"hash": "sample"}]}))
    candidate = copy.deepcopy(values)
    candidate["release"] = new.name
    candidate["build"]["hardening"] = dict(
        scope="closure", reference_workspace=str(old),
        reference_lock_sha256=restart.locks(old, values),
        closure_packages={"gcc": {"x": []}, "cce": {"x": []}})
    for k in ("install_tree", "views_root", "modules_root"):
        candidate["paths"][k] = str(new / k)
    for root, data in ((old, values), (new, candidate)):
        path = root / "values.yaml"
        path.write_text(yaml.safe_dump(data))
        (root / "workspace-manifest.yaml").write_text(yaml.safe_dump(dict(
            catalog={"system": "blueback"}, values=str(path),
            input_digests=dict(catalog=restart.digest(root / "catalog"),
                               values="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()))))
    for k, v in dict(BASELINE_WORKSPACE=old, BASELINE_VALUES=old / "values.yaml",
                     CATALOG=old / "catalog", BUILD_WORKSPACE=new,
                     TRIAL_RELEASE=new.name, BUILD_VALUES=new / "values.yaml").items():
        monkeypatch.setenv(k, str(v))
    return old, new, candidate


def test_all_steps(tmp_path, monkeypatch, capsys):
    setup_pair(tmp_path, monkeypatch)
    for action in ("inspect", "selections", "compare", "finish"):
        monkeypatch.setattr("sys.argv", ["check", action])
        restart.main()
        output = capsys.readouterr().out
        if action == "selections":
            assert "export CSE_PLATFORM_COMPILER_PUBLIC_NAME=init-CCE" in output
            subprocess.run(["bash", "-n"], input=output, text=True, check=True)
        if action == "finish":
            assert "8/8" in output


@pytest.mark.parametrize("change", ["catalog", "provider", "lock", "scope", "miniforge", "overlap"])
def test_rejects_drift(tmp_path, monkeypatch, change):
    old, new, values = setup_pair(tmp_path, monkeypatch)
    if change == "catalog":
        (old / "catalog/manifest.yaml").write_text("changed")
    elif change == "lock":
        (old / "environments/gcc/core/spack.lock").unlink()
    elif change == "miniforge":
        path = new / "environments/cce/core/spack.lock"
        path.write_text(path.read_text().replace("26.9.4-1", "26.1.1-3"))
    else:
        if change == "provider":
            values["shared"]["mpi"]["version"] = "unreviewed"
        elif change == "scope":
            values["build"]["hardening"]["scope"] = "roots-only"
        else:
            values["paths"]["install_tree"] = restart.read(old / "values.yaml")["paths"]["install_tree"]
        (new / "values.yaml").write_text(yaml.safe_dump(values))
    monkeypatch.setattr("sys.argv", ["check", "finish"])
    with pytest.raises((ValueError, FileNotFoundError)):
        restart.main()


def legacy_pair(tmp_path, monkeypatch):
    import shutil
    old, new, _ = setup_pair(tmp_path, monkeypatch)
    manifest = old / "workspace-manifest.yaml"
    data = restart.read(manifest)
    del data["input_digests"]
    data.update(schema_version=1, kind="initialized-workspace",
                blueprint="cse-initial-conversion-trials")
    source = tmp_path / "original"
    data["catalog"].update(release="cat-001", workspace_root="catalog", source_root=str(source))
    manifest.write_text(yaml.safe_dump(data))
    (old / "catalog/manifest.yaml").write_text("system: {name: blueback}\nrelease: cat-001\n")
    (old / "catalog/profile.yaml").write_text("system: {name: blueback}\n")
    shutil.copytree(old / "catalog", source)
    shutil.copytree(source, new / "catalog", dirs_exist_ok=True)
    candidate = new / "workspace-manifest.yaml"
    updated = restart.read(candidate)
    updated["input_digests"]["catalog"] = restart.digest(source)
    candidate.write_text(yaml.safe_dump(updated))
    session = tmp_path / "session"
    saved = session / "blueback-update.test/recorded-build-values.yaml"
    saved.parent.mkdir(parents=True)
    shutil.copyfile(old / "values.yaml", saved)
    for k, v in dict(BB_RUN=tmp_path, BUILD_EVIDENCE=tmp_path / "evidence",
                     CSE_OPERATOR_SESSION_ROOT=session, TRIAL_RELEASE=old.name,
                     CATALOG_RELEASE="cat-001", BUILD_WORKSPACE=old).items():
        monkeypatch.setenv(k, str(v))
    for k in ("BB_VERIFIED_CATALOG", "BB_VERIFIED_VALUES"):
        monkeypatch.delenv(k, raising=False)
    return old, new, saved


def test_legacy_review_separate_and_rechecked(tmp_path, monkeypatch):
    import io
    old, new, saved = legacy_pair(tmp_path, monkeypatch)
    args = old, old / "catalog", old / "values.yaml"
    before = (old / "workspace-manifest.yaml").read_bytes()
    with pytest.raises(ValueError, match="LEGACY"):
        restart.baseline(*args)
    monkeypatch.setattr(restart, "open", lambda *a, **kw: io.StringIO("REVIEWED\n"), raising=False)
    restart.review_legacy(*args)
    assert before == (old / "workspace-manifest.yaml").read_bytes()
    assert restart.baseline(*args)[2] == saved
    monkeypatch.setenv("BUILD_WORKSPACE", str(new))
    monkeypatch.setenv("TRIAL_RELEASE", new.name)
    monkeypatch.setattr("sys.argv", ["check", "finish"])
    restart.main()
    lock = old / "environments/gcc/core/spack.lock"
    lock.write_text(lock.read_text() + "\n")
    with pytest.raises(ValueError, match="locks changed"):
        restart.baseline(*args)


@pytest.mark.parametrize("issue", ["catalog", "values", "missing", "decline", "malformed", "wrong-pin"])
def test_no_legacy_bypass(tmp_path, monkeypatch, issue):
    import io
    old, _, saved = legacy_pair(tmp_path, monkeypatch)
    monkeypatch.setattr(restart, "open", lambda *a, **kw: io.StringIO("\n"), raising=False)
    if issue == "catalog":
        (old / "catalog/profile.yaml").write_text("changed")
    elif issue == "values":
        saved.write_text("changed")
    elif issue == "missing":
        saved.unlink()
    elif issue in ("malformed", "wrong-pin"):
        manifest = old / "workspace-manifest.yaml"
        data = restart.read(manifest)
        data["input_digests"] = None if issue == "malformed" else dict(catalog="bad", values="bad")
        manifest.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError) as exc:
        restart.review_legacy(old, old / "catalog", old / "values.yaml")
    assert ("cancelled" in str(exc.value)) == (issue == "decline")
    assert not restart.legacy_record().exists()


def use_tag_only(path):
    values = restart.read(path)
    for key in ("commit", "local_checkout", "local_path"):
        values["package_repo"].pop(key)
    path.write_text(yaml.safe_dump(values))


def test_tag_only_end_to_end(tmp_path, monkeypatch, capsys):
    import io
    old, new, saved = legacy_pair(tmp_path, monkeypatch)
    for p in (old / "values.yaml", saved):
        use_tag_only(p)
    original = saved.read_bytes()
    monkeypatch.setattr(restart, "open", lambda *a, **kw: io.StringIO("REVIEWED\n"), raising=False)
    for action in ("review-legacy", "inspect", "selections", "compare", "finish"):
        if action == "compare":
            monkeypatch.setenv("BUILD_WORKSPACE", str(new))
            monkeypatch.setenv("TRIAL_RELEASE", new.name)
        monkeypatch.setattr("sys.argv", ["check", action])
        restart.main()
        out = capsys.readouterr().out
        if action == "selections":
            subprocess.run(["bash", "-n"], input=out, text=True, check=True)
            assert all(line.startswith("export ") for line in out.splitlines())
        else:
            assert "RECIPE TAG ONLY" in out
    assert json.loads(restart.legacy_record().read_text())["retained_recipe"]["package_repo.commit"] is None
    assert saved.read_bytes() == original


@pytest.mark.parametrize("bad", ["git", "tag", "empty", "wrong", "spack", "candidate",
                                 "candidate-tag", "candidate-wrong", "pinned", "closure"])
def test_tag_only_cannot_bypass_pins(tmp_path, monkeypatch, bad):
    old, _, candidate = setup_pair(tmp_path, monkeypatch)
    path = old / "values.yaml"
    use_tag_only(path)
    values = restart.read(path)
    repo = values["package_repo"]
    if bad in ("git", "tag"):
        repo[bad] = "unexpected"
    elif bad == "spack":
        del values["spack"]["commit"]
    elif bad == "candidate":
        del candidate["package_repo"]["commit"]
    elif bad in ("candidate-tag", "candidate-wrong"):
        candidate["package_repo"]["tag" if bad == "candidate-tag" else "commit"] = "wrong"
    elif bad == "pinned":
        repo["local_path"] = "/recorded"
    elif bad == "closure":
        values["build"]["hardening"]["scope"] = "closure"
    else:
        repo["commit"] = "" if bad == "empty" else "f" * 40
    with pytest.raises(ValueError, match="package_repo|spack.commit"):
        restart.compare(values, candidate, old, restart.locks(old, values))
