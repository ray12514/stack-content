"""Fran Trial 002 provider, identity and hardening checks without live modules."""
import json
from pathlib import Path
import runpy
import subprocess

import pytest
import yaml

HERE = Path(__file__).resolve().parents[3] / "systems/fran"
R = runpy.run_path(str(HERE / "solve.py"))


def setup_case(tmp_path):
    ws, cat = tmp_path / "old", tmp_path / "new"
    cat.mkdir()
    (ws / "catalog").mkdir(parents=True)
    scopes, profile, hashes = [], [], {}
    for family, version in dict(gcc="12.2.1", cce="20.0.0").items():
        prefix = tmp_path / family
        prefix.mkdir()
        dirs = {}
        for language in sorted(R["LANGS"]):
            exe = prefix / language
            exe.write_text("#!/bin/sh\necho " + (version if family == "gcc" else "Cray clang version " + version + "-Build") + "\n")
            exe.chmod(0o700)
            dirs[language] = str(exe)
        modules = ["cce/20.0.0"] if family == "cce" else []
        scopes.append(dict(kind="compiler", name=family, version=version, path=family))
        profile.append(dict(name=family, version=version, prefix=str(prefix), modules=modules))
        ext = dict(spec=family+"@"+version, prefix=str(prefix), modules=modules,
                   extra_attributes=dict(compilers=dirs))
        (cat / family).mkdir()
        (cat / family / "packages.yaml").write_text(yaml.safe_dump(
            dict(packages={family:dict(externals=[ext])})))
        mpi = cat / ("mpi-" + family)
        mpi.mkdir()
        scopes.append(dict(kind="mpi", name="cray-mpich", version="9.0.1", path=mpi.name,
                           compiler_ref=family + ("@12" if family == "gcc" else "@20")))
        def package(name, release, location):
            return dict(buildable=False, externals=[dict(spec=name+"@"+release, prefix=str(location))])
        (mpi / "packages.yaml").write_text(yaml.safe_dump(dict(packages={
            "cray-mpich": package("cray-mpich", "9.0.1", mpi), "cray-pmi": package("cray-pmi", "6", cat)})))
        if family == "gcc":
            scopes.append(dict(kind="common", path="common"))
            (cat / "common").mkdir()
            (cat / "common/packages.yaml").write_text(yaml.safe_dump(dict(packages={
                "libfabric": package("libfabric", "1", cat)})))
        nodes = dict(seed=dict(name=family, version=version, external=dict(path=str(prefix), modules=modules)),
                     producer=dict(name="gcc" if family == "gcc" else "zlib", version="12.5.0",
                                   dependencies=[dict(hash="seed", parameters=dict(virtuals=["c", "cxx"]))]),
                     mf=dict(name="miniforge3", version="26.9.4-1"),
                     mpi=dict(name="cray-mpich", version="9.0.1", external=dict(path=str(mpi))),
                     a=dict(name="hdf5", version="1.10.6", parameters=dict(mpi=False)),
                     b=dict(name="hdf5", version="2.1.0", parameters=dict(mpi=False)),
                     c=dict(name="netcdf-c", version="4.9.2", dependencies=[dict(hash="a")]),
                     d=dict(name="netcdf-c", version="4.10.0", dependencies=[dict(hash="b")]))
        for lane in R["LANES"]:
            key = family + "/" + lane
            lock = ws / "environments" / key / "spack.lock"
            lock.parent.mkdir(parents=True)
            lock.write_text(json.dumps(dict(roots=[dict(hash=h) for h in ("producer", "a", "b")], concrete_specs=nodes)))
            hashes[key] = R["sha"](lock)
    data = dict(compiler_providers=profile, system=dict(name="fran"), node_types=dict(cpu_compute={}))
    facts = dict(node_types=dict(login=dict(role="build_host",cpu=dict(preferred="x86_64_v3"))))
    (cat / "manifest.yaml").write_text(yaml.safe_dump(dict(scopes=scopes, profile_facts=facts)))
    (cat / "profile.yaml").write_text(yaml.safe_dump(data))
    profile[0]["modules"] = None
    profile[1]["languages"] = ["c", "fortran", "c++"]
    (ws / "catalog/profile.yaml").write_text(yaml.safe_dump(data))
    base = dict(snapshot=str(ws/"catalog"), workspace=str(ws), prior_seeds=["gcc@12.2.1"],
                serial=dict(status="expected"), locks=hashes, missing=[], incomplete=[], overlays=dict(changed=[], retained_only=[]))
    receipt = dict(trial=R["TRIAL"], release=R["RELEASE"], catalog=str(cat), baseline=base,
                   catalog_digest=R["digest"](cat), mpi_gaps=0, spack="pin-checked")
    return receipt, ws, cat


def test_provider_checks_and_restart(tmp_path):
    record, ws, cat = setup_case(tmp_path)
    for _ in range(2):
        R["preflight"](tmp_path, record, ws, cat)
    offers = json.loads((tmp_path / "providers.json").read_text())
    for family in offers:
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
        record["baseline"]["missing"] = ["cce/core"]
    elif cause == "changed_lock":
        (ws / "environments/cce/core/spack.lock").write_text("{}")
    elif cause == "unreviewed":
        record["baseline"]["overlays"] = None
    else:
        (cat / "profile.yaml").write_text("{}")
    with pytest.raises(ValueError):
        R["preflight"](tmp_path, record, ws, cat)
    assert not (tmp_path / "providers.json").exists()


def test_rejects_wrong_prefix_and_cross_flavor_mpi(tmp_path):
    record, ws, cat = setup_case(tmp_path)
    R["preflight"](tmp_path, record, ws, cat)
    selected = json.loads((tmp_path / "providers.json").read_text())["cce"]
    with pytest.raises(ValueError, match="prefix differs"):
        R["check_lock"](ws, "cce", "core", dict(selected, prefix="/elsewhere"))
    path = ws / "environments/cce/mpi-cray-mpich/spack.lock"
    lock = json.loads(path.read_text())
    lock["concrete_specs"]["mpi"]["external"] = dict(path=str(cat / "mpi-gcc"))
    path.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="locked external"):
        R["check_lock"](ws, "cce", "mpi-cray-mpich", selected)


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
    commands = [line.split()[2] for line in script.read_text().splitlines() if line.strip().startswith("./cse-build ")]
    assert commands == ["overlay", "status", "concretize", "concretize", "permissions", "verify", "verify", "fetch"]


def test_fetch_evidence_requires_every_lane(tmp_path):
    import shutil
    record, ws, _ = setup_case(tmp_path)
    scripts = HERE.parents[1] / "pilots/cse-pilot/templates/scripts"
    (ws / "scripts").mkdir()
    for script in ("workspace-build.py", "overlay-recovery.py"):
        shutil.copyfile(scripts / script, ws / "scripts" / script)
    gate = runpy.run_path(str(ws / "scripts/workspace-build.py"))["fetch_receipt"]
    cache = str(tmp_path / "cache")
    locks = record["baseline"]["locks"]
    for lane in locks:
        (ws / "environments" / lane / "spack.yaml").write_text("spack: {}")
    for lane in locks:
        gate(ws, lane, "begin", cache)
        (ws / ".cse-source-fetch" / lane / "fetch.log").write_text("ok")
        gate(ws, lane, "complete", cache)
    R["verify_fetch"](ws, locks, cache, tmp_path, {})
    assert len(json.loads((tmp_path / "source-intake.json").read_bytes())["receipts"]) == 8
    gate(ws, lane, "begin", cache)
    with pytest.raises(ValueError, match="incomplete"):
        R["verify_fetch"](ws, locks, cache, tmp_path, {})


def test_fetch_retry_skips_concretization_and_stops_on_failure(tmp_path):
    # Exercise the actual shell branch with a failing launcher, then a successful retry.
    script = (HERE / "solve.sh").read_text()
    tail = script[script.index("if [[ ! -e $run/verified-locks.json"): ]
    (tmp_path / "verified-locks.json").write_text("{}")
    launcher = tmp_path / "cse-build"
    launcher.write_text('#!/bin/bash\necho "$*" >> actions\n'
                        'if [[ $2 == fetch && ! -e available ]]; then exit 23; fi\n')
    launcher.chmod(0o700)
    command = 'set -eo pipefail\nrun=$PWD\nlogs=$PWD\npy=true\nstage() { echo "$1"; }\n' + tail
    failed = subprocess.run(["bash", "-c", command], cwd=tmp_path, capture_output=True, text=True)
    assert failed.returncode == 23 and "fetch_receipts=8/8" not in failed.stdout
    (tmp_path / "available").touch()
    result = subprocess.run(["bash", "-c", command], cwd=tmp_path, check=True, capture_output=True, text=True)
    assert "fetch_receipts=8/8" in result.stdout
    assert (tmp_path / "actions").read_text().splitlines() == ["login verify", "login fetch"] * 2
