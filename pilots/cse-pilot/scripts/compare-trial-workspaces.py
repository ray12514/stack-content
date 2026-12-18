#!/usr/bin/env python3
"""Review retained-versus-candidate overlay and lock changes locally.

All output stays at the operator-selected evidence location. A changed DAG
hash alone is not evidence of a different source archive. No input is edited.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def normalized(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def overlay_packages(workspace):
    base = workspace / "package-repos/spack_repo"
    if not base.is_dir():
        raise ValueError("workspace overlay repository tree is missing")
    result = {}
    for recipe in sorted(base.glob("*/packages/*/package.py")):
        package = recipe.parent
        files = {}
        for path in sorted(package.rglob("*")):
            if path.is_symlink():
                raise ValueError("symlink in a recipe directory requires review")
            if path.is_file() and "__pycache__" not in path.parts:
                files[path.relative_to(package).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        result[package.relative_to(base).as_posix()] = files
    return result


CMAKE_KEY = "cse_trials/packages/cmake"
CMAKE_BASE = "c31c93eb044d1ad47d2dc6545ebe83c389c3405934ffcc2dadf9a75f73c610d0"
CMAKE_RAIDER = "2f4635a8e9aebd3356c04b97ba8f70bbf8a24b98caa1604adcbe7696af68778b"
CMAKE_SHARED = "6eb5d65deffe355dd9b84496ce1c93a32d95f965269e2b326ef4b00838b1bc5e"


def reviewed_cmake_update(retained, candidate):
    """Admit only the exact CSE transition, including complete file membership."""
    return (retained.get(CMAKE_KEY) in ({"package.py": CMAKE_BASE}, {"package.py": CMAKE_RAIDER})
            and candidate.get(CMAKE_KEY) == {"package.py": CMAKE_SHARED})


def overlay_delta(old, new):
    a, b = overlay_packages(old), overlay_packages(new)
    return {"retained_only": sorted(a.keys() - b.keys()),
            "candidate_only": sorted(b.keys() - a.keys()),
            "changed": sorted(key for key in a.keys() & b.keys() if a[key] != b[key]),
            "unchanged": sorted(key for key in a.keys() & b.keys() if a[key] == b[key])}


def concrete_nodes(path):
    document = json.loads(path.read_text())
    nodes = document.get("concrete_specs")
    if not isinstance(nodes, dict) or not nodes:
        raise ValueError("missing concrete specs in selected lock")
    return nodes


def coordinate(node):
    return (node.get("namespace", ""), node["name"], str(node["version"]))


def identity_without_flags(node):
    flags = {"cflags", "cxxflags", "fflags", "cppflags", "ldflags", "ldlibs"}
    params = {key: value for key, value in node.get("parameters", {}).items() if key not in flags}
    return {"coordinate": coordinate(node), "arch": node.get("arch"),
            "parameters": params, "external": node.get("external")}


def structure(node, nodes):
    # Include dependency variants and provider coordinates as well as edge types.
    # A DAG may retain identical package names but select a different producer.
    edges = [(identity_without_flags(nodes[edge["hash"]]), edge.get("parameters", {}))
             for edge in node.get("dependencies", [])]
    return normalized({"node": identity_without_flags(node), "edges": sorted(edges, key=normalized)})


def requires_language_review(node):
    if node.get("external") or node.get("name") == "miniforge3":
        return False
    return not any(set(edge.get("parameters", {}).get("virtuals", [])) & {"c", "cxx", "fortran"}
                   for edge in node.get("dependencies", []))


def graph_delta(before, after):
    a, b = concrete_nodes(before), concrete_nodes(after)
    ac, bc = {coordinate(node) for node in a.values()}, {coordinate(node) for node in b.values()}
    sa = Counter(structure(node, a) for node in a.values())
    sb = Counter(structure(node, b) for node in b.values())
    return {"baseline_nodes": len(a), "candidate_nodes": len(b),
            "retained_hashes": len(a.keys() & b.keys()),
            "new_hashes": len(b.keys() - a.keys()),
            "new_package_coordinates": sorted(bc - ac),
            "removed_package_coordinates": sorted(ac - bc),
            "non_flag_structure_changed": sa != sb,
            "changed_structure_count": sum((sa - sb).values()) + sum((sb - sa).values()),
            "nodes_without_declared_compiler_edges_for_review": sorted(
                {coordinate(node) for node in b.values() if requires_language_review(node)})}


def compare(old, new, include_locks):
    result = {"overlays": overlay_delta(old, new)}
    if include_locks:
        paths = {p.relative_to(old).as_posix() for p in old.glob("environments/*/*/spack.lock")}
        candidate = {p.relative_to(new).as_posix() for p in new.glob("environments/*/*/spack.lock")}
        if len(paths) != 8 or candidate != paths:
            raise ValueError("baseline and candidate must have the same eight concrete environments")
        result["locks"] = {path: graph_delta(old / path, new / path) for path in sorted(paths)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retained", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--overlays-only", action="store_true")
    args = parser.parse_args()
    try:
        result = compare(args.retained.resolve(), args.candidate.resolve(), not args.overlays_only)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"workspace comparison: {error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
