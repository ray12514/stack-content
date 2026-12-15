"""Prepare and verify the constrained GCC bootstrap retry for Blueback Trial 002."""
import json
import os
from pathlib import Path
import runpy
import sys

import yaml

HERE = Path(__file__).resolve().parent
PILOT = HERE.parents[1] / "pilots/cse-pilot"
checks = runpy.run_path(str(HERE / "check-restart.py"))
require, read = checks["require"], checks["read"]
POLICY = read(PILOT / "hardening-policy.yaml")
LANES = ("core", "common", "serial", "mpi-cray-mpich")
NAMES = {"automake", "mpfr", "mpc", "gmp", "zlib", "zstd", "gcc"}


def label(node):
    return node["name"] + "@" + str(node["version"])


def flags(languages):
    result = {}
    for lang in ("c", "cxx"):
        if lang in languages:
            result[lang + "flags"] = [POLICY["stack_protector"], POLICY["fortify"]]
    if "fortran" in languages:
        result["fflags"] = [POLICY["stack_protector"]]
    result["ldflags"] = POLICY["linker"]
    return result


def spec(languages):
    return " ".join(key + '="' + " ".join(tokens) + '"' for key, tokens in flags(languages).items())


def inspect(lock, seed, managed, inventory, target, *, repaired):
    nodes = lock["concrete_specs"]
    roots = [r["hash"] for r in lock["roots"] if r.get("group") == "compiler"]
    require(len(roots) == 1 and label(nodes[roots[0]]) == managed, "Check managed GCC producer")
    seen, pending, selected = set(), roots[:], {}
    while pending:
        h = pending.pop()
        if h in seen:
            continue
        seen.add(h)
        node = nodes[h]
        edges = node.get("dependencies", [])
        pending.extend(e["hash"] for e in edges)
        name = node["name"]
        if name not in NAMES or node.get("external"):
            continue
        providers = {lang: nodes[e["hash"]] for e in edges
                     for lang in e.get("parameters", {}).get("virtuals", [])
                     if lang in ("c", "cxx", "fortran")}
        if not any(p.get("external") for p in providers.values()):
            continue
        require(name not in selected and "c" in providers, "Ambiguous bootstrap node " + name)
        for compiler in providers.values():
            ext = compiler.get("external") or {}
            require(label(compiler) == seed["spec"] and
                    str(ext.get("path") or ext.get("prefix") or "").rstrip("/") == seed["prefix"] and
                    (not ext.get("modules") or ext["modules"] == seed["modules"]),
                    "Unapproved compiler for " + name)
        version = str(node["version"])
        require(node["arch"]["target"] == target and any(
            e["version"] == version and e["target"] == target for e in inventory[name]),
            "Unreviewed version or target for " + name)
        if repaired:
            for kind, tokens in flags(providers).items():
                require(set(tokens) <= set(node["parameters"].get(kind, [])),
                        name + " still missing " + kind + ". Preserve retry evidence.")
        selected[name] = dict(version=version, target=target, flags=spec(providers))
    require(set(selected) == NAMES, "Expected the seven reviewed bootstrap nodes")
    return selected


def plan(root, values, seed, lanes, *, repaired=False):
    compiler = values["shared"]["compiler"]
    hardening = values["build"]["hardening"]
    require(values["system"]["name"] == "blueback" and values["release"] == "blueback-trial-002"
            and hardening["scope"] == "closure" and label(compiler) == "gcc@12.5.0"
            and label(compiler["build_with"]) == seed["spec"] == "gcc@12.3" and seed["prefix"],
            "Unexpected trial or GCC identities")
    result = None
    for lane in lanes:
        path = root / "environments/gcc" / lane / "spack.lock"
        require(path.is_file() and not path.is_symlink(), "Missing or linked GCC lock in " + lane)
        selected = inspect(json.loads(path.read_bytes()), seed, label(compiler),
                           hardening["closure_packages"]["gcc"], values["architecture"]["target"],
                           repaired=repaired)
        require(result is None or result == selected, "Bootstrap coordinates differ between GCC lanes")
        result = selected
    return dict(producer_flags=" " + result.pop("gcc")["flags"], dependencies=result)


def write_once(path, data):
    require(not path.is_symlink(), "Unexpected recovery symlink")
    if not path.exists():
        with path.open("xb") as out:
            out.write(data)
    require(path.read_bytes() == data, "Recovery inputs differ from the recorded attempt")


def main():
    mode = sys.argv[1]
    run = Path(os.environ["BB_RUN"])
    original = Path(os.environ["SEED_ORIGINAL"])
    workspace = Path(os.environ["BUILD_WORKSPACE"])
    values_path = Path(os.environ["BUILD_VALUES"])
    values = read(Path(os.environ["SEED_VALUES"]))
    receipt = json.loads((run / "refresh.json").read_bytes())
    seed = receipt["gcc_seed"]
    require(receipt["status"] == "READY" and receipt["catalog_release"] == "blueback-catalog-002",
            "Review the approved catalog")
    hashes = checks["locks"](original, values)
    correction = plan(original, values, seed, LANES)
    values["build"]["hardening"]["seed_recovery"] = correction
    record = dict(original_workspace=str(original), original_locks=hashes,
                  source_commit=os.environ["BB_COMMIT"], seed=seed["spec"],
                  correction=correction, workspace=str(workspace))
    write_once(values_path.parent / "bootstrap.json", json.dumps(record, sort_keys=True, indent=2).encode())
    write_once(values_path, yaml.safe_dump(values, sort_keys=False).encode())
    if mode == "prepare":
        print("Verified original eight locks and approved seed. Prepared six rules and explicit producer flags.")
        return
    require(mode in ("core", "all"), "Unknown verification stage")
    lanes = ("core",) if mode == "core" else LANES
    require(plan(workspace, values, seed, lanes, repaired=True) == correction,
            "Compiler, dependency version, language or target changed during recovery")
    print("GCC bootstrap hardening verified for seven nodes in", len(lanes), "lane(s).")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, yaml.YAMLError) as error:
        sys.exit(f"STOP — bootstrap recovery {sys.argv[1]} failed. {error}")
