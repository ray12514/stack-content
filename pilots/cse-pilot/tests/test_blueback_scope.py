from pathlib import Path
import copy
import hashlib
import json
import re
import runpy
import subprocess

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]
review = runpy.run_path(str(ROOT / "systems/blueback/review-scope.py"))["review"]
compare = runpy.run_path(str(ROOT / "pilots/cse-pilot/scripts/compare-platform-profile.py"))["compare"]


def setup_case(tmp_path):
    def provider(name, version="1"):
        return dict(name=name, version=version, prefix=str(tmp_path))
    catalog = tmp_path / "catalog"
    values = {"catalog_scopes": {"common": "common"}}
    compilers = [provider("gcc"), provider("cce"), provider("other")]
    fabric = provider("libfabric")
    pmi = provider("cray-pmi")
    mpi = dict(name="cray-mpich", version="8.1", provider_family="platform", flavors={})
    old = dict(schema_version=1, system={"name": "blueback"}, os={}, modules_system={}, filesystem={},
               node_types={"compute": {"role": "runtime"}}, fabric=dict(userspace=[fabric, pmi]),
               compiler_providers=compilers, mpi_providers=[mpi], gpu_toolkit_modules={},
               system_externals=[provider("curl"), provider("unused")])
    locks = {}

    def scope(rel, entries):
        p = catalog / rel
        p.mkdir(parents=True)
        packages = {row["name"]: {"externals": [{
            "spec": row["name"] + "@" + row["version"], "prefix": row["prefix"]
        }]} for row in entries}
        (p / "packages.yaml").write_text(yaml.safe_dump(dict(packages=packages)))
        return rel

    scope("common", [fabric, old["system_externals"][0]])
    for side, compiler in zip(("shared", "platform"), compilers):
        family = compiler["name"]
        prefix = tmp_path / family
        prefix.mkdir()
        mpi["flavors"][family + "@1"] = dict(prefix=str(prefix), modules=["native/" + family])
        interface = dict(name="cray-mpich", version="8.1", prefix=str(prefix))
        values[side] = dict(compiler=compiler if side == "platform" else {"name": "gcc", "version": "14", "build_with": compiler},
                            mpi=interface, catalog_scopes={
                                "compiler": scope(side, [compiler]), "mpi": scope(side + "-mpi", [interface, pmi])})
        for lane in ("core", "common", "serial", "mpi-cray-mpich"):
            rel = f"environments/{family}/{lane}/spack.lock"
            path = tmp_path / rel
            path.parent.mkdir(parents=True)
            node = interface if lane.startswith("mpi") else compiler
            path.write_text(json.dumps(dict(concrete_specs={"x": dict(
                node, external=dict(path=node["prefix"]))})))
            if lane == "common":
                data = json.loads(path.read_text())
                data["concrete_specs"]["curl"] = dict(name="curl", version="1", external=dict(path=str(tmp_path)))
                path.write_text(json.dumps(data))
            locks[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    mpi["flavors"]["unused@2"] = dict(prefix="/unused")
    return values, catalog, tmp_path, locks, old, copy.deepcopy(old)


def test_unused_changes_are_recorded(tmp_path):
    case = setup_case(tmp_path)
    old, live = case[-2:]
    live["compiler_providers"].pop()
    live["compiler_providers"].append(dict(name="added", version="2"))
    del live["mpi_providers"][0]["flavors"]["unused@2"]
    live["system_externals"].pop()
    live["gpu_toolkit_modules"] = {"rocm": [{"version": "7"}]}
    result = review(*case, compare(old, live))
    assert not result["hold"]
    for item in ("GPU", "unused@2", "other@1", "added@2"):
        assert item in str(result["notes"])
    assert "gcc@1" in str(result["matching"]) and "cce@1" in str(result["matching"])


@pytest.mark.parametrize("change", ["seed", "cce", "gnu_mpi", "cce_mpi", "curl", "fabric", "os",
                                    "missing_scope", "locked_external", "gpu"])
def test_affected_changes_hold(tmp_path, change):
    case = setup_case(tmp_path)
    old, live = case[-2:]
    if change in ("seed", "cce"):
        live["compiler_providers"][int(change == "cce")]["prefix"] = "/other"
    elif change in ("gnu_mpi", "cce_mpi"):
        flavor = "gcc@1" if change == "gnu_mpi" else "cce@1"
        live["mpi_providers"][0]["flavors"][flavor]["modules"] = ["other"]
    elif change == "curl":
        live["system_externals"].pop(0)
    elif change == "fabric":
        live["fabric"]["userspace"].pop()
    elif change == "os":
        live["os"]["major"] = 9
    elif change == "missing_scope":
        case[0]["shared"]["catalog_scopes"]["compiler"] = None
    else:
        rel = next(iter(case[3]))
        package = "missing" if change == "locked_external" else "hip"
        path = tmp_path / rel
        path.write_text(json.dumps({"concrete_specs": {"x": dict(name=package, version="1",
                                                                 external={"path": str(tmp_path)})}}))
        case[3][rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        live["gpu_toolkit_modules"] = {"rocm": [{"version": "7"}]}
    assert review(*case, compare(old, live))["hold"]


def test_lock_mutation_stops(tmp_path):
    case = setup_case(tmp_path)
    (tmp_path / next(iter(case[3]))).write_text("{}")
    with pytest.raises(ValueError, match="Lock changed"):
        review(*case, compare(*case[-2:]))


def test_unused_common_offer_is_separate_but_seed_stays_required(tmp_path):
    case = setup_case(tmp_path)
    _, catalog, _, locks, old, live = case
    path = catalog / "common/packages.yaml"
    packages = yaml.safe_load(path.read_text())
    packages["packages"]["unused"] = dict(externals=[dict(spec="unused@1", prefix=str(tmp_path))])
    path.write_text(yaml.safe_dump(packages))
    live["system_externals"].pop()
    # The built compiler is not the seed compiler.
    result = review(*case, compare(old, live))
    assert not result["hold"]
    assert "unused@1" in str(result["offered_only"])
    assert "curl@1" in result["external_lanes"]
    assert "GCC seed: gcc@1" in result["roles"]
    assert "Built compiler: gcc@14" in result["roles"]
    assert "External platform compiler: cce@1" in result["roles"]
    live["compiler_providers"].pop(0)
    assert review(*case, compare(old, live))["hold"]


def test_offers_in_selected_scopes_do_not_become_requirements(tmp_path):
    case = setup_case(tmp_path)
    _, catalog, _, _, old, live = case
    for scope in ("shared", "platform-mpi"):
        path = catalog / scope / "packages.yaml"
        data = yaml.safe_load(path.read_text())
        data["packages"]["unused"] = {"externals": [{"spec": "unused@1", "prefix": "/unused"}]}
        path.write_text(yaml.safe_dump(data))
    live["system_externals"].pop()
    live["fabric"]["userspace"].append(dict(name="ucx", version="2", prefix="/unrelated"))
    result = review(*case, compare(old, live))
    assert not result["hold"]
    assert len([row for row in result["offered_only"] if "unused@1" in row]) == 2
    assert all(item["status"] == "MATCH" for item in result["locked_checks"])
    mpi = [item for item in result["locked_checks"] if item["spec"] == "cray-mpich@8.1"]
    assert {r["prefix"] for r in mpi} == {str(tmp_path / "gcc"), str(tmp_path / "cce")}
    assert all(len(r["lanes"]) == 1 for r in mpi)


def test_lock_only_external_is_checked_and_prior_core_versions_are_shown(tmp_path):
    case = setup_case(tmp_path)
    _, catalog, _, locks, old, live = case
    (catalog / "common/packages.yaml").write_text("packages: {}")
    for rel in locks:
        if rel.endswith("/core/spack.lock"):
            path = tmp_path / rel
            data = json.loads(path.read_bytes())
            data["concrete_specs"]["mf"] = dict(name="miniforge3", version="26.9.4-1")
            path.write_text(json.dumps(data))
            locks[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = review(*case, compare(old, live))
    assert not result["hold"]
    assert len(result["core"]) == 2 and all("26.9.4-1" in line for line in result["core"])
    assert any("libfabric" in row for row in result["runtime"])
    live["system_externals"].pop(0)
    result = review(*case, compare(old, live))
    assert result["hold"]
    affected = [r for r in result["locked_checks"] if r["status"] == "REVIEW"]
    assert len(affected) == 1 and affected[0]["spec"] == "curl@1"
    assert affected[0]["lanes"] == ["cce/common", "gcc/common"]


def test_missing_pmi_in_one_mpi_scope_holds(tmp_path):
    case = setup_case(tmp_path)
    path = case[1] / "platform-mpi/packages.yaml"
    data = yaml.safe_load(path.read_text())
    del data["packages"]["cray-pmi"]
    path.write_text(yaml.safe_dump(data))
    result = review(*case, compare(*case[-2:]))
    assert "cray-pmi selection in platform-mpi" in str(result["hold"])


def test_locked_modules_not_confirmed_by_prefix_alone(tmp_path):
    case = setup_case(tmp_path)
    rel = next(iter(case[3]))
    path = tmp_path / rel
    data = json.loads(path.read_bytes())
    data["concrete_specs"]["x"]["external"]["modules"] = ["other/1"]
    path.write_text(json.dumps(data))
    case[3][rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = review(*case, compare(*case[-2:]))
    assert "cannot confirm recorded module chain" in str(result["hold"])


def test_monday_review_helper_pins_agree():
    doc = (ROOT / "systems/blueback/MONDAY.md").read_text()
    block = doc.split("### Check the selected providers", 1)[1].split("```bash", 1)[1].split("```", 1)[0]
    commit, blob = re.search(r"^  id=([0-9a-f]{40})\n  blob=([0-9a-f]{40})$", block, re.M).groups()
    assert re.search(r"^  pins=\(([0-9a-f]{40}) ", doc, re.M)[1] == commit
    assert re.search(r"^  pin=([0-9a-f]{40})$", doc, re.M)[1] == commit
    # Verify the actual object in full checkouts, including when a cached
    # helper would mask an incorrect download. Archives may lack Git history.
    if (ROOT / ".git").exists():
        git = ["git", "-C", str(ROOT)]
        if subprocess.run(git + ["cat-file", "-e", commit + "^{commit}"], capture_output=True).returncode:
            assert subprocess.check_output(git + ["rev-parse", "--is-shallow-repository"]).strip() == b"true"
            return
        actual = subprocess.check_output(git + ["rev-parse", "--verify",
                                                commit + ":systems/blueback/review-scope.py"])
        assert actual.decode().strip() == blob


def add_external(case, name, version, prefix="/usr"):
    rel = next(iter(case[3]))
    path = case[2] / rel
    data = json.loads(path.read_bytes())
    data["concrete_specs"][name] = dict(name=name, version=version, external={"path": prefix})
    path.write_text(json.dumps(data))
    case[3][rel] = hashlib.sha256(path.read_bytes()).hexdigest()


def test_system_glibc_uses_os_version(tmp_path):
    case = setup_case(tmp_path)
    add_external(case, "glibc", "2.34")
    old, live = case[-2:]
    old["os"]["glibc"] = live["os"]["glibc"] = "2.34"
    assert not review(*case, compare(old, live))["hold"]
    live["os"]["glibc"] = "2.35"
    assert "glibc" in str(review(*case, compare(old, live))["hold"])
    live["os"]["glibc"] = "2.34"
    add_external(case, "glibc", "2.34", str(tmp_path))
    assert review(*case, compare(old, live))["hold"]


def test_cce_multiple_compatible_aliases_one_installation(tmp_path):
    case = setup_case(tmp_path)
    old, live = case[-2:]
    for profile in (old, live):
        flavors = profile["mpi_providers"][0]["flavors"]
        flavors["cce@1.0"] = copy.deepcopy(flavors["cce@1"])
    assert not review(*case, compare(old, live))["hold"]
    flavors["cce@1.0"]["modules"] = ["different"]
    assert review(*case, compare(old, live))["hold"]


def test_cray_minimum_version():
    fn = runpy.run_path(str(ROOT / "systems/blueback/review-scope.py"))["compatible_flavors"]
    row = dict(flavor="cce@20.0", provider_family="platform", prefix="/ofi/cray/20.0")
    for family, version, allowed in (("cce", "21.0.1", True), ("cce", "19.0", False),
                                     ("gcc", "21.0", False), ("cce", "20", True)):
        assert bool(fn([row], family, version, row["prefix"], [])) is allowed


def test_ssl_refresh_requires_single_verified_system_record_and_rendered_offer(tmp_path):
    case = setup_case(tmp_path)
    old, live = case[-2:]
    add_external(case, "openssl", "3.0.7")
    for profile, version in ((old, "3.0.7"), (live, "3.0.9")):
        profile["system_externals"].append(dict(name="openssl", prefix="/usr", version=version,
                                                provider_family="system", detection={"confidence": "probed"}))
    assert review(*case, compare(old, live))["hold"]
    result = review(*case, compare(old, live), refresh=True)
    assert not result["hold"] and "openssl@3.0.7 -> openssl@3.0.9" in str(result["replacements"])
    check = runpy.run_path(str(ROOT / "systems/blueback/refresh-catalog.py"))["check_offers"]
    check(result, case[1], case[0])
    assert "openssl@3.0.9" in str(result["hold"])
    path = case[1] / "common/packages.yaml"
    data = yaml.safe_load(path.read_text())
    data["packages"]["openssl"] = {"externals": [{"spec": "openssl@3.0.9", "prefix": "/usr"}]}
    path.write_text(yaml.safe_dump(data))
    result["hold"].clear()
    check(result, case[1], case[0])
    assert not result["hold"]
    live["system_externals"][-1]["detection"]["confidence"] = "inferred"
    assert review(*case, compare(old, live), refresh=True)["hold"]
    live["system_externals"].pop()
    assert review(*case, compare(old, live), refresh=True)["hold"]


def test_refresh_binds_two_catalogs(tmp_path, monkeypatch):
    setup = runpy.run_path(str(Path(__file__).with_name("test_blueback_restart.py")))["setup_pair"]
    old, new, values = setup(tmp_path, monkeypatch)
    functions = runpy.run_path(str(ROOT / "systems/blueback/check-restart.py"))
    catalog = new / "catalog"
    receipt = tmp_path / "refresh.json"
    (catalog / "manifest.yaml").write_text("system: {name: blueback}\nrelease: fresh\n")
    receipt.write_text(json.dumps(dict(status="READY", release="fresh", catalog=str(catalog.resolve()),
                                      trial_release=new.name, catalog_release="fresh",
                                      locks=functions["locks"](old, values),
                                      reference=functions["digest"](old / "catalog"),
                                      candidate=functions["digest"](catalog))))
    monkeypatch.setenv("BB_REFERENCE_CATALOG", str(old / "catalog"))
    monkeypatch.setenv("BB_CATALOG_RECEIPT", str(receipt))
    monkeypatch.setenv("CATALOG", str(catalog))
    monkeypatch.setenv("CATALOG_RELEASE", "fresh")
    monkeypatch.setattr("sys.argv", ["check", "compare"])
    functions["main"]()
    original = json.loads(receipt.read_text())
    for key in ("trial_release", "catalog_release"):
        receipt.write_text(json.dumps({**original, key: "wrong"}))
        with pytest.raises(ValueError, match="catalog refresh receipt"):
            functions["main"]()
    receipt.write_text(json.dumps(original))
    (catalog / "manifest.yaml").write_text("changed")
    with pytest.raises(ValueError, match="catalog refresh receipt"):
        functions["main"]()


def test_trial_002_provenance(tmp_path, monkeypatch):
    setup = runpy.run_path(str(Path(__file__).with_name("test_blueback_restart.py")))["setup_pair"]
    _, new, values = setup(tmp_path, monkeypatch)
    check = runpy.run_path(str(ROOT / "systems/blueback/refresh-catalog.py"))
    trial, catalog = "blueback-trial-002", "blueback-catalog-002"
    values["release"] = trial
    manifest = new / "workspace-manifest.yaml"
    data = yaml.safe_load(manifest.read_bytes())
    data["catalog"]["release"] = catalog
    manifest.write_text(yaml.safe_dump(data))
    monkeypatch.setenv("TRIAL_RELEASE", trial)
    monkeypatch.setenv("CATALOG_RELEASE", catalog)
    receipt = dict(trial_release=trial, catalog_release=catalog, reference_trial_release="previous-trial",
                   reference_catalog_release="previous-catalog", locked_checks=[], commit="fixture", candidate="digest")
    (tmp_path / "refresh.json").write_text(json.dumps(receipt))
    path = tmp_path / "provenance.json"
    check["locked_after"](tmp_path, new, values, path)
    recorded = json.loads(path.read_text())
    for key in ("trial_release", "catalog_release", "reference_trial_release", "reference_catalog_release"):
        assert recorded[key] == receipt[key]
    assert len(recorded["locks"]) == 8
    assert recorded["stage"] == "verified-locks"
    monkeypatch.setenv("CATALOG_RELEASE", "wrong")
    with pytest.raises(ValueError, match="release identity"):
        check["locked_after"](tmp_path, new, values, tmp_path / "wrong.json")
    assert not (tmp_path / "wrong.json").exists()


def test_gcc_seed_and_old_transitive_external_are_distinct(tmp_path):
    case = setup_case(tmp_path)
    values, reference, root, locks, old, live = case
    for profile in (old, live):
        profile["compiler_providers"].append(dict(name="gcc", version="0", prefix=str(tmp_path)))
    add_external(case, "gcc", "0", str(tmp_path))
    path = root / next(iter(locks))
    data = json.loads(path.read_bytes())
    nodes = data["concrete_specs"]
    def using(key):
        return [{"hash": key, "parameters": {"virtuals": ["c"]}}]
    nodes["cc"] = dict(name="gcc", version="14", dependencies=using("x"))
    nodes["dep"] = dict(name="libexample", version="1", dependencies=using("gcc"))
    data["roots"] = [{"hash": "cc"}, {"hash": "dep"}]
    path.write_text(json.dumps(data))
    locks[next(iter(locks))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for rel in list(locks)[1:]:
        f = root / rel
        f.write_text(json.dumps(dict(json.loads(f.read_bytes()), roots=[{"hash": "x"}])))
        locks[rel] = hashlib.sha256(f.read_bytes()).hexdigest()
    api = runpy.run_path(str(ROOT / "systems/blueback/refresh-catalog.py"))
    trace = {row["spec"]: row for row in api["gcc_trace"](root, locks)["gcc/core"]}
    assert trace["gcc@1"]["builds_gcc"] == ["gcc@14"]
    assert trace["gcc@0"]["consumers"] == ["libexample@1 [c]"]
    (reference / "manifest.yaml").write_text("scopes: []")
    result = review(*case, compare(old, live))
    api["check_offers"](result, reference, values, reference)
    assert not result["hold"]
    assert result["gcc_seed"]["spec"] == "gcc@1"
    assert next(r for r in result["locked_checks"] if r["spec"] == "gcc@0")["historical_gcc_lanes"] == ["gcc/core"]
    live["compiler_providers"].pop()
    result = review(*case, compare(old, live))
    api["check_offers"](result, reference, values, reference)
    assert result["hold"]


def test_seed_prefix_change_blocks(tmp_path):
    import shutil
    case = setup_case(tmp_path)
    values, reference = case[:2]
    candidate = tmp_path / "candidate"
    (reference / "manifest.yaml").write_text("scopes: []")
    shutil.copytree(reference, candidate)
    path = candidate / "shared/packages.yaml"
    data = yaml.safe_load(path.read_bytes())
    data["packages"]["gcc"]["externals"][0]["prefix"] = "/another-installation"
    path.write_text(yaml.safe_dump(data))
    result = review(*case, compare(*case[-2:]))
    check = runpy.run_path(str(ROOT / "systems/blueback/refresh-catalog.py"))["check_offers"]
    check(result, candidate, values, reference)
    assert "seed scope changed" in str(result["hold"])
