"""Raider may reuse byte-identical stamped values in either historic surface order."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
DRIVER = ROOT / "systems/raider/solve.py"
R = runpy.run_path(str(DRIVER))
GEN = ROOT / "pilots/cse-pilot/scripts/create-build-values.py"


def fixture(tmp_path):
    for family, version in R["FAMILIES"].items():
        for lane in R["LANES"]:
            lock = tmp_path / "environments" / family / lane / "spack.lock"
            lock.parent.mkdir(parents=True)
            nodes = dict(cc=dict(name=family, version=version, external=dict(path="/unused")),
                         app=dict(name="zlib", version="1.3.1", arch=dict(target="x86_64_v3"),
                                  dependencies=[dict(hash="cc", parameters=dict(virtuals=["c"]))]))
            lock.write_text(json.dumps(dict(concrete_specs=nodes)))
    packages, hashes = runpy.run_path(str(GEN))["closure_inventory"](tmp_path, set(R["FAMILIES"]))
    base = dict(locks={p[len("environments/"):-len("/spack.lock")]: v for p, v in hashes.items()})
    values = dict(build=dict(hardening=dict(scope="closure", reference_lock_sha256=hashes,
                                            closure_packages=packages)),
                  shared=dict(compiler=dict(version="12.5.0", build_with=dict(version="12.2.1"))),
                  modules=["first", "second"])
    return values, base


def test_stable_across_hash_seeds(tmp_path):
    fixture(tmp_path)
    code = """import sys,runpy,yaml
from pathlib import Path
a,b=runpy.run_path(sys.argv[1])["closure_inventory"](Path(sys.argv[2]), {"gcc", "aocc"})
assert list(a)==["aocc","gcc"]
print(yaml.safe_dump([a,b],sort_keys=False))
"""
    results = {subprocess.check_output([sys.executable, "-B", "-c", code, str(GEN), str(tmp_path)],
                                       env=dict(os.environ, PYTHONHASHSEED=str(i))) for i in range(8)}
    assert len(results) == 1


def saved_case(tmp_path, reverse=True):
    values, base = fixture(tmp_path)
    generated, saved, stamp = (tmp_path / name for name in ("generated.yaml", "values.yaml", "workspace.sha256"))
    generated.write_text(yaml.safe_dump(values, sort_keys=False))
    if reverse:
        h = values["build"]["hardening"]
        h["closure_packages"] = dict(reversed(list(h["closure_packages"].items())))
    old = tmp_path / "original.yaml"
    old.write_text(yaml.safe_dump(values, sort_keys=False))
    R["bind_values"](old, saved, base)
    stamp.write_text(R["sha"](saved) + "  " + str(saved) + "\n")
    return generated, saved, base, stamp


@pytest.mark.parametrize("reverse", [False, True])
def test_replay_stamped_values_without_rewriting(tmp_path, reverse):
    args = saved_case(tmp_path, reverse)
    saved = args[1]
    original = (saved.read_bytes(), saved.stat().st_mtime_ns)
    for _ in range(2):
        assert R["bind_values"](*args) == ("compiler-key-order-only" if reverse else "identical")
        assert (saved.read_bytes(), saved.stat().st_mtime_ns) == original


@pytest.mark.parametrize("change", ["package", "flags", "modules", "seed", "lock", "stamp", "missing", "unstamped"])
def test_drift_still_holds(tmp_path, change):
    generated, saved, base, stamp = saved_case(tmp_path)
    data = R["read"](generated)
    h = data["build"]["hardening"]
    if change == "package":
        h["closure_packages"]["gcc"]["zlib"][0]["version"] = "1.2.9"
    elif change == "flags":
        saved.write_text(saved.read_text().replace("-D_FORTIFY_SOURCE=2", "-D_FORTIFY_SOURCE=0"))
        stamp.write_text(R["sha"](saved) + "  " + str(saved) + "\n")
    elif change == "modules":
        data["modules"].reverse()
    elif change == "seed":
        data["shared"]["compiler"]["build_with"]["version"] = "13"
    elif change == "lock":
        h["reference_lock_sha256"]["environments/gcc/core/spack.lock"] = "x"
    elif change == "stamp":
        saved.write_text(saved.read_text() + "\n")
    elif change == "missing":
        saved.unlink()
    else:
        stamp = None
    generated.write_text(yaml.safe_dump(data, sort_keys=False))
    before = saved.read_bytes() if saved.exists() else None
    with pytest.raises(ValueError):
        R["bind_values"](generated, saved, base, stamp)
    assert (saved.read_bytes() if saved.exists() else None) == before
