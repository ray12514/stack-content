import copy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]
R = runpy.run_path(str(ROOT / "systems/raider/prepare-catalog.py"))


def profile():
    return dict(system=dict(name="raider"), node_types={"cpu_compute": dict(role="runtime")},
                compiler_providers=[dict(name="gcc", version="11.4.0", prefix="/usr"),
                                    dict(name="aocc", version="4.1.0", prefix="/opt/aocc", modules=["amd/aocc/4.1.0"])])


def test_legacy_partial_without_modules(tmp_path):
    old = tmp_path / "old"
    catalog = old / "catalog"
    catalog.mkdir(parents=True)
    (catalog / "profile.yaml").write_text(yaml.safe_dump(profile()))
    lock = old / "environments/gcc/core/spack.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text(json.dumps(dict(roots=[dict(hash="cc")], concrete_specs={
        "cc": dict(name="gcc", version="12.5.0", dependencies=[dict(hash="seed")]),
        "seed": dict(name="gcc", version="11.4.0", external=dict(path="/usr")),
        "forge": dict(name="miniforge3", version="old")})))
    snapshot = R["digest"](old)
    base = R["inventory"](old, catalog)
    assert len(base["missing"]) == 7 and not base["historical_digest"]
    assert base["miniforge"] == ["old"] and base["prior_seeds"] == ["gcc@11.4.0"]
    assert not base["launcher"] and R["digest"](old) == snapshot
    receipt = tmp_path / "receipt.json"
    R["write"](receipt, base)
    assert json.loads(receipt.read_bytes()) == base
    with pytest.raises(FileExistsError):
        R["write"](receipt, {})


def test_digest_and_profile_guard(tmp_path):
    cat = tmp_path / "catalog"
    cat.mkdir()
    p = cat / "profile.yaml"
    p.write_text(yaml.safe_dump(profile()))
    expected = "sha256:" + hashlib.sha256(b"profile.yaml\0" + p.read_bytes() + b"\0").hexdigest()
    (tmp_path / "workspace-manifest.yaml").write_text(yaml.safe_dump(dict(input_digests=dict(catalog=expected))))
    assert R["inventory"](tmp_path, cat)["historical_digest"]
    p.write_text(p.read_text()+"\n")
    with pytest.raises(ValueError, match="digest mismatch"):
        R["inventory"](tmp_path, cat)


def test_compiler_selection_is_not_an_upgrade():
    old = profile()
    fresh = copy.deepcopy(old)
    prior = {"prior_seeds": ["gcc@11.4.0"]}
    fresh["compiler_providers"].append(dict(name="gcc", version="12.3", prefix="/other"))
    state = R["compiler_review"](old, fresh, prior)
    assert state["retained_seed"] == "gcc@11.4.0" and state["aocc"] == "match"
    fresh["compiler_providers"][0]["prefix"] = "/other"
    fresh["compiler_providers"][1]["modules"] = ["another"]
    state = R["compiler_review"](old, fresh, prior)
    assert state["retained_seed"] == state["aocc"] == "review"


@pytest.mark.parametrize("drift", [True, False])
def test_no_node_probes(tmp_path, monkeypatch, drift):
    calls = []
    old = profile()
    def invoke(args, check):
        calls.append(args[1])
        if args[1] == "merge":
            live = copy.deepcopy(old)
            if drift:
                live["node_types"] = {}
            Path(args[-1]).write_text(yaml.safe_dump(live))
    monkeypatch.setattr(subprocess, "run", invoke)
    if drift:
        with pytest.raises(ValueError, match="node records changed"):
            R["collect"]("inspector", old, tmp_path)
    else:
        R["collect"]("inspector", old, tmp_path)
    assert calls == ["probe-system", "merge", "verify"]


def test_runner_parses():
    subprocess.run(["bash", "-n", str(ROOT / "systems/raider/start.sh")], check=True)
