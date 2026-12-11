#!/usr/bin/env python3
"""Compare two already collected, Inspector-validated profiles locally.

This is a conservative drift screen, not a live probe or platform attestation.
Transient allocation measurements and descriptions do not authorize a catalog
change. The report identifies sections, not raw site paths or provider details.
"""
import argparse
import json
from pathlib import Path

import yaml

SECTIONS = ("schema_version", "system", "os", "fabric", "modules_system",
            "compiler_providers", "mpi_providers", "gpu_toolkit_modules",
            "system_externals", "filesystem")
UNORDERED = {"compiler_providers", "mpi_providers", "system_externals"}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def compare(previous, current):
    if not isinstance(previous, dict) or not isinstance(current, dict):
        raise ValueError("both profiles must be mappings")
    if previous.get("system", {}).get("name") != current.get("system", {}).get("name"):
        raise ValueError("profiles identify different systems")
    changes = {}
    for key in SECTIONS:
        if key not in previous or key not in current:
            # Optional observations absent from both profiles are unknown, not
            # proof that the platform was unchanged.
            changes[key] = "UNVERIFIED"
            continue
        a, b = previous[key], current[key]
        if key == "system":
            a = {k: v for k, v in a.items() if k != "description"}
            b = {k: v for k, v in b.items() if k != "description"}
        if key in UNORDERED:
            a, b = sorted(map(canonical, a)), sorted(map(canonical, b))
        changes[key] = "MATCH" if a == b else "CHANGED"
    old_nodes, new_nodes = previous.get("node_types", {}), current.get("node_types", {})
    if not old_nodes or not new_nodes:
        changes["node_types"] = "UNVERIFIED"
    for name in sorted(old_nodes.keys() | new_nodes.keys()):
        key = "node_types." + name
        if name not in new_nodes:
            changes[key] = "MISSING"
        elif name not in old_nodes:
            changes[key] = "ADDED"
        else:
            keys = {"role", "cpu", "gpu", "build_stage"}
            a = {k: v for k, v in old_nodes[name].items() if k in keys}
            b = {k: v for k, v in new_nodes[name].items() if k in keys}
            changes[key] = "MATCH" if a == b else "CHANGED"
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retained", type=Path)
    parser.add_argument("observed", type=Path)
    args = parser.parse_args()
    try:
        changes = compare(yaml.safe_load(args.retained.read_text()), yaml.safe_load(args.observed.read_text()))
    except (OSError, ValueError, TypeError, yaml.YAMLError) as error:
        parser.exit(2, f"profile comparison: {error}\n")
    print(json.dumps(changes, indent=2, sort_keys=True))
    return 0 if set(changes.values()) == {"MATCH"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
