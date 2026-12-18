"""Raider Trial 002 provider, identity and hardening checks without live modules."""
import json
from pathlib import Path
import runpy
import subprocess

import pytest
import yaml

HERE = Path(__file__).resolve().parents[3] / "systems/raider"
R = runpy.run_path(str(HERE / "solve.py"))


def setup_case(tmp_path):
    ws, cat = tmp_path / "old", tmp_path / "new"
    cat.mkdir()
    (ws / "catalog").mkdir(parents=True)
    scopes, profile, hashes = [], [], {}
    for family, version in R["FAMILIES"].items():
        prefix = tmp_path / family
        prefix.mkdir()
        dirs = {}
        for language in sorted(R["LANGS"]):
            exe = prefix / language
            exe.write_text("#!/bin/sh\necho " + (version if family == "gcc" else "AMD clang AOCC_" + version + "-Build") + "\n")
            exe.chmod(0o700)
            dirs[language] = str(exe)
        modules = ["amd/aocc/4.1.0"] if family == "aocc" else []
        scopes.append(dict(kind="compiler", name=family, version=version, path=family))
        profile.append(dict(name=family, version=version, prefix=str(prefix), modules=modules))
        ext = dict(spec=family+"@"+version, prefix=str(prefix), modules=modules,
                   extra_attributes=dict(compilers=dirs))
        (cat / family).mkdir()
        (cat / family / "packages.yaml").write_text(yaml.safe_dump(
            dict(packages={family:dict(externals=[ext])})))
        nodes = dict(seed=dict(name=family, version=version, external=dict(path=str(prefix), modules=modules)),
                     producer=dict(name="gcc" if family == "gcc" else "zlib", version="12.5.0",
                                   dependencies=[dict(hash="seed", parameters=dict(virtuals=["c", "cxx"]))]),
                     mf=dict(name="miniforge3", version="26.9.4-1"),
                     mpi=dict(name="openmpi", version="4.1.8"))
        for lane in R["LANES"]:
            key = family + "/" + lane
            lock = ws / "environments" / key / "spack.lock"
            lock.parent.mkdir(parents=True)
            lock.write_text(json.dumps(dict(roots=[dict(hash="producer")], concrete_specs=nodes)))
            hashes[key] = R["sha"](lock)
    data = dict(compiler_providers=profile, system=dict(name="raider"), node_types=dict(cpu_compute={}))
    facts = dict(node_types=dict(login=dict(role="build_host",cpu=dict(preferred="x86_64_v3"))))
    (cat / "manifest.yaml").write_text(yaml.safe_dump(dict(scopes=scopes, profile_facts=facts)))
    (cat / "profile.yaml").write_text(yaml.safe_dump(data))
    profile[0]["modules"] = None
    profile[1]["languages"] = ["c", "fortran", "c++"]
    (ws / "catalog/profile.yaml").write_text(yaml.safe_dump(data))
    base = dict(snapshot=str(ws/"catalog"), workspace=str(ws), prior_seeds=["gcc@12.2.1"],
                locks=hashes, missing=[], incomplete=[], overlays=dict(changed=[], retained_only=[]))
    receipt = dict(trial=R["TRIAL"], release=R["RELEASE"], catalog=str(cat), baseline=base,
                   catalog_digest=R["digest"](cat), mpi_gaps=0, spack="pin-checked")
    return receipt, ws, cat


def test_provider_checks_and_restart(tmp_path):
    record, ws, cat = setup_case(tmp_path)
    for _ in range(2):
        R["preflight"](tmp_path, record, ws, cat)
    offers = json.loads((tmp_path / "providers.json").read_text())
    for family in R["FAMILIES"]:
        R["check_drivers"](offers[family], family)
        for lane in R["LANES"]:
            R["check_lock"](ws, family, lane, offers[family])
    Path(offers["gcc"]["drivers"]["c"]).write_text("#!/bin/sh\necho 12.3\n")
    with pytest.raises(ValueError, match="driver version"):
        R["check_drivers"](offers["gcc"], "gcc")


@pytest.mark.parametrize("cause", ["changed_seed", "missing", "changed_lock", "unreviewed", "changed_catalog"])
def test_preflight_holds(tmp_path, cause):
    record, ws, cat = setup_case(tmp_path)
    if cause == "changed_seed":
        record["baseline"]["prior_seeds"] = ["gcc@12.3"]
    elif cause == "missing":
        record["baseline"]["missing"] = ["aocc/core"]
    elif cause == "changed_lock":
        (ws / "environments/aocc/core/spack.lock").write_text("{}")
    elif cause == "unreviewed":
        record["baseline"]["overlays"]["changed"].append("site-package")
    else:
        (cat / "profile.yaml").write_text("{}")
    with pytest.raises(ValueError):
        R["preflight"](tmp_path, record, ws, cat)
    assert not (tmp_path / "providers.json").exists()


def test_rejects_wrong_prefix_and_site_mpi(tmp_path):
    record, ws, cat = setup_case(tmp_path)
    selected = R["resolved_provider"](cat, "aocc", "4.1.0")
    with pytest.raises(ValueError, match="prefix differs"):
        R["check_lock"](ws, "aocc", "core", dict(selected, prefix="/elsewhere"))
    path = ws / "environments/aocc/mpi-openmpi/spack.lock"
    lock = json.loads(path.read_text())
    lock["concrete_specs"]["mpi"]["external"] = dict(path="/site")
    path.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="built Open MPI"):
        R["check_lock"](ws, "aocc", "mpi-openmpi", selected)


def test_explicit_producer_and_no_build(tmp_path):
    record, _, _ = setup_case(tmp_path)
    hashes = {"environments/" + k + "/spack.lock": v for k, v in record["baseline"]["locks"].items()}
    values = dict(build=dict(hardening=dict(scope="closure", reference_lock_sha256=hashes)),
                  shared=dict(compiler=dict(version="12.5.0",build_with=dict(version="12.2.1"))))
    raw, dest = tmp_path / "raw", tmp_path / "values"
    raw.write_text(yaml.safe_dump(values))
    R["bind_values"](raw, dest, record["baseline"])
    flags = R["read"](dest)["build"]["hardening"]["seed_recovery"]["producer_flags"]
    assert "cxxflags=" in flags and "-Wl,-z,relro" in flags and "-D_FORTIFY_SOURCE=2" in flags
    script = HERE / "solve.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)
    commands = [line.split()[2] for line in script.read_text().splitlines() if line.startswith("./cse-build ")]
    assert commands == ["overlay","status","concretize","concretize","verify"]


def test_exact_cmake_transition_only(tmp_path):
    record, ws, cat = setup_case(tmp_path)
    path = Path("package-repos/spack_repo/cse_trials/packages/cmake/package.py")
    (ws / path).parent.mkdir(parents=True)
    (ws / path).write_bytes((R["PILOT"] / "templates" / path).read_bytes().split(b"\n    def bootstrap_args")[0])
    record["baseline"]["overlays"]["changed"].append("cse_trials/packages/cmake")
    R["preflight"](tmp_path, record, ws, cat)
    (ws / path).with_name("site.patch").write_text("extra")
    with pytest.raises(ValueError, match="overlay differences"):
        R["preflight"](tmp_path, record, ws, cat)
