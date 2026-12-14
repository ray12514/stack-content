"""Read-only Blueback CPU scope review. Reports stay in the private run."""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import runpy
import sys
import tempfile

import yaml


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    data = yaml.safe_load(path.read_bytes())
    require(isinstance(data, dict), f"Expected a mapping in {path}")
    return data


def identity(row):
    return str(row["name"]), str(row["version"])


def label(pair):
    return "@".join(pair)


def records(profile):
    # Compare a single Cray MPICH flavor, retaining product-wide compatibility.
    data = defaultdict(list)
    for section in ("compiler_providers", "mpi_providers", "system_externals"):
        for row in profile.get(section) or []:
            base = dict(row, section=section)
            flavors = base.pop("flavors", {})
            if flavors:
                for ref, flavor in flavors.items():
                    data[identity(row)].append(dict(base, flavor=ref, **flavor))
            else:
                data[identity(row)].append(base)
    for k in ("userspace", "drivers"):
        for row in profile["fabric"].get(k) or []:
            data[identity(row)].append(dict(row, section="fabric." + k))
    return data


def scope_externals(catalog, values):
    scopes = [values["catalog_scopes"], values["shared"]["catalog_scopes"],
              values["platform"]["catalog_scopes"]]
    requests = []
    for rel in sorted({x for group in scopes for x in group.values() if x}):
        path = (catalog / rel / "packages.yaml").resolve()
        require(catalog.resolve() in path.parents, "Unexpected catalog scope path")
        packages = load(path).get("packages") or {}
        for name, pkg in packages.items():
            if not isinstance(pkg, dict):
                continue
            for ext in pkg.get("externals") or []:
                match = re.match(r"^([\w.-]+)@=?([\w.-]+)(?=[+~%\s^]|$)", ext["spec"])
                require(match and match[1] == name, f"Review external spec in {rel}: {ext['spec']}")
                requests.append((match.groups(), ext, rel))
    return requests


def read_locks(root, locks):
    external_lanes = defaultdict(set)
    locked = defaultdict(set)
    miniforge = defaultdict(set)
    for rel, expected in locks.items():
        path = root / rel
        raw = path.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == expected, f"Lock changed: {rel}")
        lane = "/".join(Path(rel).parts[1:3])
        for node in json.loads(raw)["concrete_specs"].values():
            if lane.endswith("/core") and node["name"] == "miniforge3":
                miniforge[lane].add(str(node["version"]))
            ext = node.get("external")
            if ext is None or ext is False:
                continue
            pair = identity(node)
            require(isinstance(ext, dict), f"Review external format for {label(pair)}")
            prefix = ext.get("path") or ext.get("prefix")
            modules = ext.get("modules") or []
            require(isinstance(modules, list) and all(isinstance(m, str) for m in modules),
                    f"Check module list in {lane} for {label(pair)}")
            require(prefix or modules, f"No prefix or modules for {label(pair)} in {lane}")
            external_lanes[pair].add(lane)
            locked[pair, str(prefix or "").rstrip("/") or ("/" if prefix else ""), tuple(modules)].add(lane)
    return locked, external_lanes, miniforge



def compatible_flavors(rows, family, version, prefix, modules):
    # As in Composer, the version on a platform flavor is a lower bound.
    def number(v):
        require(re.fullmatch(r"\d+(?:\.\d+)*", v), f"Check compiler version {v}")
        parts = [int(x) for x in v.split(".")]
        while parts and parts[-1] == 0:
            parts.pop()
        return tuple(parts)
    matches = []
    for row in rows:
        ref = row.get("flavor") or row.get("compiler") or ""
        provider, _, minimum = ref.partition("@")
        if (provider != family or row.get("prefix") != prefix or
                (modules and row.get("modules") != modules)):
            continue
        if minimum and minimum != version:
            if row.get("provider_family") != "platform" or number(minimum) > number(version):
                continue
        matches.append(row)
    return matches


def installation(row):
    return json.dumps({k: v for k, v in row.items() if k != "flavor"}, sort_keys=True)


def system_ssl(live, prefix, modules):
    return [r for r in live.get("system_externals", [])
            if r.get("name") == "openssl" and r.get("prefix") == prefix
            and (r.get("modules") or []) == modules and r.get("provider_family") == "system"
            and (r.get("detection") or {}).get("confidence") == "probed"]


def review(values, catalog, root, locks, old, live, delta, *, refresh=False):
    locked, external_lanes, miniforge = read_locks(root, locks)
    prior, now = records(old), records(live)
    hold, notes, checked = [], [], []
    for key, status in delta.items():
        if key == "fabric" and status == "CHANGED":
            # Compare selected userspace records separately.
            if ({k: v for k, v in old[key].items() if k != "userspace"} ==
                    {k: v for k, v in live[key].items() if k != "userspace"}):
                continue
        if status != "MATCH" and key not in {"compiler_providers", "mpi_providers",
                                               "system_externals", "gpu_toolkit_modules"}:
            hold.append(f"{key} {status}")
    requests = scope_externals(catalog, values)
    selected = set()
    required = set()
    selections = set()
    mpi_scopes = set()
    mpi_prefix = {}
    selected_flavors = {}
    replacements = []
    for side, family in (("shared", "gcc"), ("platform", "cce")):
        surface = values[side]
        compiler = surface["compiler"]
        if side == "shared":
            compiler = compiler["build_with"]
        for kind, record in (("compiler", compiler), ("mpi", surface["mpi"])):
            key = identity(record)
            scope = surface["catalog_scopes"][kind]
            matches = [e for k, e, s in requests if k == key and s == scope]
            if not scope or len(matches) != 1:
                hold.append(f"{side} {kind} scope ambiguous or missing: {label(key)}")
                continue
            required.add(key)
            selections.add((key, scope))
            if kind == "mpi":
                mpi_scopes.add(scope)
                target = matches[0].get("prefix")
                mpi_prefix[family] = target
                version = str(surface["compiler"]["version"])
                chain = matches[0].get("modules") or []
                flavors = compatible_flavors(prior[key], family, version, target, chain)
                observed = compatible_flavors(now[key], family, version, target, chain)
                if len({installation(r) for r in flavors}) != 1 or not target:
                    hold.append(f"{family}@{version} needs one compatible MPI installation at {target}")
                elif {installation(r) for r in observed} != {installation(r) for r in flavors}:
                    hold.append(f"{family}@{version} native MPI installation changed at {target}")
                else:
                    selected_flavors[(key, target)] = flavors
                    notes.append(f"{family}@{version} verified at {target} with " +
                                 ", ".join(r.get("flavor", family) for r in observed))
                if any("cray-mpich-abi" in m for m in matches[0].get("modules") or []):
                    hold.append(f"{family} selected an ABI compatibility module")
    roles = []
    # Keep the explicit compiler and MPI choices even if a seed or runtime
    # dependency is absent from some lock DAGs. Separate other offered packages.
    for side in ("shared", "platform"):
        surface = values[side]
        compiler = surface["compiler"]
        if side == "shared":
            roles.append("Built compiler: " + label(identity(compiler)))
            compiler = compiler["build_with"]
        roles.append(("GCC seed: " if side == "shared" else "External platform compiler: ")
                     + label(identity(compiler)))
        roles.append(side + " MPI: " + label(identity(surface["mpi"])) + " " +
                     str(mpi_prefix.get("gcc" if side == "shared" else "cce", "unknown")))
    # Only the explicit toolchain and the Cray runtime contract supplement
    # the external records from the eight locks.
    active, offered, runtime = [], [], set()
    for pair, entry, scope in requests:
        prefix = str(entry.get("prefix") or "").rstrip("/")
        if (pair, scope) in selections or (pair[0] == "cray-pmi" and scope in mpi_scopes):
            active.append((pair, entry, scope))
            if pair[0] == "cray-pmi":
                runtime.add(label(pair) + " " + prefix)
        elif not any(pair == k and (not p or prefix == p) for k, p, _ in locked):
            offered.append(label(pair) + " " + prefix + " (" + scope + ")")
    for scope in mpi_scopes:
        if sum(k[0] == "cray-pmi" and s == scope for k, _, s in active) != 1:
            hold.append(f"Check retained cray-pmi selection in {scope}")
    # Cray MPICH can be a leaf. libfabric may be runtime-only, with
    # no development external in packages.yaml. Prefer its recorded loader path.
    paths = {str(e.get("extra_attributes", {}).get("environment", {}).get("prepend_path", {})
                 .get("LD_LIBRARY_PATH", "")).rstrip("/")
             for k, e, _ in active if k[0] == "cray-mpich"} - {""}
    fabric = [row for row in old["fabric"].get("userspace") or [] if row["name"] == "libfabric"]
    if paths:
        fabric = [row for row in fabric if str(row.get("prefix", "")).rstrip("/") + "/lib64" in paths]
    if len(fabric) != 1 or len(paths) > 1 or not fabric[0].get("prefix"):
        hold.append("Check the selected Cray libfabric runtime in the retained profile")
    else:
        row = fabric[0]
        active.append((identity(row), row, "fabric.userspace"))
        runtime.add(label(identity(row)) + " " + row["prefix"])
    requests = [(pair, dict(prefix=p, modules=list(m)), ", ".join(sorted(lanes)))
                for (pair, p, m), lanes in sorted(locked.items())] + active
    names = {k[0] for k, _, _ in requests}
    if not external_lanes:
        hold.append("No external records in retained locks")
    for pair in required:
        if pair[0] == "cray-mpich" and pair not in external_lanes:
            hold.append(f"No locked external {label(pair)}")
    for family in ("gcc", "cce"):
        mpi = values["shared" if family == "gcc" else "platform"]["mpi"]
        if family + "/mpi-cray-mpich" not in external_lanes[identity(mpi)]:
            hold.append(f"{family} MPI lock lacks the selected external")
    toolkit = {"rocm", "cuda", "cudatoolkit", "nvhpc", "hip", "hsa-rocr-dev", "rocminfo"}
    for profile in (old, live):
        for rows in (profile.get("gpu_toolkit_modules") or {}).values():
            for row in rows if isinstance(rows, list) else [rows]:
                toolkit.update(x["package"] for x in row.get("spack_components") or [])
    gpu = sorted(n for n in names if n in toolkit or n.startswith(("cuda-", "rocm-", "hip-")))
    for _, entry, _ in requests:
        for module in entry.get("modules") or []:
            if re.search(r"(^|/)(rocm|cuda|nvhpc|cudatoolkit|craype-accel)([-/]|$)", module, re.I):
                gpu.append(module)
    if delta.get("gpu_toolkit_modules") != "MATCH":
        if gpu or any("gpu" in s or "rocm" in s or "cuda" in s for _, _, s in requests):
            hold.append("Check GPU toolkit selections: " + ", ".join(gpu))
        else:
            notes.append("GPU inventory differs or is unverified. No GPU toolkit external selected in this CPU scope.")
    seen = set()
    checks = []
    for pair, entry, source in requests:
        prefix = str(entry.get("prefix") or "").rstrip("/") or ("/" if entry.get("prefix") == "/" else "")
        modules = entry.get("modules") or []
        key = pair, prefix, tuple(modules)
        if (key, source == "fabric.userspace") in seen:
            continue
        seen.add((key, source == "fabric.userspace"))
        before = len(hold)
        check = None
        if key in locked and source != "fabric.userspace":
            check = dict(spec=label(pair), prefix=prefix, modules=list(modules),
                         lanes=sorted(locked[key]), status="REVIEW")
            checks.append(check)
        name = label(pair)
        if prefix and (not Path(prefix).is_absolute() or not Path(prefix).is_dir()):
            hold.append(f"{name} prefix not visible on login: {prefix}")
        if pair[0] == "glibc":
            # Inspector reports host libc in os.glibc, not system_externals.
            if (prefix in ("/", "/usr") and not modules and
                    str(old["os"].get("glibc")) == pair[1] == str(live["os"].get("glibc"))):
                checked.append(f"{name} {prefix} | os.glibc")
                if check and before == len(hold):
                    check["status"] = "MATCH"
            else:
                hold.append(f"{name} {prefix}: check OS glibc {old['os'].get('glibc')} -> "
                            f"{live['os'].get('glibc')} or non-system prefix in {source}")
            continue
        rows = [r for r in prior[pair] if not prefix or str(r.get("prefix", "")).rstrip("/") == prefix.rstrip("/")]
        if pair[0] == "openssl" and check and refresh and not any(r in now[pair] for r in rows):
            options = system_ssl(live, prefix, modules)
            if (len(rows) == len(options) == 1 and prefix == "/usr" and not modules
                    and rows[0].get("provider_family") == "system"
                    and rows[0].get("variants") == options[0].get("variants")
                    and len(hold) == before):
                replacement = label(identity(options[0]))
                check["status"] = "REPLACEMENT"
                check["candidate"] = replacement
                replacements.append(f"{name} -> {replacement} {prefix} | {source}")
                continue
        if (pair, prefix) in selected_flavors:
            rows = selected_flavors[pair, prefix]
        if pair[0] == "cray-mpich" and check:
            for lane in check["lanes"]:
                if prefix != mpi_prefix.get(lane.split("/")[0]):
                    hold.append(f"{lane} locked MPI prefix differs from the selected flavor: {prefix}")
        if source == "fabric.userspace":
            rows = [r for r in rows if r["section"] == source]
        elif pair[0] == "libfabric":
            rows = [r for r in rows if r["section"] == "system_externals"]
        if modules:
            matched = [r for r in rows if r.get("modules") == modules]
            if matched:
                rows = matched
            elif not prefix or check:
                hold.append(f"{name} cannot confirm recorded module chain from {source}")
        if not rows:
            hold.append(f"{name} cannot map {source} to a retained provider at {prefix or 'unknown prefix'}")
            continue
        if not prefix and len(rows) != 1:
            hold.append(f"{name} ambiguous in {source}")
        for row in rows:
            if not prefix and (not row.get("prefix") or not Path(row["prefix"]).is_dir()):
                hold.append(f"{name} provider prefix not visible on login")
            selected.add(json.dumps(row, sort_keys=True))
            desc = " ".join(filter(None, (name, row.get("flavor"), row.get("prefix"))))
            if (pair, prefix) in selected_flavors:
                checked.append(desc + " | " + " ".join(row.get("modules") or []))
                continue
            if row not in now[pair]:
                choices = [r for r in now[pair] if r.get("flavor") == row.get("flavor")
                           and r["section"] == row["section"]]
                changes = [sorted(k for k in row.keys() | r.keys() if row.get(k) != r.get(k))
                           for r in choices]
                if changes:
                    idx = min(range(len(changes)), key=lambda i: len(changes[i]))
                    reason = ", ".join(f"{k}: {row.get(k)} -> {choices[idx].get(k)}" for k in changes[idx])
                else:
                    reason = "missing"
                hold.append(f"{desc} — {reason} ({source})")
            else:
                checked.append(desc + " | " + " ".join(row.get("modules") or []))
        if check and len(hold) == before:
            check["status"] = "MATCH"
    for key, rows in prior.items():
        for row in rows:
            if row not in now[key] and json.dumps(row, sort_keys=True) not in selected:
                notes.append("Outside mapped selections: " + label(key) + " " +
                             row.get("flavor", "") + " " + row.get("prefix", ""))
    for pair, rows in now.items():
        for row in rows:
            if row not in prior[pair]:
                notes.append("New or changed: " + label(pair) + " " +
                             row.get("flavor", "") + " " + row.get("prefix", ""))
    core = [f"{lane} Miniforge: {', '.join(sorted(miniforge[lane])) or 'not recorded'}"
            for lane in ("gcc/core", "cce/core")]
    return {"replacements": replacements, "locked_checks": checks, "core": core, "runtime": sorted(runtime),
            "roles": roles, "offered_only": sorted(set(offered)),
            "hold": sorted(set(hold)), "matching": sorted(set(checked)),
            "notes": sorted(set(notes)), "external_lanes": {
                label(k): sorted(v) for k, v in sorted(external_lanes.items())}}


def main():
    run = Path(os.environ["BB_RUN"])
    probe = Path(sys.argv[1])
    require(probe.resolve().parent == run.resolve() and not probe.is_symlink(), "Check probe directory")
    content = run / "stack-content"
    root = Path(os.environ["BUILD_WORKSPACE"])
    catalog = Path((run / "catalog-path").read_text().strip())
    mod = runpy.run_path(str(content / "systems/blueback/check-restart.py"))
    values, locks, source = mod["baseline"](root, catalog, Path((run / "values-path").read_text().strip()))
    require(len(locks) == 8, "Eight locks required")
    old, live = load(catalog / "profile.yaml"), load(probe / "profile.yaml")
    require(old["system"]["name"] == live["system"]["name"] == "blueback", "Wrong profile")
    compare = runpy.run_path(str(content / "pilots/cse-pilot/scripts/compare-platform-profile.py"))["compare"]
    delta = compare(old, live)
    require(delta == json.loads((probe / "delta.json").read_text()), "Probe and delta disagree")
    result = review(values, catalog, root, locks, old, live, delta)
    state = "HOLD" if result["hold"] else "SELECTED RECORDS MATCH"
    result.update(source_checkout=(run / "sources.txt").read_text().splitlines(),
                  status=state, checked_at=datetime.now(timezone.utc).isoformat(),
                  trial=values["release"], reference_trial_release=values["release"],
                  reference_catalog_release=load(catalog / "manifest.yaml")["release"],
                  trial_release="blueback-trial-002", catalog_release="blueback-catalog-002",
                  probe=str(probe), locks=locks, delta=delta,
                  values_sha256=sha(source), catalog_digest=mod["digest"](catalog),
                  observed_sha256=sha(probe / "profile.yaml"), helper_sha256=sha(Path(__file__)))
    report = Path(tempfile.mkdtemp(prefix="scope-review.", dir=run))
    (report / "scope.json").write_text(json.dumps(result, indent=2) + "\n")
    rows = ["{} {} {} {} | {}".format(item["status"], item["spec"], item["prefix"],
                                      " ".join(item["modules"]), ", ".join(item["lanes"]))
            for item in result["locked_checks"]]
    lines = ["# Blueback CPU trial catalog addendum", "", "## " + state, "",
             f"Planned trial {result['trial_release']} | planned catalog {result['catalog_release']}",
             f"Previous trial {values['release']} | previous catalog {result['reference_catalog_release']}",
             result["checked_at"],
             f"Observed profile {probe}", "Retained catalog " + result["catalog_digest"],
             "Observed SHA-256 " + result["observed_sha256"], "",
             "The previous catalog is retained unchanged for this review. Only the eight locked environments and their required toolchain and Cray runtime are in scope. Review new selections after the solve.",
             "The inventory is not a complete current system snapshot. Node definitions were reused.",
             "Login profile comparison only. Module loading, compiler execution and two-node MPI remain separate checks."]
    lines += ["", "## Externals in the eight previous locks", ""] + ["- " + row for row in rows]
    for title, field in (("Previous Core versions", "core"), ("Trial compilers and MPI", "roles"),
                         ("Required Cray MPI runtime", "runtime"), ("Review before proceeding", "hold"),
                         ("Matching selections", "matching"), ("Catalog offers outside the previous locks", "offered_only"),
                         ("Other inventory changes", "notes")):
        lines += ["", "## " + title, ""] + ["- " + row for row in result[field] or ["None"]]
    (report / "catalog-addendum.md").write_text("\n".join(lines) + "\n")
    print(state)
    print("Externals from 8 spack.lock files | status, version, prefix, modules, lanes")
    for line in rows:
        print(line)
    print("Toolchain and Cray MPI runtime")
    for line in result["roles"] + result["runtime"] + result["core"]:
        print(line)
    for reason in result["hold"]:
        print("HOLD", reason)
    print("Catalog-only offers and unrelated inventory changes are listed separately in catalog-addendum.md.")
    print("Private evidence:", report)
    if not result["hold"]:
        (run / "scope-review.path").write_text(str(report) + "\n")
        print("Continue with the Trial 002 catalog refresh. It checks the previous module entrances.")
    return int(bool(result["hold"]))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, OSError, yaml.YAMLError) as error:
        sys.exit(f"HOLD — incomplete selection review: {error}")
