"""Collect Fran login evidence and render one restricted static catalog."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

import yaml

CONTENT = Path(__file__).resolve().parents[2]
PILOT = CONTENT / "pilots/cse-pilot"
SCRIPTS = PILOT / "scripts"
compare = runpy.run_path(str(SCRIPTS / "compare-platform-profile.py"))["compare"]
overlays = runpy.run_path(str(SCRIPTS / "compare-trial-workspaces.py"))["overlay_delta"]
TRIAL, RELEASE = "fran-trial-002", "fran-catalog-002"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    obj = yaml.safe_load(path.read_bytes())
    check(isinstance(obj, dict), "Expected YAML mapping in " + str(path))
    return obj


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(root):
    result = hashlib.sha256()
    for file in sorted(p for p in root.rglob("*") if p.is_file()):
        result.update(file.relative_to(root).as_posix().encode() + b"\0")
        result.update(file.read_bytes() + b"\0")
    return "sha256:" + result.hexdigest()


def write(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, sort_keys=True, indent=2)
        stream.write("\n")


def serial_review(data):
    nodes = data["concrete_specs"]
    roots = {r["hash"] for r in data["roots"]}
    hdf = {h: dict(version=str(n["version"]), root=h in roots,
                   mpi=n.get("parameters", {}).get("mpi")) for h, n in nodes.items()
           if n["name"] == "hdf5"}
    consumers = []
    for h, n in nodes.items():
        if n["name"] == "netcdf-c":
            deps = [e["hash"] for e in n.get("dependencies", []) if e["hash"] in hdf]
            consumers.append(dict(hash=h, version=str(n["version"]), hdf5=deps))
    pairs = [(c["version"], hdf[d]["version"]) for c in consumers for d in c["hdf5"]]
    ok = (len(hdf) == len(consumers) == 2 and
          all(v["root"] and v["mpi"] is False for v in hdf.values()) and
          all(len(c["hdf5"]) == 1 for c in consumers) and
          sorted(pairs) == [("4.10.0", "2.1.0"), ("4.9.2", "1.10.6")])
    return dict(status="expected" if ok else "review", hdf5=hdf, netcdf_c=consumers)


def provider_review(profile, base, target):
    scope = runpy.run_path(str(CONTENT / "systems/blueback/review-scope.py"))
    rows = scope["records"](profile)
    scopes = {}
    for path in sorted(target.rglob("packages.yaml")):
        pkgs = read(path).get("packages") or {}
        scopes[str(path.relative_to(target))] = pkgs

    def offered(packages, name, item):
        return any(str(ext.get("spec", "")).split()[0].replace("@=", "@") ==
                   name + "@" + item["version"] and ext.get("prefix") == item["prefix"]
                   and packages[name].get("buildable") is False
                   and (not item["modules"] or ext.get("modules") == item["modules"])
                   for ext in (packages.get(name) or {}).get("externals", []) if ext.get("spec"))

    results = {}
    for family, version in (("gcc", "12.5.0"), ("cce", "20.0.0")):
        lane = family + "/mpi-cray-mpich"
        providers = base["providers"].get(lane, {})
        reasons = []
        def single(name):
            refs = providers.get(name, [])
            if len(refs) == 1 and (refs[0]["prefix"] or "").startswith("/"):
                return refs[0]
            reasons.append(name + "-identity")
            return None

        if version not in base["compilers"].get(lane, []):
            reasons.append(family + "-version")
        mpi, pmi, fabric = (single(name) for name in ("cray-mpich", "cray-pmi", "libfabric"))
        if mpi:
            matches = scope["compatible_flavors"](rows["cray-mpich", mpi["version"]], family,
                                                   version, mpi["prefix"], mpi["modules"])
            if mpi["version"] != "9.0.1" or len(matches) != 1:
                reasons.append("mpich-flavor")
        if mpi and pmi and not any(offered(pkgs, "cray-mpich", mpi) and
                                   offered(pkgs, "cray-pmi", pmi) for pkgs in scopes.values()):
            reasons.append("mpi-scope")
        if fabric and not any("common" in Path(path).parts and offered(pkgs, "libfabric", fabric)
                              for path, pkgs in scopes.items()):
            reasons.append("fabric-scope")
        results[family] = reasons
    return results


def inventory(ws, catalog):
    check(ws.is_dir() and ws.name != TRIAL, "Choose the retained Fran build workspace")
    manifest = ws / "workspace-manifest.yaml"
    meta = read(manifest) if manifest.is_file() else {}
    check(meta.get("catalog", {}).get("system", "fran") == "fran", "Different workspace system")
    previous = read(catalog / "profile.yaml")
    check(previous["system"]["name"] == "fran" and previous["node_types"], "Check retained Fran profile")
    expected = meta.get("input_digests", {}).get("catalog")
    actual = digest(catalog)
    check(not expected or expected == actual, "Retained catalog digest mismatch. Restore the reviewed snapshot.")
    hashes, seeds, forges, externals, incomplete = {}, set(), set(), set(), []
    serial, providers, compilers = {"status": "missing"}, {}, {}
    for lock in sorted((ws / "environments").glob("*/*/spack.lock")):
        key = lock.parent.relative_to(ws / "environments").as_posix()
        try:
            data = json.loads(lock.read_bytes())
            nodes = data["concrete_specs"]
            check(data["roots"] and all(r["hash"] in nodes for r in data["roots"]), "missing roots")
            if key == "cce/serial":
                serial = serial_review(data)
            family = key.split("/")[0]
            compilers[key] = sorted({str(n["version"]) for n in nodes.values()
                                     if n["name"] == family and bool(n.get("external")) == (family == "cce")})
            providers[key] = {}
            for n in nodes.values():
                for edge in n.get("dependencies", []):
                    check(edge["hash"] in nodes, "unresolved edge")
                ext = n.get("external")
                if ext and n["name"] in ("cray-mpich", "cray-pmi", "libfabric", "gcc", "cce"):
                    providers[key].setdefault(n["name"], []).append(dict(
                        version=str(n["version"]), prefix=ext.get("path") or ext.get("prefix"),
                        modules=ext.get("modules") or []))
                if n.get("external"):
                    externals.add(n["name"] + "@" + str(n["version"]))
                if n["name"] == "miniforge3":
                    forges.add(str(n["version"]))
                if n["name"] == "gcc" and not n.get("external") and family == "gcc":
                    for edge in n.get("dependencies", []):
                        dep = nodes[edge["hash"]]
                        if dep["name"] == "gcc" and dep.get("external"):
                            seeds.add("gcc@" + str(dep["version"]))
            hashes[key] = sha(lock)
        except (KeyError, ValueError, TypeError, OSError):
            incomplete.append(key)
    expected_lanes = {cc + "/" + lane for cc in ("gcc", "cce")
                      for lane in ("core", "common", "serial", "mpi-cray-mpich")}
    diff = overlays(ws, PILOT / "templates") if (ws / "package-repos/spack_repo").is_dir() else None
    launcher = ws / "cse-build"
    text = launcher.read_text(errors="replace") if launcher.is_file() else ""
    prior_values = []
    for file in [ws / "inputs/cse-trials-build-values.yaml", Path(meta.get("values") or ""),
                 Path(os.environ.get("BUILD_VALUES") or "")]:
        if file.is_absolute() and file.is_file():
            fingerprint = "sha256:" + sha(file)
            prior_values.append(dict(path=str(file), digest=fingerprint, matched=bool(
                meta.get("input_digests", {}).get("values") == fingerprint)))
    return dict(values=prior_values, workspace=str(ws), manifest=sha(manifest) if manifest.is_file() else None,
                snapshot=str(catalog), catalog_digest=actual, historical_digest=bool(expected),
                serial=serial, providers=providers, compilers=compilers,
                locks=hashes, incomplete=incomplete, missing=sorted(expected_lanes - hashes.keys()),
                prior_seeds=sorted(seeds), miniforge=sorted(forges), externals=sorted(externals),
                launcher=sha(launcher) if launcher.is_file() else None,
                permissions_command="permissions" in text, module_command="publish-modules" in text,
                mode=oct(ws.stat().st_mode & 0o7777), overlays=diff)


def collect(inspector, old, out):
    def ci(*args):
        subprocess.run([str(inspector), *map(str, args)], check=True)
    system = out / "system.frag.yaml"
    profile = out / "profile.yaml"
    args = []
    for i, (name, facts) in enumerate(old["node_types"].items()):
        check(not set(facts) - {"description", "role", "cpu", "gpu", "build_stage"},
              "Review unsupported retained node fields before merging")
        path = out / f"node-{i}.frag.yaml"
        path.write_text(yaml.safe_dump(dict(facts, name=name)))
        args.extend(["--node", path])
    print("Running login probe only. Reusing all retained node types.", flush=True)
    ci("probe-system", "--system", "fran", "--record", out / "transcript.yaml", "--output", system)
    ci("merge", "--system-fragment", system, *args, "--output", profile)
    ci("verify", profile)
    live = read(profile)
    # The Inspector serializer may omit empty slices and false booleans.
    # Restore just these two retained defaults and validate the exact saved facts.
    restored = False
    for name, facts in live["node_types"].items():
        for section, field, default in (("cpu", "alternates", []), ("gpu", "cuda_compat_available", False)):
            prior = old["node_types"].get(name, {}).get(section) or {}
            if (isinstance(facts.get(section), dict) and field not in facts[section] and
                    type(prior.get(field)) is type(default) and prior[field] == default):
                facts[section][field] = default
                restored = True
    if restored:
        profile.rename(out / "inspector-merged.yaml")
        profile.write_text(yaml.safe_dump(live))
        ci("verify", profile)
        live = read(profile)
    check(live["system"]["name"] == "fran" and live["node_types"] == old["node_types"],
          "System identity or node records changed. No catalog rendered.")
    write(out / "delta.json", compare(old, live))
    return profile


def compiler_review(old, live, baseline):
    def idx(p):
        entries = {}
        for item in p.get("compiler_providers", []):
            key = item["name"] + "@" + str(item["version"])
            entries.setdefault(key, []).append(item)
        return entries
    before, after = idx(old), idx(live)
    def same(key):
        prev, cur = before.get(key, []), after.get(key, [])
        return (len(prev) == len(cur) == 1 and bool(cur[0].get("prefix")) and
                all(prev[0].get(k) == cur[0].get(k) for k in ("prefix", "modules", "languages")))
    gcc = [key for key in after if key.startswith("gcc@")]
    prior = baseline["prior_seeds"]
    seed = prior[0] if len(prior) == 1 and same(prior[0]) else "review"
    return dict(retained_seed=seed, offered_gcc=sorted(gcc),
                cce="match" if same("cce@20.0.0") else "review")


def summary(record):
    base, comp = record["baseline"], record["compilers"]
    diff = base["overlays"]
    changed = "unknown" if diff is None else str(len(diff["changed"]) + len(diff["retained_only"]) + len(diff["candidate_only"]))
    print("Prior GCC seed candidates", ", ".join(base["prior_seeds"]) or "unknown")
    print("Current catalog GCC offers", ", ".join(comp["offered_gcc"]) or "none")
    print("Prior Miniforge", ", ".join(base["miniforge"]) or "unknown", "| candidate 26.9.4-1")
    print("Prior launcher markers", "permissions=" + str(base["permissions_command"]),
          "publish-modules=" + str(base["module_command"]), "| workspace mode", base["mode"])
    for family, reasons in record["mpi_review"].items():
        print(family, "Cray MPI scope", ", ".join(reasons) or "match")
    for consumer in base["serial"].get("netcdf_c", []):
        print("CCE Serial netcdf-c@" + consumer["version"], "uses",
              ", ".join("hdf5@" + base["serial"]["hdf5"][h]["version"] + "/" + h[:7]
                        for h in consumer["hdf5"]) or "no direct HDF5 edge")
    print("SUMMARY catalog=rendered nodes=reused locks=%d missing=%d history=%s seed=%s cce=%s "
          "overlay_deltas=%s mpi_gaps=%d mpich=%s hdf5=%s spack=%s" %
          (len(base["locks"]), len(base["missing"]), "matched" if base["historical_digest"] else "legacy",
           comp["retained_seed"], comp["cce"], changed, record["mpi_gaps"],
           "review" if any(record["mpi_review"].values()) else "match",
           base["serial"]["status"], record["spack"]))
    print("Catalog review only. No workspace, solve, install or module publication started.")


def main():
    env = os.environ
    run = Path(env["FRAN_RUN"])
    ws = Path(env["BUILD_WORKSPACE"])
    old = ws / "catalog"
    if not (old / "profile.yaml").is_file():
        old = Path(env["CATALOG"])
    root = Path(env["STATIC_ROOT"])
    target = root / "fran/static" / RELEASE
    check(target.parent.is_dir() and not target.parent.is_symlink()
          and old.resolve() != target.resolve() and not target.is_symlink(), "Review restricted catalog parent")
    ci, composer = Path(env["FRAN_CI"]), Path(env["STACK_COMPOSER"])
    sources = run / "sources.txt"
    pins = dict(line.split() for line in sources.read_text().splitlines())
    tools = dict(inspector=sha(ci), composer=sha(composer), python=sys.executable, sources=sha(sources),
                 session=sha(Path((run / "previous-session").read_text().strip())))
    base = inventory(ws, old)
    receipt = run / "catalog.json"
    if receipt.is_file():
        record = json.loads(receipt.read_bytes())
        check(record["trial"] == TRIAL and record["release"] == RELEASE and
              record["baseline"] == base and record["tools"] == tools and
              record["catalog"] == str(target) and record["catalog_digest"] == digest(target) and
              record["spack"] == env["FRAN_SPACK"],
              "Inputs or rendered catalog changed. Preserve the first attempt.")
        print("Rechecked saved catalog receipt. No new probe.")
        summary(record)
        return
    check(not target.exists(), "Catalog exists without a matching receipt. Preserve it for review.")
    out = Path(tempfile.mkdtemp(dir=run, prefix="login."))
    print("Private evidence", out, flush=True)
    write(out / "baseline.json", base)
    before = read(old / "profile.yaml")
    profile = collect(ci, before, out)
    comp = compiler_review(before, read(profile), base)
    write(out / "compilers.json", comp)
    check(base == inventory(ws, old), "Retained workspace changed during probe")
    print("Rendering separate restricted catalog", RELEASE, flush=True)
    subprocess.run([sys.executable, str(composer), "render-static", "--profile", str(profile),
                    "--templates", str(CONTENT / "templates"), "--template-set", "v6",
                    "--output-root", str(root), "--release", RELEASE, "--rendered-at",
                    datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "--source-repo", "stack-content", "--source-commit", pins["stack-content"]],
                   check=True, umask=0o007)
    meta = read(target / "manifest.yaml")
    plan = read(target / "reports/static-plan.yaml")
    check(meta["system"]["name"] == "fran" and meta["release"] == plan["release"] == RELEASE
          and meta["source"]["commit"] == pins["stack-content"] and not meta["source"]["dirty"]
          and meta["template_set"] == "v6" and sha(profile) == sha(target / "profile.yaml"),
          "Review rendered catalog identity or copied profile")
    record = dict(trial=TRIAL, release=RELEASE, baseline=base, compilers=comp, tools=tools,
                  catalog=str(target), catalog_digest=digest(target), evidence=str(out),
                  profile_sha256=sha(profile), spack=env["FRAN_SPACK"],
                  mpi_review=provider_review(read(profile), base, target),
                  mpi_gaps=len(plan["missing_mpi_dependencies"]), node_probes=False)
    write(receipt, record)
    summary(record)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, yaml.YAMLError) as error:
        sys.exit("STOP — Fran catalog preparation failed. " + str(error))
