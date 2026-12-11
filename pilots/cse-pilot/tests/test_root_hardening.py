import copy
from pathlib import Path

import pytest
import yaml

from test_toolchain_templates import render, render_text, values


PILOT = Path(__file__).resolve().parents[1]
DATA = {
    name: yaml.safe_load((PILOT / filename).read_text(encoding="utf-8"))
    for name, filename in (("roster", "roster.yaml"), ("hardening", "hardening-policy.yaml"))
}


@pytest.mark.parametrize(
    "compiler,version,fortran",
    [
        ("aocc", "4.1.0", False),
        ("cce", "20.0.0", False),
        ("cce", "21.0.0", False),
        ("intel-oneapi-compilers", "2024.2.1", True),
    ],
)
def test_root_policy_covers_all_eight_manifests(compiler, version, fortran):
    setup = values()
    setup["build"]["hardening"] = {"scope": "roots-only"}
    setup["platform"]["compiler"].update(name=compiler, version=version)
    data = copy.deepcopy(DATA)
    data["roster"]["specs"]["build_tools"].append("gmake@4.4.1")
    for surface_key in ("shared", "platform"):
        surface = setup[surface_key]
        policy = render(
            "configs/surfaces/{}/hardening.yaml.j2".format(surface_key),
            values=setup, data=data,
        )["packages"]
        hdf5 = policy["hdf5"]["require"]
        assert all(" target=x86_64_v3 %" in rule["when"] for rule in hdf5)
        assert any(rule["spec"].startswith("ldflags=") for rule in hdf5)
        assert any(rule["spec"].startswith("fflags=") for rule in hdf5) == (
            surface_key == "shared" or fortran
        )
        assert not any("==" in rule["spec"] for rule in hdf5)
        assert set(policy).isdisjoint({"zlib", "xz", "zstd", "gmake", "ucx", "miniforge3"})
        cmake = policy["cmake"]["require"]
        assert {rule["when"].split()[0] for rule in cmake} == {"@3.31.12", "@4.4.2"}
        assert "openmpi" in policy
        assert ("gcc" in policy) == (surface_key == "shared")
        for kind in ("core", "common", "serial", "mpi"):
            stem = "environments/{{ values." + surface_key + ".compiler.name }}"
            lane = kind if kind != "mpi" else "mpi-{{ values." + surface_key + ".mpi.name }}"
            env = render(stem + "/" + lane + "/spack.yaml.j2", values=setup, data=data)
            assert "../../../configs/surfaces/{}/hardening.yaml".format(surface_key) in env["spack"]["include:"]
            assert env["spack"]["concretizer"]["reuse"] is False
            foundation = next(group["foundation"] for group in env["spack"]["definitions"] if "foundation" in group)
            assert foundation == data["roster"]["specs"]["foundation"]
            if kind != "core":
                assert env["spack"]["specs"][-1]["needs"]


def test_workspaces_without_a_recorded_policy_render_legacy_inputs():
    setup = values()
    # A legacy render has no hardening data available to its verifier.
    data = {"roster": DATA["roster"]}
    for surface in ("shared", "platform"):
        stem = "environments/{{ values." + surface + ".compiler.name }}"
        env = render(stem + "/core/spack.yaml.j2", values=setup, data=data)
        assert all("hardening.yaml" not in path for path in env["spack"]["include:"])
        policy = render(
            "configs/surfaces/{}/hardening.yaml.j2".format(surface), values=setup, data=data,
        )
        assert policy == {"packages": {}}


def test_hardening_follows_the_loadable_build_across_dependency_groups():
    setup = values()
    setup["build"]["hardening"] = {"scope": "roots-only"}
    source = render_text("scripts/verify-lockfiles.py.j2", values=setup, data=DATA)
    namespace = {"__file__": "/trial/scripts/verify-lockfiles.py", "__name__": "test_verifier"}
    exec(compile(source, "verify-lockfiles.py", "exec"), namespace)
    check = namespace["root_hardening_errors"]

    def edge(dag_hash, virtual):
        return {"hash": dag_hash, "parameters": {"virtuals": [virtual]}}

    required = {
        "cflags": ["-fstack-protector-strong", "-D_FORTIFY_SOURCE=2"],
        "ldflags": ["-Wl,-z,relro", "-Wl,-z,now"],
    }
    nodes = {
        "gcc": {"name": "gcc", "version": "12.5.0", "external": {"path": "/usr"}},
        "zlib": {"name": "zlib", "version": "1.3.1", "dependencies": [edge("gcc", "c")]},
        "xz": {"name": "xz", "version": "5.4.6", "dependencies": [edge("gcc", "c")]},
        "zstd": {"name": "zstd", "version": "1.5.6", "dependencies": [edge("gcc", "c")]},
        "core-cmake": {"name": "cmake", "version": "3.31.12", "parameters": copy.deepcopy(required),
                       "dependencies": [edge("gcc", "c")]},
        "other-cmake": {"name": "cmake", "version": "3.31.12", "dependencies": [edge("gcc", "c")]},
        "hdf5": {"name": "hdf5", "version": "1.10.6", "parameters": copy.deepcopy(required),
                 "dependencies": [edge("gcc", "c"), edge("core-cmake", "cmake"), edge("zlib", "zlib-api")]},
        "gmake": {"name": "gmake", "version": "4.4.1", "dependencies": [edge("gcc", "c")]},
        "miniforge": {"name": "miniforge3", "version": "26.9.4-1"},
    }
    foundation = [{"hash": name, "group": "foundation"} for name in ("zlib", "xz", "zstd")]
    serial = {"roots": [
        *foundation,
        {"hash": "core-cmake", "group": "build-tools"},
        {"hash": "gmake", "group": "build-tools"},
        {"hash": "hdf5", "group": "payload"},
    ]}
    core = {"roots": [
        *foundation,
        {"hash": "core-cmake", "group": "core"},
        {"hash": "miniforge", "group": "core-independent"},
    ]}
    graphs = {"gcc/core": (core, {k: v for k, v in nodes.items() if k != "hdf5"}),
              "gcc/serial": (serial, nodes)}
    assert check(graphs) == []

    for name in ("zlib", "xz", "zstd", "gmake", "other-cmake"):
        nodes[name]["parameters"] = copy.deepcopy(required)
    nodes["hdf5"]["parameters"]["cflags"] = []
    nodes["hdf5"]["dependencies"][-1] = edge("zstd", "zlib-api")
    errors = check(graphs)
    for coordinate in ("zlib@1.3.1", "xz@5.4.6", "zstd@1.5.6", "gmake@4.4.1", "(other-c)"):
        assert any(
            coordinate in error and "outside a user-loadable source build" in error
            for error in errors
        )
    assert any("hdf5@1.10.6" in error and "missing cflags" in error for error in errors)
    assert any("must use the lane's Foundation zlib" in error for error in errors)


def test_closure_policy_renders_named_transitive_rules():
    setup = values()
    setup["build"]["hardening"] = {"scope": "closure", "closure_packages": {
        setup["shared"]["compiler"]["name"]: {"gmake": [{
            "version": "4.4.1", "target": "x86_64_v3",
            "compiler": {"name": "gcc", "version": "12.5.0"},
        }]},
    }}
    policy = render("configs/surfaces/shared/hardening.yaml.j2", values=setup, data=DATA)["packages"]
    assert "gmake" in policy and "all" not in policy
    assert any(rule["spec"].startswith("cflags=") for rule in policy["gmake"]["require"])
    ns = {"__file__": "/trial/scripts/verify-lockfiles.py", "__name__": "test_verifier"}
    exec(compile(render_text("scripts/verify-lockfiles.py.j2", values=setup, data=DATA), "verifier", "exec"), ns)
    nodes = {"cc": {"name": "gcc", "version": "12.5.0", "external": {"path": "/usr"}},
             "tool": {"name": "gmake", "version": "4.4.1", "dependencies": [{"hash": "cc", "parameters": {"virtuals": ["c"]}}]}}
    check = ns["root_hardening_errors"]
    graph = {"gcc/core": ({"roots": []}, nodes)}
    assert any("missing cflags" in err for err in check(graph))
    nodes["tool"]["parameters"] = {"cflags": ["-fstack-protector-strong", "-D_FORTIFY_SOURCE=2"],
                                     "ldflags": ["-Wl,-z,relro", "-Wl,-z,now"]}
    assert check(graph) == []
