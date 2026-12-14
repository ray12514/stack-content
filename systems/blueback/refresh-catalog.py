"""Restricted, repeatable Blueback catalog refresh from a completed Step 3 observation."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from datetime import datetime, timezone

import yaml


HERE = Path(__file__).resolve().parent
CONTENT = HERE.parents[1]
SCRIPTS = CONTENT / "pilots/cse-pilot/scripts"
base = runpy.run_path(str(HERE / "check-restart.py"))
scope = runpy.run_path(str(HERE / "review-scope.py"))
build = runpy.run_path(str(SCRIPTS / "create-build-values.py"))
compare = runpy.run_path(str(SCRIPTS / "compare-platform-profile.py"))["compare"]
require, read, digest = (base[k] for k in ("require", "read", "digest"))


def save(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, sort_keys=True)
        stream.write("\n")


def builtin(root, values):
    requested = os.environ.get("BB_BUILTIN")
    choices = [requested] if requested else [
        os.environ.get("CSE_BUILTIN_REPO_PATH"), values["package_repo"].get("local_path")]
    if not requested:
        for parent, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in {".git", "packages", "gpg"}]
            if "repo.yaml" in files and Path(parent).name == "builtin":
                choices.append(parent)
    found = set()
    for item in filter(None, choices):
        try:
            path, _ = build["approved_builtin_path"](
                Path(item), base["RECIPE_COMMIT"], base["RECIPE_ORIGIN"])
            found.add(path)
        except (build["InputError"], OSError, ValueError, yaml.YAMLError) as error:
            print("Skipped recipe directory", item, error, file=sys.stderr)
    require(len(found) == 1, "Need exactly one verified recipe directory. See Recipe location in MONDAY.md.")
    return found.pop()


def inventory(locks, root, old, live):
    locked, _, _ = scope["read_locks"](root, locks)
    for name in ("openssl", "glibc"):
        for (pair, prefix, _), lanes in sorted(locked.items()):
            if pair[0] == name:
                print("PREVIOUS LOCKS", scope["label"](pair), prefix, ", ".join(sorted(lanes)))
        for origin, profile in (("RETAINED", old), ("CLEAN PROBE", live)):
            if name == "glibc":
                print(origin, "os.glibc", profile["os"].get("glibc", "unverified"))
            else:
                rows = [f"openssl@{r['version']} {r.get('prefix')}" for r in profile.get("system_externals", [])
                        if r["name"] == name]
                print(origin, ", ".join(rows) or "OpenSSL absent from development externals")


def validate_catalog(catalog, profile, release, commit):
    meta = read(catalog / "manifest.yaml")
    plan = read(catalog / "reports/static-plan.yaml")
    require(meta["release"] == plan["release"] == release and meta["system"]["name"] == "blueback"
            and meta["source"]["commit"] == commit and meta["template_set"] == "v6"
            and not meta["source"]["dirty"] and plan["missing_mpi_dependencies"] == []
            and (catalog / "profile.yaml").read_bytes() == profile.read_bytes(),
            "Check generated profile, source, release and missing MPI dependencies")


ORIGINAL_REFRESH = "ab862d95995f2cac97e3b97d7871ba4031aadcc9"


def gcc_trace(root, locks):
    """Trace the old external compiler hashes, without inferring a seed from an MPI path."""
    trace = {}
    for rel, fingerprint in sorted(locks.items()):
        if not rel.startswith("environments/gcc/"):
            continue
        raw = (root / rel).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == fingerprint, f"Reference lock changed: {rel}")
        data = json.loads(raw)
        nodes = data["concrete_specs"]
        lane = "/".join(Path(rel).parts[1:3])
        trace[lane] = []
        for key, node in nodes.items():
            if node["name"] != "gcc" or not node.get("external"):
                continue
            users, producers = set(), set()
            for parent in nodes.values():
                for edge in parent.get("dependencies") or []:
                    if edge.get("hash") != key:
                        continue
                    role = sorted((edge.get("parameters") or {}).get("virtuals") or [])
                    name = scope["label"](scope["identity"](parent))
                    users.add(name + (" [" + ",".join(role) + "]" if role else ""))
                    if parent["name"] == "gcc" and not parent.get("external") and set(role) & {"c", "cxx", "fortran"}:
                        producers.add(name)
            external = scope["label"](scope["identity"](node))
            entry = dict(spec=external, hash=key, consumers=sorted(users), builds_gcc=sorted(producers),
                         root=any(r.get("hash") == key for r in data["roots"]))
            trace[lane].append(entry)
            print(lane, external, "directly compiled GCC:", ", ".join(sorted(producers)) or "no recorded edge",
                  "| direct consumers:", ", ".join(sorted(users)[:5]) or "none")
    return trace


def seed_offer(values, reference, catalog, offers):
    shared = values["shared"]
    seed = scope["identity"](shared["compiler"]["build_with"])
    rel = shared["catalog_scopes"]["compiler"]
    print("Saved GCC seed", scope["label"](seed), "| selected scope", rel)
    def only(entries):
        rows = [e for k, e, s in entries if k == seed and s == rel]
        return rows[0] if len(rows) == 1 else None
    before = only(scope["scope_externals"](reference, values))
    after = only(offers)
    print("Seed scope, retained and candidate:",
          [(e.get("prefix"), e.get("modules") or []) if e else "missing or ambiguous"
           for e in (before, after)])
    if not before or not after or before != after or not after.get("prefix"):
        return None
    return dict(spec=scope["label"](seed), prefix=after["prefix"].rstrip("/"),
                modules=after.get("modules") or [], scope=rel)


def check_offers(result, catalog, values, reference=None):
    offers = scope["scope_externals"](catalog, values)
    seed = None
    if reference is not None:
        seed = seed_offer(values, reference, catalog, offers)
        if not seed:
            result["hold"].append("Saved GCC seed scope changed or missing. Check the prefix, modules and compiler paths.")
        else:
            result["gcc_seed"] = seed
    for item in result["locked_checks"]:
        spec = item.get("candidate", item["spec"])
        if spec.startswith("glibc@"):
            continue
        if reference is not None and spec.startswith("gcc@"):
            scopes = [s["path"] for s in read(catalog / "manifest.yaml")["scopes"]
                      if s.get("kind") == "compiler" and s.get("name") == "gcc"
                      and "gcc@" + str(s.get("version")) == spec]
            print("Previous external", spec, item["prefix"], item["modules"],
                  "| catalog version scopes:", ", ".join(scopes) or "none")
        for lane in item["lanes"]:
            side = "shared" if lane.startswith("gcc/") else "platform"
            selected = set(values["catalog_scopes"].values()) | set(values[side]["catalog_scopes"].values())
            matches = [e for k, e, s in offers if s in selected and scope["label"](k) == spec
                       and (not item["prefix"] or str(e.get("prefix", "")).rstrip("/") == item["prefix"])
                       and (not item["modules"] or item["modules"] == e.get("modules"))]
            if matches:
                continue
            if (seed and lane.startswith("gcc/") and spec.startswith("gcc@") and spec != seed["spec"]
                    and item["status"] == "MATCH" and item["prefix"]):
                # The baseline and live provider checks still apply. The candidate
                # includes the explicit seed scope, not every old compiler scope.
                item.setdefault("historical_gcc_lanes", []).append(lane)
                print(lane, spec, "matched the live inventory. Candidate seed:", seed["spec"])
                continue
            offered = [(e.get("prefix"), e.get("modules") or []) for k, e, s in offers
                       if s in selected and scope["label"](k) == spec]
            result["hold"].append(f"{lane} cannot match {spec} at {item['prefix']} with modules "
                                  f"{item['modules']} in selected scopes. Candidates: {offered}")


def refresh(run, root, reference, values, locks):
    probe = Path((run / "clean-probe.path").read_text().strip())
    require(probe.resolve().parent == run.resolve() and not probe.is_symlink()
            and probe.name.startswith("probe.") and (probe / "login-check.txt").stat().st_size,
            "Need the completed clean login comparison")
    profile = probe / "profile.yaml"
    old, live = read(reference / "profile.yaml"), read(profile)
    require(old["system"]["name"] == live["system"]["name"] == "blueback"
            and old["node_types"] == live["node_types"] and old["node_types"],
            "The saved node definitions differ. Preserve the old catalog.")
    delta = compare(old, live)
    require(delta == json.loads((probe / "delta.json").read_text()), "Saved comparison changed")
    inventory(locks, root, old, live)
    subprocess.run([str(Path(os.environ["INSPECTOR"]) / "cluster-inspector"), "verify", str(profile)], check=True)
    release, commit = os.environ["BB_RELEASE"], os.environ["BB_COMMIT"]
    trial = os.environ["BB_NEW"]
    require((trial, release) == ("blueback-trial-002", "blueback-catalog-002"),
            "Unexpected trial or catalog release. Use the Trial 002 launcher.")
    reference_release = read(reference / "manifest.yaml")["release"]
    require(values["release"] != trial and reference_release != release,
            "The candidate IDs must differ from the retained inputs")
    parent = Path(os.environ["STATIC_ROOT"]) / "blueback/static"
    catalog = parent / release
    require(parent.is_dir() and not catalog.is_symlink() and catalog.resolve() != reference.resolve()
            and root.resolve() not in catalog.resolve().parents, "Check restricted catalog parent and release ID")
    receipt = run / "refresh.json"
    catalog_commit = commit
    upgrade = False
    if receipt.exists():
        require(not receipt.is_symlink(), "Unexpected receipt symlink")
        previous = json.loads(receipt.read_text())
        catalog_commit = previous.get("catalog_commit", previous["commit"])
        require(catalog_commit in (commit, ORIGINAL_REFRESH), "Unrecognized catalog source")
        if previous["commit"] != commit:
            upgrade = (previous["commit"] == ORIGINAL_REFRESH and previous["status"] == "HOLD"
                       and not (run / "new-session").exists() and not (run / "refresh-created").exists()
                       and previous["observed_sha256"] == scope["sha"](profile)
                       and previous["catalog"] == str(catalog.resolve())
                       and previous["reference_trial_release"] == values["release"]
                       and previous["reference_catalog_release"] == reference_release
                       and previous["delta"] == delta)
            require(upgrade, "Only a verified pre-session hold may be re-evaluated with this revision")
        require(previous.get("trial_release") == trial and previous.get("catalog_release") == release,
                "Existing refresh receipt belongs to another run. Preserve it and its catalog.")
        require(previous["candidate"] == digest(catalog) and previous["reference"] == digest(reference)
                and previous["locks"] == locks and previous["probe"] == str(probe),
                "Refresh inputs changed. Preserve the existing evidence.")
    else:
        require(not catalog.exists(), f"Untracked release already exists at {catalog}. Do not overwrite it.")
        print("Rendering a separate static catalog at", catalog, flush=True)
        subprocess.run([os.environ["CSE_PYTHON"], os.environ["STACK_COMPOSER"], "render-static",
                        "--profile", str(profile), "--templates", str(CONTENT / "templates"),
                        "--template-set", "v6", "--output-root", os.environ["STATIC_ROOT"],
                        "--release", release, "--rendered-at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "--source-repo", "stack-content", "--source-commit", commit], check=True, umask=0o027)
    validate_catalog(catalog, profile, release, catalog_commit)
    result = scope["review"](values, reference, root, locks, old, live, delta, refresh=True)
    result["gcc_trace"] = gcc_trace(root, locks)
    check_offers(result, catalog, values, reference)
    result.update(status="HOLD" if result["hold"] else "READY", reference=digest(reference),
                  candidate=digest(catalog), catalog=str(catalog.resolve()), release=release,
                  trial_release=trial, catalog_release=release,
                  reference_trial_release=values["release"], reference_catalog_release=reference_release,
                  probe=str(probe), observed_sha256=scope["sha"](profile), locks=locks,
                  commit=commit, catalog_commit=catalog_commit, delta=delta, node_types_reused=sorted(old["node_types"]))
    if upgrade:
        # Retain the exact original receipt. Never modify the catalog, locks or probe.
        archived = run / ("refresh-hold-" + scope["sha"](receipt) + ".json")
        if not archived.exists():
            with archived.open("xb") as stream:
                stream.write(receipt.read_bytes())
        require(archived.read_bytes() == receipt.read_bytes(), "Prior hold archive changed")
        print("Original review preserved:", archived)
        staged = run / ("refresh-" + commit + ".pending")
        save(staged, result)
        staged.replace(receipt)
    elif receipt.exists():
        require(result == previous, "Previous review or filesystem state changed. Preserve both records.")
    else:
        save(receipt, result)
    print("TRIAL", trial, "CATALOG", release, catalog)
    for line in result["roles"] + result["core"] + result["replacements"]:
        print(line)
    for reason in result["hold"]:
        print("HOLD", reason)
    require(not result["hold"], "Review only the listed discrepancies. No solve was started.")
    print("Catalog verified. Saved node definitions reused without probing.")
    recipe = builtin(Path(os.environ["SPACK_USER_STATE_ROOT"]), values)
    (run / "builtin.path").write_text(str(recipe) + "\n")


def locked_after(run, root, values, provenance):
    receipt = json.loads((run / "refresh.json").read_text())
    locks = base["locks"](root, values)
    current, _, _ = scope["read_locks"](root, locks)
    approved = {(row.get("candidate", row["spec"]), row["prefix"], tuple(row["modules"]), lane)
                for row in receipt["locked_checks"] for lane in row["lanes"]
                if lane not in row.get("historical_gcc_lanes", [])}
    seed = receipt.get("gcc_seed")
    if seed:
        for lane in receipt["gcc_trace"]:
            entries = [(k, p, m) for (k, p, m), lanes in current.items()
                       if lane in lanes and k[0] == "gcc"]
            require(entries and all(scope["label"](k) == seed["spec"] and p == seed["prefix"]
                                    and (not m or list(m) == seed["modules"]) for k, p, m in entries),
                    f"{lane} external GCC does not match the approved seed. Review before intake.")
            approved.update((seed["spec"], p, m, lane) for k, p, m in entries)
    observed = {(scope["label"](k), p, m, lane) for (k, p, m), lanes in current.items() for lane in lanes}
    report = {"trial_release": receipt["trial_release"], "catalog_release": receipt["catalog_release"],
              "added_or_changed": sorted(observed - approved), "removed": sorted(approved - observed)}
    print(json.dumps(report, indent=2))
    require(not report["added_or_changed"], "New external selection requires review before intake")
    required = {k for k in approved if k[0].startswith(("openssl@", "cray-mpich@", "glibc@"))}
    require(required <= observed, "Expected external missing after solve. Review before intake.")
    manifest = read(root / "workspace-manifest.yaml")
    require(values["release"] == receipt["trial_release"] == os.environ["TRIAL_RELEASE"] and
            manifest["catalog"]["release"] == receipt["catalog_release"] == os.environ["CATALOG_RELEASE"],
            "Workspace release identity differs from the session or receipt")
    save(provenance, dict(
        trial_release=receipt["trial_release"], catalog_release=receipt["catalog_release"],
        reference_trial_release=receipt["reference_trial_release"],
        reference_catalog_release=receipt["reference_catalog_release"],
        recorded_at=datetime.now(timezone.utc).isoformat(), stage="verified-locks",
        source_commit=receipt["commit"], catalog_source_commit=receipt.get("catalog_commit", receipt["commit"]),
        catalog_digest=receipt["candidate"],
        hardening_scope=values["build"]["hardening"]["scope"],
        refresh_sha256=scope["sha"](run / "refresh.json"),
        workspace_manifest_sha256=scope["sha"](root / "workspace-manifest.yaml"),
        locks=locks))


def main():
    run = Path(os.environ["BB_RUN"])
    if sys.argv[1] == "workspace":
        root = Path(os.environ["BUILD_WORKSPACE"])
        manifest = read(root / "workspace-manifest.yaml")
        data = manifest["input_digests"]
        receipt = json.loads((run / "refresh.json").read_text())
        require(manifest["catalog"]["release"] == receipt["catalog_release"] == os.environ["CATALOG_RELEASE"]
                and os.environ["TRIAL_RELEASE"] == receipt["trial_release"],
                "Rendered trial or catalog release differs from the refresh")
        require(data["catalog"] == digest(root / "catalog") == receipt["candidate"] and
                data["values"] == base["file_digest"](Path(os.environ["BUILD_VALUES"])),
                "Rendered inputs differ from the approved refresh")
        require(len(list(root.glob("environments/*/*/spack.yaml"))) == 8, "Expected eight rendered environments")
        return
    if sys.argv[1] == "overlays":
        changes = json.loads(Path(sys.argv[2]).read_text())["overlays"]
        allowed = "cse_trials/packages/miniforge3"
        pending = (set(changes["changed"]) | set(changes["candidate_only"])) - {allowed}
        pending.update(changes["retained_only"])
        recipe = Path("package-repos/spack_repo") / allowed / "package.py"
        require(recipe.read_bytes() == (SCRIPTS.parent / "templates" / recipe).read_bytes(),
                "Unexpected Miniforge overlay")
        require(not pending, "Overlay review required before solving: " + ", ".join(sorted(pending)))
        return
    if sys.argv[1] == "finish":
        locked_after(run, Path(os.environ["BUILD_WORKSPACE"]), read(Path(os.environ["BUILD_VALUES"])), Path(sys.argv[2]))
        return
    root = Path(os.environ["BASELINE_WORKSPACE"])
    reference = Path(os.environ["BB_REFERENCE_CATALOG"])
    values, locks, _ = base["baseline"](root, reference, Path(os.environ["BASELINE_VALUES"]))
    refresh(run, root, reference, values, locks)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError, subprocess.CalledProcessError) as error:
        sys.exit(f"STOP — catalog refresh: {error}")
