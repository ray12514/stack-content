"""Reconcile only the demonstrated AOCC alias collision, before Trial 002 exists."""
import copy
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys

import yaml

HERE = Path(__file__).resolve().parent
solve = runpy.run_path(str(HERE / "solve.py"))
check, sha, read, digest = (solve[k] for k in ("check", "sha", "read", "digest"))
RELEASE = "raider-catalog-003"
TRIAL = "raider-trial-002"
ALIASES = {"4.1.6", "4.2.0"}
NAMES = {"c": "clang", "cxx": "clang++", "fortran": "flang"}


def retained(base):
    records = set()
    for lane in solve["LANES"]:
        key = "aocc/" + lane
        file = Path(base["workspace"]) / "environments" / key / "spack.lock"
        raw = file.read_bytes()
        check(hashlib.sha256(raw).hexdigest() == base["locks"][key], "Retained lock changed in " + key)
        graph = json.loads(raw)
        nodes = graph["concrete_specs"]
        edges = {e["hash"] for n in nodes.values() if not n.get("external")
                 for e in n.get("dependencies", [])
                 if solve["LANGS"].intersection(e.get("parameters", {}).get("virtuals", []))
                 and nodes[e["hash"]]["name"] == "aocc" and nodes[e["hash"]].get("external")}
        check(len(edges) == 1, "Expected one AOCC provider on " + key)
        node = nodes[edges.pop()]
        ext = node["external"]
        path = Path(ext.get("path") or ext.get("prefix") or "")
        check(str(node["version"]) == "4.1.0" and path.is_absolute() and path.is_dir(),
              "Expected retained AOCC 4.1.0 installation")
        records.add((str(path.resolve()), tuple(ext.get("modules") or [])))
    check(len(records) == 1, "Retained AOCC identities differ across lanes")
    prefix, modules = records.pop()
    modules = list(modules) or ["amd/aocc/4.1.0"]
    check(all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+._/@:-]*", m) for m in modules),
          "Review the retained module sequence")
    return dict(name="aocc", version="4.1.0", prefix=prefix, modules=modules,
                provider_family="site", languages=["c", "c++", "fortran"])


def drivers(provider):
    prefix = Path(provider["prefix"])
    paths = {}
    banners = {}
    for lang, name in NAMES.items():
        binary = prefix / "bin" / name
        active = shutil.which(name)
        check(binary.is_file() and prefix in binary.resolve().parents and active and binary.samefile(active),
              name + " on PATH differs from the retained installation")
        text = subprocess.run([str(binary), "--version"], check=True, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20).stdout
        tags = set(re.findall(r"(?i)AOCC[^0-9\n]*([0-9]+(?:\.[0-9]+)+)", text.split("InstalledDir:", 1)[0]))
        check(tags == {"4.1.0"} or (not tags and lang != "c"), "Review AOCC product banner for " + name)
        paths[lang] = str(binary)
        banners[lang] = text.strip()
    return paths, banners


def reconcile(original, provider):
    data = copy.deepcopy(original)
    kept, removed = [], []
    for row in data["compiler_providers"]:
        if row["name"] == "aocc":
            version = str(row["version"])
            check(version != "4.1.0", "An exact AOCC record already exists. Review instead of replacing it.")
            path = Path(row.get("prefix") or "")
            if path.is_absolute() and str(path.resolve()) == provider["prefix"]:
                check(version in ALIASES, "Unexpected same-prefix AOCC label " + version)
                removed.append(row)
                continue
        kept.append(row)
    check({str(row["version"]) for row in removed} == ALIASES, "Expected both reported same-prefix aliases")
    data["compiler_providers"] = kept + [provider]
    # Do not silently reassign any existing site MPI binary to a different compiler.
    excluded = []
    def references_removed(row):
        refs = [row.get("compiler") or ""] + ((row.get("compatibility") or {}).get("compilers") or [])
        for ref in refs:
            name, _, version = ref.partition("@")
            if name != "aocc" or not version:
                continue
            if any(v == version or v.startswith(version + ".") for v in ALIASES):
                return True
        return False
    if data.get("mpi_providers"):
        other = []
        for row in data["mpi_providers"]:
            (excluded if references_removed(row) else other).append(row)
        if other:
            data["mpi_providers"] = other
        else:
            data.pop("mpi_providers")
    return data, dict(superseded_compilers=removed, excluded_site_mpi=excluded)


def run_recovery(run, env, mode):
    receipt = run / "catalog.json"
    first = json.loads(receipt.read_bytes())
    old = Path(first["catalog"])
    target = Path(env["STATIC_ROOT"]) / "raider/static" / RELEASE
    folder = run / "aocc-410"
    record = folder / "catalog.json"
    check(first["trial"] == TRIAL and first["release"] == "raider-catalog-002"
          and old == target.parent / first["release"] and digest(old) == first["catalog_digest"]
          and sha(old / "profile.yaml") == first["profile_sha256"]
          and not target.is_symlink() and not folder.is_symlink() and not record.is_symlink(),
          "Check the original catalog, profile and correction paths")
    offers = read(old / "manifest.yaml")["scopes"]
    check(not any(row.get("kind") == "compiler" and row["name"] == "aocc"
                  and str(row["version"]) == "4.1.0" for row in offers),
          "Catalog 002 already has an exact AOCC scope. Preserve it for review.")
    if not record.exists():
        root = Path(env["CSE_TRIAL_ROOT"]) / "restricted"
        for path in (target, run / "trial-session.json", run / "workspace.sha256",
                     Path(env["WORK_ROOT"]) / "operator-sessions/raider" / TRIAL,
                     root / "workspaces/raider/initial-conversion-trials" / TRIAL,
                     root / "releases/raider" / TRIAL, root / "evidence/raider" / TRIAL,
                     root / "buildcache/raider" / TRIAL):
            check(not path.exists() and not path.is_symlink(), "Preserve existing release path " + str(path))
    provider = retained(first["baseline"])
    if mode == "modules":
        print("\n".join(provider["modules"]))
        return
    paths, banners = drivers(provider)
    current = read(old / "profile.yaml")
    corrected, changes = reconcile(current, provider)
    print("Matched four retained locks and three active drivers. Confirmed AOCC 4.1.0.")
    print("Superseded same-prefix labels 4.1.6 and 4.2.0. Excluded site MPI pairings:",
          len(changes["excluded_site_mpi"]))
    folder.mkdir(mode=0o700, exist_ok=True)
    proof = dict(**changes, provider=provider, drivers=paths, banners=banners, source=env["RAIDER_PIN"],
                 prior_receipt=sha(receipt), supersedes=first["release"], previous_digest=first["catalog_digest"])
    solve["save"](folder / "correction.json", proof)
    profile = folder / "profile.yaml"
    check(not profile.is_symlink(), "Unexpected profile symlink")
    if not profile.exists():
        with profile.open("x") as stream:
            yaml.safe_dump(corrected, stream, sort_keys=False)
    check(read(profile) == corrected, "Corrected input differs from the verified observations")
    subprocess.run([env["RAIDER_CI"], "verify", str(profile)], check=True)
    if not record.exists():
        print("Rendering a new restricted catalog", RELEASE, flush=True)
        subprocess.run([sys.executable, env["STACK_COMPOSER"], "render-static", "--profile", str(profile),
                        "--templates", str(HERE.parents[1] / "templates"), "--template-set", "v6",
                        "--output-root", env["STATIC_ROOT"], "--release", RELEASE, "--rendered-at",
                        datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "--source-repo", "stack-content", "--source-commit", env["RAIDER_PIN"]],
                       check=True, umask=0o007)
    meta = read(target / "manifest.yaml")
    plan = read(target / "reports/static-plan.yaml")
    check(meta["release"] == plan["release"] == RELEASE and meta["system"]["name"] == "raider"
          and meta["source"]["commit"] == env["RAIDER_PIN"] and not meta["source"]["dirty"]
          and meta["template_set"] == "v6" and sha(target / "profile.yaml") == sha(profile)
          and not plan["missing_mpi_dependencies"], "Check the corrected catalog and MPI references")
    choice = solve["resolved_provider"](target, "aocc", "4.1.0")
    check(choice["prefix"] == provider["prefix"] and choice["modules"] == provider["modules"]
          and all(Path(choice["drivers"][lang]).samefile(path) for lang, path in paths.items()),
          "Rendered AOCC selection differs from the verified drivers")
    corrected_receipt = dict(first, release=RELEASE, catalog=str(target), catalog_digest=digest(target),
                             profile_sha256=sha(profile), evidence=str(folder), supersedes=first["release"],
                             original_receipt=sha(receipt), correction_sha256=sha(folder / "correction.json"),
                             compilers=dict(first["compilers"], aocc="driver-verified"), mpi_gaps=0,
                             source_commit=env["RAIDER_PIN"])
    solve["save"](record, corrected_receipt)
    print("Verified raider-catalog-003. The original catalog and all retained locks are unchanged.")


if __name__ == "__main__":
    try:
        run_recovery(Path(os.environ["RAIDER_RUN"]), os.environ, sys.argv[1])
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError, yaml.YAMLError) as error:
        sys.exit(f"HOLD — AOCC correction: {error}")
