"""Trial Foundation layout, policy and in-place upgrade checks."""
import json
import re
import runpy
import subprocess
from types import SimpleNamespace

import pytest
import yaml

from test_toolchain_templates import ROSTER_PATH, SITE_VALUES_PATH, render_text
from test_trial_contexts import PILOT, API, digest, launcher, migrate, prepare

ROSTER = yaml.safe_load(ROSTER_PATH.read_text())
FOUNDATION = ["zlib@1.3.1", "xz@5.4.6", "zstd@1.5.6"]


def core(values, side):
    return render_text("environments/{{ values." + side + ".compiler.name }}/core/spack.yaml.j2",
                       values=values, data={"roster": ROSTER})


@pytest.mark.parametrize("site,platform", [
    ("fran", "cce"), ("blueback", "cce"), ("raider", "aocc"), ("wheat", "intel-oneapi-compilers")
])
def test_surfaces(site, platform):
    values = yaml.safe_load(SITE_VALUES_PATH.read_text())
    values["system"]["name"] = site
    values["platform"]["compiler"]["name"] = platform
    assert ROSTER["specs"]["foundation"] == FOUNDATION
    for side in ("platform", "shared"):
        name = values[side]["compiler"]["name"]
        body = yaml.safe_load(core(values, side))["spack"]
        assert body["definitions"][0] == {"foundation": FOUNDATION}
        base = values["paths"]["views_root"] + "/" + name + "/foundation"
        assert body["view"]["foundation"] == dict(root=base, group="foundation",
                                                 link="roots", link_type="symlink")
        assert body["view"]["cse_modules"]["projections"]["all"] == "{name}/{version}"
        entry = render_text("modulefiles/cse/{{ values." + side + ".compiler.public_name }}.j2", values=values)
        assert "set foundation " + base + "\n" in entry
        paths = dict(PATH=["bin"], CPATH=["include"], LIBRARY_PATH=["lib", "lib64"],
                     LD_LIBRARY_PATH=["lib", "lib64"], MANPATH=["share/man"],
                     PKG_CONFIG_PATH=["lib/pkgconfig", "lib64/pkgconfig", "share/pkgconfig"],
                     CMAKE_PREFIX_PATH=[""])
        for var, dirs in paths.items():
            for directory in dirs:
                assert "prepend-path " + var + " $foundation" + ("/" + directory if directory else "") + "\n" in entry
        policy = render_text("configs/environments/{{ values." + side + ".compiler.name }}/core/modules.yaml.j2",
                             values=values, data={"roster": ROSTER})
        assert all(spec not in policy for spec in FOUNDATION)
        assert "use_view: cse_modules" in policy


def legacy(tmp_path, site):
    ws, evidence, script = prepare(tmp_path, site)
    old = re.sub(r"# CSE merged Foundation v1.*?# End CSE merged Foundation\n\n", "",
                 script.read_text(), flags=re.S)
    old = re.sub(r"  local foundation_lane\n.*?\n  done\n", "", old, flags=re.S)
    script.write_text(re.sub(r'  check_foundation_view "\$environment" (before|after)\n', "", old))
    proof = evidence / "render-verification.json"
    files = {"cse-build": digest(script)}
    history = evidence / "provenance.json"
    record = json.loads(history.read_text())
    values = yaml.safe_load(SITE_VALUES_PATH.read_text())
    sums = []
    for path in ws.glob("environments/*/*/spack.lock"):
        rel = path.relative_to(ws).as_posix()
        if path.parent.name == "core":
            family = path.parent.parent.name
            side = "shared" if family == "gcc" else "platform"
            values[side]["compiler"]["name"] = family
            old = core(values, side).replace("      group: foundation\n",
                       "      group: foundation\n      projections:\n        all: '{name}'\n")
            manifest = path.with_name("spack.yaml")
            manifest.write_text(old)
            files[manifest.relative_to(ws).as_posix()] = digest(manifest)
            specs = {n: {"name": n, "version": v} for n, v in (s.split("@") for s in FOUNDATION)}
            path.write_text(json.dumps(dict(concrete_specs=specs, roots=[
                dict(hash=h, group="foundation") for h in specs])))
            record["locks"][rel if site == "blueback" else family + "/core"] = digest(path)
        sums.append(digest(path) + "  " + rel)
    (evidence / "locks.sha256").write_text("\n".join(sums) + "\n")
    proof.write_text(json.dumps(dict(rendered_files=files)))
    record["render_verification_sha256"] = digest(proof)
    history.write_text(json.dumps(record))
    return ws, evidence, script


@pytest.mark.parametrize("site", ["fran", "raider", "blueback", "wheat"])
def test_correct_between_commands(tmp_path, site):
    ws, evidence, script = legacy(tmp_path, site)
    before = {p: digest(p) for p in ws.glob("environments/*/*/spack.*")}
    if site == "fran":
        migrate(ws, evidence, True)
    old = script.read_bytes()
    migrate(ws, evidence, foundation=True)
    assert script.read_bytes() == old
    migrate(ws, evidence, True, foundation=True)
    assert script.read_text() == launcher()
    migrate(ws, evidence, True, foundation=True)
    assert {str(p.parent.relative_to(ws / "environments")) for p in before if before[p] != digest(p)} == {
        "gcc/core", {"raider": "aocc/core", "wheat": "intel-oneapi-compilers/core"}.get(site, "cce/core")}
    assert all(digest(p) == before[p] for p in before if p.name == "spack.lock")
    for path in ws.glob("environments/*/core/spack.yaml"):
        body = yaml.safe_load(path.read_text())["spack"]
        assert "projections" not in body["view"]["foundation"]
    record, = [r for r in ws.glob(".cse-control-refresh/*/record.json")
               if json.loads(r.read_text())["scope"] == "foundation"]
    API["CONTROL"]["restore_control_files"](workspace=ws, record_path=record)
    assert all(digest(p) == before[p] for p in before) and script.read_bytes() == old


def test_reject_unfinished_or_unknown_projection(tmp_path):
    ws, evidence, script = legacy(tmp_path, "fran")
    old = digest(script)
    record = ws / ".cse-build-recovery/1/recovery.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps(dict(tool="workspace-build", status="resuming")))
    with pytest.raises(ValueError, match="unfinished"):
        migrate(ws, evidence, True, foundation=True)
    record.unlink()
    path = ws / "environments/gcc/core/spack.yaml"
    path.write_text(path.read_text().replace("all: '{name}'", "all: '{name}/other'"))
    with pytest.raises(ValueError, match="projection"):
        migrate(ws, evidence, True, foundation=True)
    assert old == digest(script)


def test_merged_targets_and_conflict_gate(tmp_path, monkeypatch):
    text = launcher()
    code = text.split("# CSE merged Foundation v1", 1)[1].split('exec("""', 1)[1].split('""")', 1)[0]
    code = re.sub(r"^(from spack|import spack).*?$", "", code, flags=re.M)
    phase = "CSE_FOUNDATION_PHASE"
    monkeypatch.setenv("CSE_VIEWS_ROOT", str(tmp_path))
    monkeypatch.setenv("CSE_FOUNDATION_SURFACE", "gcc")
    monkeypatch.setenv(phase, "publish")
    base = tmp_path / "gcc/foundation"
    view = SimpleNamespace(root=base, projections={}, groups=["foundation"], link="roots",
                           link_type="symlink", select=[], exclude=[], link_dirs=True)
    roots = []
    conflicts = []
    for spec, header, lib in zip(FOUNDATION, ["zlib.h", "lzma.h", "zstd.h"], ["z", "lzma", "zstd"]):
        name, version = spec.split("@")
        prefix = tmp_path / name
        roots.append(SimpleNamespace(name=name, version=version, prefix=prefix, external=False,
                     installed=True, dag_hash=lambda: "hash", package=SimpleNamespace(view_source=lambda p=prefix: p)))
        for rel in ["include/" + header, ("lib64/" if lib == "z" else "lib/") + "lib" + lib + ".so"]:
            (prefix / rel).parent.mkdir(parents=True)
            (prefix / rel).touch()
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            (base / rel).symlink_to(prefix / rel)
    env = SimpleNamespace(views={"foundation": view}, concretized_specs_by=lambda group: enumerate(roots))
    def check():
        exec(code, dict(ev=SimpleNamespace(active_environment=lambda: env),
             MultiPrefixMerger=lambda *a, **kw: SimpleNamespace(fatal_conflicts=[], file_conflicts=conflicts)))
    check()
    conflicts.append("bin/duplicate")
    with pytest.raises(SystemExit, match="bin/duplicate"):
        check()
    conflicts.clear()
    header = base / "include/zlib.h"
    header.unlink()
    header.symlink_to(tmp_path / "xz/include/lzma.h")
    with pytest.raises(SystemExit, match="Wrong Foundation provider"):
        check()
    roots[0].version = "1.2"
    with pytest.raises(SystemExit, match="approved versions"):
        check()
    assert subprocess.run(["bash", "-n"], input=text, text=True).returncode == 0


def test_same_version_different_hash_is_not_a_module_provider():
    audit = runpy.run_path(str(PILOT / "scripts/audit-cse-modules.py"))
    nodes = {
        "c": {"name": "netcdf-c", "dependencies": [{"hash": "wrong", "parameters": {"deptypes": ["link"]}}]},
        "wrong": {"name": "hdf5", "version": "2.1.0"},
        "exposed": {"name": "hdf5", "version": "2.1.0"},
    }
    with pytest.raises(ValueError, match="by hash"):
        audit["chain"]("c", nodes, {"c", "exposed"})
    nodes["c"]["dependencies"][0]["hash"] = "exposed"
    assert audit["chain"]("c", nodes, {"c", "exposed"}) == ["exposed"]
    nodes["c"]["dependencies"][0]["parameters"]["deptypes"] = ["build"]
    with pytest.raises(ValueError, match="by hash"):
        audit["chain"]("c", nodes, {"c", "exposed"})


def test_actual_tcl_missing_or_extra_dependency(tmp_path):
    audit = runpy.run_path(str(PILOT / "scripts/audit-cse-modules.py"))["audit"]
    graph = {"roots": [dict(hash=n, group="core") for n in ("a", "b")],
             "concrete_specs": {"a": dict(name="a", version="1", dependencies=[dict(hash="b", type=["run"])]),
                                "b": dict(name="b", version="1")}}
    for name in ("a", "b"):
        (tmp_path / "cse" / name).mkdir(parents=True)
        (tmp_path / "cse" / name / "1").write_text("#%Module1.0\n")
    path = tmp_path / "cse/a/1"
    for text in ("", "depends-on cse/b/2", "depends-on cse/b/1\ndepends-on cse/zlib/1.3.1"):
        path.write_text(text)
        with pytest.raises(ValueError, match="expects"):
            audit(graph, tmp_path, "core")
    path.write_text("depends-on cse/b/1\n")
    assert audit(graph, tmp_path, "core")[0]["direct"] == ["cse/b/1"]
