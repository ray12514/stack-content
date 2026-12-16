import copy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]
R = runpy.run_path(str(ROOT / "systems/fran/prepare-catalog.py"))


def profile():
    return dict(system=dict(name="fran"), node_types={"cpu_compute": dict(role="runtime")},
                compiler_providers=[dict(name="gcc", version="11.4.0", prefix="/usr"),
                                    dict(name="cce", version="20.0.0", prefix="/opt/cce", modules=["amd/cce/20.0.0"])])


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
    assert state["retained_seed"] == "gcc@11.4.0" and state["cce"] == "match"
    fresh["compiler_providers"][0]["prefix"] = "/other"
    fresh["compiler_providers"][1]["modules"] = ["another"]
    state = R["compiler_review"](old, fresh, prior)
    assert state["retained_seed"] == state["cce"] == "review"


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
    subprocess.run(["bash", "-n", str(ROOT / "systems/fran/start.sh")], check=True)


def test_serial_checks_direct_edges_and_variants():
    nodes = {"a": dict(name="hdf5", version="1.10.6", parameters=dict(mpi=False)),
             "b": dict(name="hdf5", version="2.1.0", parameters=dict(mpi=False)),
             "c": dict(name="netcdf-c", version="4.9.2", dependencies=[dict(hash="a")]),
             "d": dict(name="netcdf-c", version="4.10.0", dependencies=[dict(hash="b")])}
    data = dict(roots=[dict(hash=k) for k in nodes], concrete_specs=nodes)
    assert R["serial_review"](data)["status"] == "expected"
    nodes["b"]["parameters"]["mpi"] = True
    assert R["serial_review"](data)["status"] == "review"
    nodes["b"]["parameters"]["mpi"] = False
    nodes["d"]["dependencies"][0]["hash"] = "a"
    assert R["serial_review"](data)["status"] == "review"


def test_platform_baseline_and_distinct_mpich_scopes(tmp_path):
    base = dict(compilers={}, providers={})
    flavors = {}
    live = dict(fabric={}, mpi_providers=[dict(name="cray-mpich", version="9.0.1",
                                               provider_family="platform", flavors=flavors)])

    def external(name, version, prefix):
        return dict(externals=[dict(spec=name + "@" + version, prefix=prefix,
                                    modules=["mpich"] if name == "cray-mpich" else [])], buildable=False)

    common = tmp_path / "common"
    common.mkdir()
    (common / "packages.yaml").write_text(yaml.safe_dump(
        dict(packages={"libfabric": external("libfabric", "1.0", "/fabric")})))
    for family, version, floor in (("gcc", "12.5.0", "12"), ("cce", "20.0.0", "20")):
        lane = family + "/mpi-cray-mpich"
        prefix = "/mpi/" + family
        flavors[family + "@" + floor] = dict(prefix=prefix, modules=["mpich"])
        base["compilers"][lane] = [version]
        base["providers"][lane] = {
            "cray-mpich": [dict(version="9.0.1", prefix=prefix, modules=["mpich"])],
            "cray-pmi": [dict(version="6", prefix="/pmi", modules=[])],
            "libfabric": [dict(version="1.0", prefix="/fabric", modules=[])]}
        directory = tmp_path / family
        directory.mkdir()
        (directory / "packages.yaml").write_text(yaml.safe_dump(dict(packages={
            "cray-mpich": external("cray-mpich", "9.0.1", prefix),
            "cray-pmi": external("cray-pmi", "6", "/pmi")})))
    assert R["provider_review"](live, base, tmp_path) == dict(gcc=[], cce=[])
    flavors["cce@21"] = flavors.pop("cce@20")
    assert R["provider_review"](live, base, tmp_path)["cce"] == ["mpich-flavor"]
    base["providers"][lane]["cray-mpich"][0]["prefix"] = "/mpi/gcc"
    assert "mpich-flavor" in R["provider_review"](live, base, tmp_path)["cce"]


def test_omitted_defaults_are_reverified(tmp_path, monkeypatch):
    old = profile()
    old["node_types"]["cpu_compute"].update(cpu={"alternates": []}, gpu={"cuda_compat_available": False})
    calls = []

    def invoke(args, check):
        calls.append(args[1])
        if args[1] == "merge":
            live = copy.deepcopy(old)
            live["node_types"]["cpu_compute"].update(cpu={}, gpu={})
            Path(args[-1]).write_text(yaml.safe_dump(live))

    monkeypatch.setattr(subprocess, "run", invoke)
    result = R["collect"]("inspector", old, tmp_path)
    assert R["read"](result) == old
    assert calls == ["probe-system", "merge", "verify", "verify"]


def test_serial_unknown_versions_do_not_pass():
    assert R["serial_review"](dict(roots=[], concrete_specs={}))["status"] == "review"
