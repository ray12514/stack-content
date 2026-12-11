#!/usr/bin/env python3
"""Read-only checks for the Blueback closure trial. Run in a saved session."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys

import yaml


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    data = yaml.safe_load(path.read_bytes())
    require(isinstance(data, dict), f"expected mapping in {path}")
    return data


def digest(root):
    result = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        result.update(path.relative_to(root).as_posix().encode() + b"\0")
        result.update(path.read_bytes() + b"\0")
    return "sha256:" + result.hexdigest()


def locks(root, values):
    paths = {}
    for surface in ("shared", "platform"):
        config = values[surface]
        name = config["compiler"]["name"]
        for lane in ("core", "common", "serial", "mpi-" + config["mpi"]["name"]):
            rel = f"environments/{name}/{lane}/spack.lock"
            raw = (root / rel).read_bytes()
            data = json.loads(raw)
            require(data["roots"] and data["concrete_specs"], f"empty lock {rel}")
            require(all(r["hash"] in data["concrete_specs"] for r in data["roots"]),
                    f"unresolved root in {rel}")
            paths[rel] = hashlib.sha256(raw).hexdigest()
    require(len(paths) == 8 and set(paths) == {
        p.relative_to(root).as_posix() for p in root.glob("environments/*/*/spack.lock")
    }, "expected exactly the eight recorded Blueback locks")
    return paths


def baseline(root, catalog, fallback):
    manifest = read(root / "workspace-manifest.yaml")
    require(manifest["catalog"]["system"] == "blueback", "wrong baseline system")
    hashes = manifest["input_digests"]
    require((catalog / "manifest.yaml").is_file() and digest(catalog) == hashes["catalog"],
            "catalog digest mismatch, try the retained workspace/catalog snapshot")
    record = root / "inputs/cse-trials-build-values.yaml"
    options = [record, Path(manifest["values"]), fallback]
    for path in options:
        if path.is_absolute() and path.is_file() and (
            "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() == hashes["values"]
        ):
            values = read(path)
            break
    else:
        raise ValueError("restore values matching workspace-manifest.yaml from retained inputs")
    require(values["system"]["name"] == "blueback" and values["workspace"]["role"] == "build"
            and values["release"] == root.name, "wrong baseline system, role or release")
    require(values["shared"]["compiler"]["name"] == "gcc" and
            values["platform"]["compiler"]["name"] == "cce", "review unexpected compiler pair")
    for key in ("shared", "platform"):
        mpi = values[key]["mpi"]
        require(mpi["name"] == "cray-mpich" and mpi["source"] == "external",
                "review unexpected MPI selection")
    return values, locks(root, values), path


def selected(values):
    result = {"architecture": values["architecture"], "catalog_scopes": values["catalog_scopes"]}
    for key in ("shared", "platform"):
        for item in ("compiler", "mpi", "catalog_scopes"):
            result[key + "." + item] = values[key][item]
    for section, keys in (("spack", ("source", "version", "commit")),
                          ("package_repo", ("git", "commit"))):
        for field in keys:
            result[section + "." + field] = values[section][field]
    return result


def compare(old, new, root, hashes):
    a, b = selected(old), selected(new)
    changes = [k for k in a if a[k] != b[k]]
    for key in changes:
        print(key, "retained", a[key], "candidate", b[key], file=sys.stderr)
    require(not changes, "review selection drift before initialization")
    hardening = new["build"]["hardening"]
    require(hardening["scope"] == "closure" and
            Path(hardening["reference_workspace"]).resolve() == root.resolve() and
            hardening["reference_lock_sha256"] == hashes, "wrong hardening inputs")
    require(all(hardening["closure_packages"][key] for key in ("gcc", "cce")),
            "missing closure requirements")
    require(new["release"] != old["release"], "reuse of old release")
    for key in ("install_tree", "views_root", "modules_root"):
        a, b = Path(old["paths"][key]).resolve(), Path(new["paths"][key]).resolve()
        require(a != b and a not in b.parents and b not in a.parents, f"overlapping {key}")


def selections(values):
    env = {"CSE_CPU_TARGET": values["architecture"]["target"],
           "BUILD_JOBS": values["build_jobs"]}
    for side in ("shared", "platform"):
        entry = values[side]
        prefix = "CSE_" + side.upper()
        for kind in ("compiler", "mpi"):
            comp = entry[kind]
            env[prefix + "_" + kind.upper() + "_REF"] = f"{comp['name']}@{comp['version']}"
        env[prefix + "_COMPILER_PUBLIC_NAME"] = entry["compiler"]["public_name"]
        env[prefix + "_MPI_SOURCE"] = entry["mpi"]["source"]
    seed = values["shared"]["compiler"]["build_with"]
    env["CSE_SHARED_COMPILER_SEED_REF"] = f"{seed['name']}@{seed['version']}"
    for name in ("login", "compute"):
        env["CSE_" + name.upper() + "_NODE_TYPE"] = values["build"]["contexts"][name]["node_type"]
    for key, value in env.items():
        require(value is not None and str(value).strip(), "missing " + key)
        print("export " + key + "=" + shlex.quote(str(value)))


def process_check():
    # Use a short-lived child, never a package build or site job.
    helper = Path(__file__).resolve().parents[2] / "pilots/cse-pilot/templates/scripts/overlay-recovery.py"
    members = runpy.run_path(str(helper))["session_members"]
    with subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                          start_new_session=True, stdin=subprocess.PIPE) as child:
        try:
            require(child.pid in (members(child.pid) or ()), "cannot observe child session")
        finally:
            child.communicate(timeout=15)
        require(members(child.pid) == set(), "cannot confirm child exit")
    subprocess.run([sys.executable, "-c",
                    "import multiprocessing as m; p=m.Process(target=print,args=('worker OK',)); "
                    "p.start(); p.join(15); raise SystemExit(1 if p.exitcode is None else p.exitcode)"],
                   timeout=30, check=True)
    print("Child session observation and worker startup passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("process-check", "inspect", "selections", "compare", "finish"))
    args = parser.parse_args()
    if args.action == "process-check":
        process_check()
        return
    env = os.environ
    root = Path(env["BASELINE_WORKSPACE"])
    old, hashes, path = baseline(root, Path(env["CATALOG"]), Path(env["BASELINE_VALUES"]))
    if args.action == "selections":
        selections(old)
        return
    print("Verified baseline catalog, eight locks and values at", path)
    if args.action == "inspect":
        print(yaml.safe_dump(selected(old), sort_keys=False))
        return
    new = read(Path(env["BUILD_VALUES"]))
    compare(old, new, root, hashes)
    require(new["release"] == env["TRIAL_RELEASE"], "session and candidate release differ")
    print("Provider, architecture, scope, Spack and recipe selections match.")
    if args.action == "finish":
        workspace = Path(env["BUILD_WORKSPACE"])
        manifest = read(workspace / "workspace-manifest.yaml")
        require(manifest["input_digests"]["values"] == "sha256:" + hashlib.sha256(
            Path(env["BUILD_VALUES"]).read_bytes()).hexdigest(), "values changed since render")
        require(digest(workspace / "catalog") == digest(Path(env["CATALOG"])),
                "candidate catalog differs")
        for rel, sha in sorted(locks(workspace, new).items()):
            if rel.endswith("/core/spack.lock"):
                lock = json.loads((workspace / rel).read_bytes())
                versions = {node["version"] for node in lock["concrete_specs"].values()
                            if node["name"] == "miniforge3"}
                require(versions == {"26.9.4-1"}, "unexpected Miniforge in " + rel)
            print(sha, rel)
        print("8/8 candidate locks present. Both Core locks select Miniforge 26.9.4-1.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, subprocess.SubprocessError) as exc:
        sys.exit(f"Blueback check stopped: {exc}")
