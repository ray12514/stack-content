import copy
import importlib.util
import json
from pathlib import Path

import pytest

PILOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VALUES = load("trial_values", PILOT / "scripts/create-build-values.py")
COMPARE = load("profile_compare", PILOT / "scripts/compare-platform-profile.py")
BUILD = load("trial_build", PILOT / "templates/scripts/workspace-build.py")


@pytest.mark.parametrize("provider,package", [("cce", "cce"), ("oneapi", "intel-oneapi-compilers")])
def test_closure_main_uses_rendered_compiler_names(tmp_path, monkeypatch, provider, package):
    """Exercise the real build-values entry point, including all eight reference locks."""
    import hashlib
    import yaml

    catalog = tmp_path / "catalog"
    (catalog / "reports").mkdir(parents=True)
    (catalog / "reports/static-plan.yaml").write_text("{}")
    scopes = [
        dict(kind="common", path="common"),
        dict(kind="compiler", name="gcc", version="12.3.0", path="seed"),
        dict(kind="compiler", name=provider, package=package, version="20.0.0", path="platform"),
    ]
    for scope in scopes:
        (catalog / scope["path"]).mkdir()
    (catalog / "common/packages.yaml").write_text("packages: {}")
    (catalog / "manifest.yaml").write_text(yaml.safe_dump(dict(system=dict(name="test"), scopes=scopes)))
    reference = tmp_path / "old"
    expected = {}
    for name in ("gcc", package):
        cc = dict(name=name, version="12.5.0" if name == "gcc" else "20.0.0", external={"path": "/site"})
        tool = dict(name="gmake", version="4.4.1", arch=dict(target="x86_64_v3"),
                    dependencies=[dict(hash="cc", parameters=dict(virtuals=["c"]))])
        for lane in ("common", "core", "serial", "mpi-test"):
            path = reference / "environments" / name / lane / "spack.lock"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"concrete_specs": {"cc": cc, "tool": tool}}))
            expected[path.relative_to(reference).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()

    output = tmp_path / "values.yaml"
    env = dict(CSE_HARDENING_SCOPE="closure", CSE_HARDENING_REFERENCE_WORKSPACE=reference,
               CSE_BUILTIN_REPO_PATH=tmp_path, SYSTEM_NAME="test", CATALOG=catalog, BUILD_VALUES=output,
               CSE_SHARED_COMPILER_REF="gcc@12.5.0", CSE_SHARED_COMPILER_SEED_REF="gcc@12.3.0",
               CSE_PLATFORM_COMPILER_REF=provider + "@20.0.0", CSE_PLATFORM_COMPILER_PUBLIC_NAME="Vendor",
               CSE_SHARED_COMPILER_PUBLIC_NAME="GNU", CSE_SHARED_MPI_SOURCE="external",
               CSE_PLATFORM_MPI_SOURCE="external", CSE_SHARED_MPI_REF="test@1", CSE_PLATFORM_MPI_REF="test@1",
               TRIAL_RELEASE="new", BUILD_RELEASE_ROOT=tmp_path, CSE_RESTRICTED_ROOT=tmp_path,
               SPACK_SOURCE="shared", SPACK_VERSION="1.2.2", SPACK_TAG="v1.2.2", SPACK_RUNTIME_MODE="shared",
               SPACK_COMMIT="a" * 40, CSE_TOOLS_ROOT=tmp_path, SPACK_ROOT=tmp_path, BUILDCACHE_URL="file:///cache",
               CSE_GROUP="trial", BUILD_JOBS="1")
    for key, value in env.items():
        monkeypatch.setenv(key, str(value))
    monkeypatch.setattr(VALUES, "approved_builtin_path", lambda *args: (tmp_path, tmp_path))
    monkeypatch.setattr(VALUES, "build_contexts", lambda *args, **kwargs: {})
    monkeypatch.setattr(VALUES, "portable_cpu_target", lambda manifest: ("x86_64_v3", ["cpu"]))
    monkeypatch.setattr(VALUES, "mpi_values", lambda **kwargs: ({}, "mpi"))
    assert VALUES.main() == 0
    values = yaml.safe_load(output.read_text())
    hardening = values["build"]["hardening"]
    assert values["platform"]["compiler"]["name"] == package
    assert hardening["reference_lock_sha256"] == expected
    assert set(hardening["closure_packages"]) == {"gcc", package}
    for name, packages in hardening["closure_packages"].items():
        assert packages["gmake"][0]["compiler"]["name"] == name


def test_closure_inventory_includes_build_only_and_requires_every_lane(tmp_path):
    provider = {"name": "gcc", "version": "12.5.0", "external": {"path": "/usr"}}
    node = {"name": "gmake", "version": "4.4.1", "arch": {"target": "x86_64_v3"},
            "dependencies": [{"hash": "cc", "parameters": {"virtuals": ["c"]}}]}
    for surface in ("gcc", "other"):
        for lane in ("core", "common", "serial", "mpi-x"):
            e = tmp_path / "environments" / surface / lane
            e.mkdir(parents=True)
            (e / "spack.lock").write_text(json.dumps({"concrete_specs": {"cc": provider, "build": node}}))
    packages, digests = VALUES.closure_inventory(tmp_path, {"gcc", "other"})
    assert len(digests) == 8 and "gmake" in packages["gcc"]
    assert len(packages["other"]["gmake"]) == 1
    (tmp_path / "environments/gcc/core/spack.lock").unlink()
    with pytest.raises(VALUES.InputError, match="four environment locks"):
        VALUES.closure_inventory(tmp_path, {"gcc", "other"})


def test_profile_comparison_ignores_volatile_allocation_observations():
    profile = {key: {} for key in COMPARE.SECTIONS}
    profile.update(system={"name": "synthetic"}, schema_version=1,
                   compiler_providers=[{"name": "gcc"}], mpi_providers=[], system_externals=[],
                   node_types={"cpu": {"role": "both", "cpu": {"detected": "x86_64"}, "build_resources": {"count": 4}}})
    new = copy.deepcopy(profile)
    new["node_types"]["cpu"]["build_resources"]["count"] = 16
    assert set(COMPARE.compare(profile, new).values()) == {"MATCH"}
    new["compiler_providers"] = []
    assert COMPARE.compare(profile, new)["compiler_providers"] == "CHANGED"
    new["node_types"] = {}
    assert COMPARE.compare(profile, new)["node_types.cpu"] == "MISSING"


def test_installed_recipe_tests_use_only_selected_root_hashes(tmp_path):
    lock = tmp_path / "spack.lock"
    root, dependency = "a" * 32, "b" * 32
    lock.write_text(json.dumps({"concrete_specs": {root: {}, dependency: {}}, "roots": [
        {"hash": root, "group": "payload"}, {"hash": dependency, "group": "foundation"}]}))
    assert BUILD.package_test_hashes(lock) == [root]
    lock.write_text(json.dumps({"concrete_specs": {dependency: {}}, "roots": [{"hash": dependency, "group": "foundation"}]}))
    with pytest.raises(BUILD.BuildError, match="refusing unscoped test"):
        BUILD.package_test_hashes(lock)


def test_closure_launcher_removes_implicit_fetch_and_provisioning():
    import subprocess
    import yaml
    from test_toolchain_templates import render_text
    setup = yaml.safe_load((PILOT / "site-values.example.yaml").read_text())
    setup["build"]["hardening"] = {"scope": "closure"}
    text = render_text("cse-build.j2", values=setup)
    install = text.split("install_selected() {", 1)[1].split("refresh_environment_modules() {", 1)[0]
    assert "fetch -D" not in install
    assert "--use-buildcache=never" in install
    assert '[ -e "$SPACK_ROOT" ] || provision_spack' not in text
    assert "--source-only" in text
    assert 'readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' in text
    assert 'closure trial installation requires the compute context' not in text
    assert 'note "$CSE_NODE_CONTEXT-context source build' in text
    assert 'note "$CSE_NODE_CONTEXT-context source resume' in text
    assert 'source_fetch_receipt "$environment" check' in install
    assert 'source_fetch_receipt "$REQUESTED_ENVIRONMENT" check' in text
    assert "Supports concretize, fetch, install, and resume" not in text
    assert "verify, fetch, or install" not in text
    guide = render_text("BUILDER-HANDOFF.md.j2", values=setup)
    assert "Closure trial handoff" in guide and "accept either context" in guide
    assert "Team recipe access" in guide and "configs/common/repos.yaml" in guide
    assert "--use-buildcache=never" in guide
    assert subprocess.run(["bash", "-n"], input=text, text=True, capture_output=True).returncode == 0


def test_fetch_receipt_rejects_missing_pending_stale_and_modified_evidence(tmp_path):
    workspace = tmp_path / "workspace"
    path = workspace / "environments/gcc/core"
    path.mkdir(parents=True)
    (path / "spack.yaml").write_text("spack: {}\n")
    lock = path / "spack.lock"
    lock.write_text("{}\n")
    config = workspace / "configs/common/config.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("config: {}\n")
    cache = tmp_path / "cache"
    cache.mkdir()
    def receipt(mode):
        BUILD.fetch_receipt(workspace, "gcc/core", mode, str(cache))
    with pytest.raises(BUILD.BuildError, match="no successful source fetch"):
        receipt("check")
    receipt("begin")
    with pytest.raises(BUILD.BuildError, match="incomplete"):
        receipt("check")
    log = workspace / ".cse-source-fetch/gcc/core/fetch.log"
    log.write_text("synthetic successful fetch\n")
    receipt("complete")
    receipt("check")
    assert json.loads(log.with_name("receipt.json").read_text())["network_isolation_verified"] is False
    lock.write_text('{"updated": true}\n')
    with pytest.raises(BUILD.BuildError, match="does not match"):
        receipt("check")
    receipt("begin")
    log.write_text("synthetic second fetch\n")
    receipt("complete")
    other = workspace / "environments/gcc/serial"
    other.mkdir()
    (other / "spack.lock").write_text("{}\n")
    receipt("check")
    config.write_text("config: {checksum: true}\n")
    with pytest.raises(BUILD.BuildError, match="does not match"):
        receipt("check")
    config.write_text("config: {}\n")
    log.write_text("changed log\n")
    with pytest.raises(BUILD.BuildError, match="changed source fetch evidence"):
        receipt("check")


def test_closure_repo_renders_recorded_cached_checkout():
    import yaml
    from test_toolchain_templates import render_text
    values = yaml.safe_load((PILOT / "site-values.example.yaml").read_text())
    values["build"]["hardening"] = {"scope": "closure"}
    render = yaml.safe_load(render_text("configs/common/repos.yaml.j2", values=values))
    assert render["repos"]["builtin"]["destination"] == values["package_repo"]["local_checkout"]
    assert render["repos"]["builtin"]["commit"] == values["package_repo"]["commit"]


def test_workspace_comparison_distinguishes_flag_hashes_from_new_coordinates(tmp_path):
    compare = load("compare_trial", PILOT / "scripts/compare-trial-workspaces.py")
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    node = {"name": "zlib", "version": "1.3.1", "namespace": "builtin", "parameters": {"cflags": []}}
    a.write_text(json.dumps({"concrete_specs": {"old": node}}))
    updated = copy.deepcopy(node)
    updated["parameters"]["cflags"] = ["-fstack-protector-strong"]
    b.write_text(json.dumps({"concrete_specs": {"new": updated}}))
    delta = compare.graph_delta(a, b)
    assert delta["new_hashes"] == 1 and delta["new_package_coordinates"] == []
    assert delta["non_flag_structure_changed"] is False
    updated["version"] = "1.3.2"
    b.write_text(json.dumps({"concrete_specs": {"new": updated}}))
    assert compare.graph_delta(a, b)["new_package_coordinates"] == [("builtin", "zlib", "1.3.2")]
    for root, body in ((tmp_path / "a", "first"), (tmp_path / "b", "second")):
        file = root / "package-repos/spack_repo/sample/packages/zlib/package.py"
        file.parent.mkdir(parents=True)
        file.write_text(body)
    assert compare.overlay_delta(tmp_path / "a", tmp_path / "b")["changed"] == ["sample/packages/zlib"]


def test_approved_builtin_checkout_checks_identity_without_fetch(tmp_path):
    import subprocess
    repo = tmp_path / "repo"
    repo.mkdir()
    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.invalid")
    origin = "https://example.invalid/packages.git"
    git("remote", "add", "origin", origin)
    builtin = repo / "repos/spack_repo/builtin"
    (builtin / "packages").mkdir(parents=True)
    (builtin / "packages/README").write_text("fixture\n")
    (builtin / "repo.yaml").write_text("repo:\n  namespace: builtin\n  api: v2.0\n")
    (repo / "spack-repo-index.yaml").write_text("repo_index:\n  paths: [repos/spack_repo/builtin]\n")
    git("add", ".")
    git("commit", "-qm", "fixture")
    commit = git("rev-parse", "HEAD")
    assert VALUES.approved_builtin_path(builtin, commit, origin) == (builtin.resolve(), repo.resolve())
    with pytest.raises(VALUES.InputError, match="commit differs"):
        VALUES.approved_builtin_path(builtin, "0" * 40, origin)
    (builtin / "packages/README").write_text("changed\n")
    with pytest.raises(VALUES.InputError, match="unreviewed changes"):
        VALUES.approved_builtin_path(builtin, commit, origin)
