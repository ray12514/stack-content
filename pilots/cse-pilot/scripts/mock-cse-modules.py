"""Offline CSE module model. Only synthetic inputs and a new private output tree."""
import argparse
import hashlib
import runpy
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from jinja2 import Environment, FileSystemLoader, StrictUndefined
import yaml

PILOT = Path(__file__).resolve().parents[1]
ROSTER = yaml.safe_load((PILOT / "roster.yaml").read_text())
ACTIVATION = runpy.run_path(str(PILOT / "scripts/create-build-values.py"))
SITES = {"blueback": ("cce", "21.0.0", "CCE", "9.1.0"),
         "fran": ("cce", "20.0.0", "CCE", "9.0.1"),
         "raider": ("aocc", "4.1.0", "AOCC", None),
         "wheat": ("intel-oneapi-compilers", "2024.2.1", "Intel", None)}
AUDIT = runpy.run_path(str(PILOT / "scripts/audit-cse-modules.py"))["audit"]
ENGINE = Environment(loader=FileSystemLoader(PILOT / "templates"), undefined=StrictUndefined,
                     trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)


def yaml_scalar(value):
    text = yaml.safe_dump(value, default_flow_style=True, sort_keys=False, width=4096).strip()
    return text.removesuffix("\n...")


ENGINE.filters.update(yaml_scalar=yaml_scalar, yaml_flow=json.dumps)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as stream:
        stream.write(text)


def render(template, v):
    return ENGINE.get_template(template).render(values=v, data={"roster": ROSTER})


def settings(site, out):
    compiler, version, title, cray = SITES[site]
    v = yaml.safe_load((PILOT / "site-values.example.yaml").read_text())
    v["system"]["name"] = site
    v["release"] = site + "-mock"
    v["build"]["hardening"]["scope"] = "closure"
    v["paths"].update(views_root=str(out / "views"), modules_root=str(out / "modules"))
    v["shared"]["compiler"]["public_name"] = "init-GCC"
    external = "mock/" + compiler
    v["platform"]["compiler"].update(name=compiler, version=version, public_name="init-" + title,
                                    modules=[external])
    for side in ("shared", "platform"):
        driver = v[side]["compiler"]
        driver["commands"] = ACTIVATION["compiler_activation_commands"](driver["name"], driver["modules"])
    if cray:
        provider = "cray-mpich/" + cray
        put(out / "modules/entrances" / provider, "#%Module1.0\n")
        for side in ("shared", "platform"):
            v[side]["mpi"].update(name="cray-mpich", version=cray, source="external",
                                  modules=[external, provider], commands=ACTIVATION["mpi_activation_commands"]("cray-mpich"),
                                  provider_constraint="cray-mpich@" + cray)
            v[side]["catalog_scopes"]["mpi"] = "scopes/mock/mpi"
        prefix = str(out / "mock-mpich")
        v["shared"]["mpi"]["consumer"] = dict(
            prefix=prefix, runtime_environment=dict(prepend_path={}),
            wrappers={k: prefix + "/bin/" + exe for k, exe in
                      zip(("c", "cxx", "fortran", "fortran90", "fortran77"),
                          ("mpicc", "mpicxx", "mpifort", "mpif90", "mpif77"))},
            wrapper_provider="mock", status="validation-only")

    for name in v["platform"]["compiler"]["modules"]:
        put(out / "modules/entrances" / name, "#%Module1.0\n")
    return v


def foundation(out, family, policy):
    base = Path(policy["root"])
    check(policy == dict(root=str(out / "views" / family / "foundation"), link="roots",
                         group="foundation", link_type="symlink"), "Foundation projection drift")
    sources = []
    for role, header, lib in zip(ROSTER["specs"]["foundation"], ("zlib.h", "lzma.h", "zstd.h"),
                                 ("z", "lzma", "zstd")):
        prefix = out / "fake" / family / role
        for rel in ("include/" + header, ("lib64/" if lib == "z" else "lib/") + "lib" + lib + ".so",
                    "bin/" + lib, "share/man/man1/" + lib + ".1", "lib/pkgconfig/" + lib + ".pc"):
            put(prefix / rel, "synthetic " + role)
        sources.append((str(prefix), ""))
    merge = MultiPrefixMerger(sources, dir_symlink_optimization=True)
    check(not merge.file_conflicts and not merge.fatal_conflicts, "unexpected merge conflict")
    for dst in merge.directories:
        (base / dst).mkdir(parents=True, exist_ok=True)
    for rel, (source, src) in merge.files.items():
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(Path(source) / src)
    for prefix, _ in sources:
        for leaf in Path(prefix).rglob("*"):
            if leaf.is_file():
                check((base / leaf.relative_to(prefix)).samefile(leaf), "merged file mismatch")
    put(Path(sources[0][0]) / "bin/collision", "a")
    put(Path(sources[1][0]) / "bin/collision", "b")
    check(MultiPrefixMerger(sources).file_conflicts, "duplicate not detected")
    for prefix, _ in sources[:2]:
        (Path(prefix) / "bin/collision").unlink()


def parse(text):
    part = re.match(r"([a-z0-9-]+)(?:@([0-9a-zA-Z.-]+))?", text)
    return part[1], part[2] or "0.0.mock"


def graph(text):
    name, version = parse(text)
    spec = Spec(name + "@=" + version)
    # The roster specifies the approved transitive chains. Model their direct API edges.
    direct = {"netcdf-cxx4": "netcdf-c", "netcdf-fortran": "netcdf-c", "netcdf-c": "hdf5"}
    if name in direct:
        _, sep, rest = text.partition("^" + direct[name] + "@")
        check(sep, "missing pinned dependency of " + text)
        spec.add_dependency_edge(graph(direct[name] + "@" + rest), depflag=dt.LINK, virtuals=())
    return spec


def package(template, config, text, view, seen):
    spec = graph(text)
    policy = config["tcl"]
    check(parse(text) in [parse(x) for x in policy["include"]], "module include missing " + text)
    def name(s):
        return s.format(get_projection(policy["projections"], s))
    filename = Path(config["roots"]["tcl"]) / name(spec)
    deps = [name(d) for d in dependencies(spec, policy["all"]["autoload"])]
    conflicts = [spec.format(item) for item in policy["all"].get("conflict", [])]
    if view:
        path = Path(view["root"]) / spec.format(get_projection(view["projections"], spec))
        check(path not in seen and path.relative_to(view["root"]).as_posix() == name(spec)[4:],
              "view collision or inconsistent module projection for " + text)
        seen.add(path)
        put(path / "mock-package", text)
    put(filename, template.render(timestamp="synthetic", spec=dict(name=spec.name, version=str(spec.version),
        short_spec=text, target="mock"), autoload=deps, prerequisites=[], conflicts=conflicts,
        environment_modifications=[], has_manpath_modifications=False))
    return name(spec), deps


def simulate(template, site, out, tcl):
    v = settings(site, out)
    rows = []
    for side in ("shared", "platform"):
        surface = v[side]
        family = surface["compiler"]["name"]
        entry = "cse/" + surface["compiler"]["public_name"]
        pattern = "{{ values." + side + ".compiler.name }}"
        put(out / "modules/entrances" / entry,
            render("modulefiles/cse/{{ values." + side + ".compiler.public_name }}.j2", v))
        for lane in ("Serial", "MPI"):
            put(out / "modules" / family / "lanes" / lane,
                render("modulefiles/" + pattern + "/lanes/" + lane + ".j2", v))
        for kind in ("core", "common", "serial", "mpi"):
            lane = "mpi-" + surface["mpi"]["name"] if kind == "mpi" else kind
            folder = pattern + "/" + ("mpi-{{ values." + side + ".mpi.name }}" if kind == "mpi" else kind)
            manifest = render("environments/" + folder + "/spack.yaml.j2", v)
            policy = render("configs/environments/" + folder + "/modules.yaml.j2", v)
            put(out / "render" / family / lane / "spack.yaml", manifest)
            put(out / "render" / family / lane / "modules.yaml", policy)
            body = yaml.safe_load(manifest)["spack"]
            modules = yaml.safe_load(policy)["modules"]
            definitions = {k: x for d in body["definitions"] for k, x in d.items()}
            check(definitions["foundation"] == ROSTER["specs"]["foundation"], "roster mismatch")
            if kind == "core":
                foundation(out, family, body["view"]["foundation"])
            for producer in ("compiler_producer", "mpi_producer"):
                if producer in modules:
                    cfg = modules[producer]
                    package(template, cfg, cfg["tcl"]["include"][0], body["view"][cfg["use_view"]], set())
            seen = set()
            requests = []
            for key, group in [("default", "core" if kind == "core" else "payload"),
                               ("core_independent", "core_independent")]:
                if key not in modules:
                    continue
                cfg = modules[key]
                check(cfg["tcl"]["exclude"] == ["@:"] and cfg["tcl"]["exclude_implicits"],
                      "implicit package module exposure")
                check(all(parse(x)[0] not in ("zlib", "xz", "zstd") for x in cfg["tcl"]["include"]),
                      "Foundation leaked into modules")
                check(definitions[group] == ROSTER["specs"][kind if key == "default" else group], "group mismatch")
                for text in definitions[group]:
                    view = body["view"].get(cfg.get("use_view"))
                    name, deps = package(template, cfg, text, view, seen)
                    requests.append((name, text, deps))
            keys = {mod: hashlib.sha256((site + family + lane + mod).encode()).hexdigest()
                    for mod, _, _ in requests}
            group = "core" if kind == "core" else "payload"
            lock = {"roots": [], "concrete_specs": {}}
            for mod, text, deps in requests:
                n, ver = parse(text)
                lock["roots"].append(dict(hash=keys[mod], group="core-independent" if n == "miniforge3" else group))
                lock["concrete_specs"][keys[mod]] = dict(name=n, version=ver, parameters=dict(mpi=kind == "mpi"),
                    dependencies=[dict(hash=keys[d], parameters=dict(deptypes=["link"])) for d in deps])
            put(out / "render" / family / lane / "synthetic-graph.json", json.dumps(lock, indent=2))
            AUDIT(lock, out / "modules" / family / lane, lane)
            for requested, text, deps in requests:
                selector = {"serial": "Serial", "mpi": "MPI"}.get(kind, "base")
                nc = re.search(r"netcdf-c@([0-9.]+)", text)
                h = re.search(r"\^hdf5@([0-9.]+)", text)
                expected = "cse/hdf5/" + h[1] if h else "-"
                parent = "cse/netcdf-c/" + nc[1] if nc else "-"
                wrong = ["-"]
                if h:
                    check({"4.9.2": "1.10.6", "4.10.0": "2.1.0"}[nc[1]] == h[1], "wrong HDF5")
                    wrong.append("cse/hdf5/" + ("2.1.0" if h[1] == "1.10.6" else "1.10.6"))
                for clash in wrong:
                    result = subprocess.run([tcl, str(PILOT / "scripts/mock-load.tcl"),
                        str(out / "modules/entrances"), entry, str(out / "views" / family / "foundation"),
                        selector, requested, expected, parent, clash], env={"PATH": "/usr/bin:/bin"},
                        text=True, capture_output=True)
                    check(result.returncode == 0, f"{site} {family} {lane} {requested} {clash}: {result.stderr}")
                    if clash == "-":
                        rows.append(dict(site=site, compiler=family, lane=lane, request=requested,
                                         direct=deps, loaded=result.stdout.strip().split()))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spack-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    out = args.output.resolve()
    check(not any(x.isspace() for x in str(out)), "choose a scratch path without spaces")
    out.mkdir(parents=True, exist_ok=False)
    os.environ.update(GIT_ALLOW_PROTOCOL="file", SPACK_DISABLE_LOCAL_CONFIG="true", SPACK_USER_CACHE_PATH=str(out / "cache"))
    sys.path.insert(0, str(args.spack_root.resolve() / "lib/spack"))
    import spack
    check(str(spack.spack_version) == "1.2.2", "use the approved Spack 1.2.2 checkout")
    import spack.repo
    # Never let abstract spec lookups initialize the builtin recipe checkout.
    spack.repo.PATH = spack.repo.RepoPath()
    from spack import deptypes as dt, tengine
    from spack.spec import Spec
    from spack.projections import get_projection
    from spack.modules.common import dependencies
    from spack.filesystem_view import MultiPrefixMerger
    template = tengine.make_environment_from_dirs(
        (str(args.spack_root / "share/spack/templates"),)).get_template("modules/modulefile.tcl")
    tcl = shutil.which("tclsh")
    check(tcl, "tclsh is required")
    rows = []
    print("Synthetic output", out, flush=True)
    for site in SITES:
        rows.extend(simulate(template, site, out / site, tcl))
    put(out / "loads.json", json.dumps(rows, indent=2))
    print("PASS", len({(r["site"], r["compiler"], r["lane"]) for r in rows}), "environments",
          len(rows), "loads", sum(r["request"].startswith("cse/netcdf-") for r in rows), "negative loads")
