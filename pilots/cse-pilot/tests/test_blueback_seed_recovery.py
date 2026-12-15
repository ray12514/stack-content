"""Exercise the narrow retry without a site installation or a real solver."""
import copy
import json
from pathlib import Path
import runpy
import shlex

import pytest

from test_root_hardening import DATA
from test_toolchain_templates import render, values

BB = Path(__file__).resolve().parents[3] / "systems/blueback"
retry = runpy.run_path(str(BB / "seed-recovery.py"))


def fixture(root):
    v = values()
    v.update(system={"name": "blueback"}, release="blueback-trial-002")
    v["shared"]["compiler"]["build_with"]["version"] = "12.3"
    v["platform"]["compiler"]["name"] = "cce"
    seed = dict(spec="gcc@12.3", prefix="/seed", modules=[])
    nodes = {"seed": dict(name="gcc", version="12.3", external=dict(path="/seed"))}
    packages = {}
    for name in sorted(retry["NAMES"]):
        version = "12.5.0" if name == "gcc" else "1.2.3"
        languages = ["c", "cxx"] if name in ("gcc", "zstd", "zlib") else ["c"]
        nodes[name] = dict(name=name, version=version, arch=dict(target="x86_64_v3"),
                           dependencies=[dict(hash="seed", parameters=dict(virtuals=languages))],
                           parameters={})
        packages[name] = [dict(version=version, target="x86_64_v3",
                               compiler=dict(name="gcc", version="12.3" if name == "gcc" else "12.2.0"))]
    nodes["gcc"]["dependencies"].extend(dict(hash=k) for k in packages if k != "gcc")
    packages["zlib"].append(dict(version="1.2.4", target="x86_64_v3",
                                  compiler=dict(name="gcc", version="12.5.0")))
    v["build"]["hardening"] = dict(scope="closure", closure_packages=dict(gcc=packages, cce=packages))
    for lane in retry["LANES"]:
        path = root / "environments/gcc" / lane / "spack.lock"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(roots=[dict(group="compiler", hash="gcc")], concrete_specs=nodes)))
    return v, seed


def test_recovery_render_and_check(tmp_path):
    v, seed = fixture(tmp_path)
    original = copy.deepcopy(v)
    repair = retry["plan"](tmp_path, v, seed, retry["LANES"])
    v["build"]["hardening"]["seed_recovery"] = repair
    assert len(repair["dependencies"]) == 6
    for lane in ("core", "common", "serial", "mpi-{{ values.shared.mpi.name }}"):
        t = "environments/{{ values.shared.compiler.name }}/" + lane + "/spack.yaml.j2"
        specs = render(t, values=v, data=DATA)["spack"]["specs"]
        producer = shlex.split(specs[0]["specs"][0])
        assert producer[-1] == "%gcc@12.3" and producer[0] == "gcc@12.5.0+binutils"
        assert 'cxxflags=-fstack-protector-strong -D_FORTIFY_SOURCE=2' in producer
        assert 'ldflags=-Wl,-z,relro -Wl,-z,now' in producer
        assert specs[1:] == render(t, values=original, data=DATA)["spack"]["specs"][1:]
    platform = "configs/surfaces/platform/hardening.yaml.j2"
    assert render(platform, values=v, data=DATA) == render(platform, values=original, data=DATA)
    rules = render("configs/surfaces/shared/hardening.yaml.j2", values=v, data=DATA)["packages"]
    assert rules["mpfr"]["require"][0]["when"] == "@=1.2.3 target=x86_64_v3"
    assert "cxxflags" not in rules["mpfr"]["require"][0]["spec"]
    assert "cxxflags" in rules["zlib"]["require"][0]["spec"]
    assert any("@=1.2.4" in rule["when"] for rule in rules["zlib"]["require"])
    with pytest.raises(ValueError, match="still missing"):
        retry["plan"](tmp_path, v, seed, ("core",), repaired=True)
    for path in tmp_path.glob("environments/gcc/*/spack.lock"):
        lock = json.loads(path.read_bytes())
        for name in retry["NAMES"]:
            node = lock["concrete_specs"][name]
            spec = repair["producer_flags"] if name == "gcc" else rules[name]["require"][0]["spec"]
            for flag in shlex.split(spec):
                kind, text = flag.split("=", 1)
                node["parameters"][kind] = text.split()
        path.write_text(json.dumps(lock))
    assert retry["plan"](tmp_path, v, seed, retry["LANES"], repaired=True) == repair


def test_recovery_holds_on_drift(tmp_path):
    v, seed = fixture(tmp_path)
    with pytest.raises(ValueError, match="Unapproved compiler"):
        retry["plan"](tmp_path, v, dict(seed, prefix="/other"), retry["LANES"])
    v["build"]["hardening"]["closure_packages"]["gcc"]["mpc"][0]["target"] = "other"
    with pytest.raises(ValueError, match="Unreviewed"):
        retry["plan"](tmp_path, v, seed, retry["LANES"])
    retry["write_once"](tmp_path / "record", b"a")
    with pytest.raises(ValueError, match="differ"):
        retry["write_once"](tmp_path / "record", b"b")
