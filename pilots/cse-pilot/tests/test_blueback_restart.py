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
