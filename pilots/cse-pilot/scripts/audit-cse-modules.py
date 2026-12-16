"""Read-only audit of CSE package Tcl dependencies against actual Trial 002 locks."""
import argparse
import json
from pathlib import Path
import re
import sys

import yaml


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def runtime(node):
    for edge in node.get("dependencies", []):
        kinds = edge.get("parameters", {}).get("deptypes", edge.get("type"))
        require(isinstance(kinds, list), "Missing dependency types for " + node["name"])
        if {"link", "run"}.intersection(kinds):
            yield edge["hash"]


def chain(key, nodes, exposed):
    """Return the exact NetCDF-C and HDF5 providers, following direct link/run edges."""
    seen = []
    while nodes[key]["name"] in ("netcdf-cxx4", "netcdf-fortran", "netcdf-c"):
        name = "hdf5" if nodes[key]["name"] == "netcdf-c" else "netcdf-c"
        choices = [d for d in runtime(nodes[key]) if nodes[d]["name"] == name]
        require(len(choices) == 1 and choices[0] in exposed,
                f"{key} needs one matching {name} module root by hash, found {choices}")
        key = choices[0]
        seen.append(key)
    return seen


def audit(lock, directory, lane):
    nodes = lock["concrete_specs"]
    exposed = [root["hash"] for root in lock["roots"]
               if root.get("group") in ("core", "core-independent", "payload")]
    require(exposed and len(exposed) == len(set(exposed)), "Missing or duplicate visible roots")
    files = {}
    chains = {}
    for key in exposed:
        spec = nodes[key]
        name, version = spec["name"], str(spec["version"])
        deps = chain(key, nodes, exposed)
        if name == "netcdf-cxx4":
            version += "-netcdf{}-hdf5{}".format(*(nodes[k]["version"] for k in deps))
        if deps:
            nc = key if name == "netcdf-c" else deps[0]
            h5 = deps[-1]
            pair = str(nodes[nc]["version"]), str(nodes[h5]["version"])
            require(pair in {("4.9.2", "1.10.6"), ("4.10.0", "2.1.0")}, "Unexpected chain " + str(pair))
            if name == "netcdf-fortran":
                require({"4.6.0": "4.9.2", "4.6.2": "4.10.0"}.get(version) == pair[0],
                        "NetCDF-Fortran binding mismatch")
            for node in (nc, h5):
                require(nodes[node]["parameters"]["mpi"] == lane.startswith("mpi-"),
                        "Wrong MPI variant for " + node)
            chains[key] = deps
        module = f"cse/{name}/{version}"
        require(re.fullmatch(r"cse/[A-Za-z0-9_+-][\w.+-]*/[A-Za-z0-9][\w.+-]*", module),
                "Unsafe module projection " + module)
        require(module not in files.values(), "Projection collision at " + module)
        files[key] = module
    if lane == "serial" or lane.startswith("mpi-"):
        require(len(chains) == 6, "Expected six NetCDF modules in " + lane)
    for root in ("zlib", "xz", "zstd"):
        require(not (directory / "cse" / root).exists(), "Unexpected Foundation module " + root)
    records = []
    for key, name in files.items():
        path = directory / name
        require(path.is_file(), "Missing module " + name)
        lines = path.read_text().splitlines()
        loads = [line.split()[1] for line in lines if line.strip().startswith("depends-on ")]
        expected = {files[k] for k in runtime(nodes[key]) if k in files}
        require(sorted(loads) == sorted(expected),
                f"{name} expects {sorted(expected)}, emitted {loads}")
        if key in chains or nodes[key]["name"] == "hdf5":
            require("conflict cse/" + nodes[key]["name"] in [line.strip() for line in lines],
                    "Missing version conflict for " + name)
        records.append(dict(module=name, hash=key, direct=loads,
                            chain=[dict(module=files[d], hash=d) for d in chains.get(key, [])]))
    return records


def report(workspace):
    result = {}
    for file in sorted(workspace.glob("environments/*/*/spack.lock")):
        family, lane = file.parts[-3:-1]
        rel = family + "/" + lane
        policy = workspace / "configs/environments" / rel / "modules.yaml"
        config = yaml.safe_load(policy.read_text())["modules"]["default"]
        directory = Path(config["roots"]["tcl"])
        require(directory.is_absolute() and directory.parts[-2:] == (family, lane), "Wrong Tcl root " + rel)
        try:
            result[rel] = audit(json.loads(file.read_bytes()), directory, lane)
        except ValueError as exc:
            raise ValueError(rel + " | " + str(exc)) from exc
    families = {name.split("/")[0] for name in result}
    require(len(result) == 8 and len(families) == 2, "Expected both surfaces and all eight environments")
    for family in families:
        kinds = {k.split("/")[1].split("-")[0] for k in result if k.startswith(family + "/")}
        require(kinds == {"core", "common", "serial", "mpi"}, "Incomplete lanes for " + family)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    try:
        print(json.dumps(report(parser.parse_args().workspace), indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, IndexError, yaml.YAMLError) as exc:
        sys.exit("HOLD — module dependencies | " + str(exc))
