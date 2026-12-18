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


def recipe_candidates(root, values):
    """Restrict discovery to saved paths, CSE state and known Spack checkout locations."""
    explicit = os.environ.get("BB_BUILTIN")
    if explicit:
        yield "explicit BB_BUILTIN", Path(explicit)
        return
    if os.environ.get("CSE_BUILTIN_REPO_PATH"):
        yield "operator", Path(os.environ["CSE_BUILTIN_REPO_PATH"])
    if os.environ.get("CSE_RESTRICTED_ROOT"):
        store = Path(os.environ["CSE_RESTRICTED_ROOT"]) / "recipes/spack-packages" / base["RECIPE_COMMIT"]
        if store.is_dir():
            yield "shared recipes", store
    repo = values["package_repo"]
    for label, key in (("retained values", repo.get("local_path")),
                       ("retained checkout", repo.get("local_checkout"))):
        if key:
            yield label, Path(key)
    workspace = os.environ.get("BASELINE_WORKSPACE")
    if workspace:
        config = Path(workspace) / "configs/common/repos.yaml"
        if config.is_file():
            try:
                saved = (read(config).get("repos") or {}).get("builtin")
                if isinstance(saved, dict):
                    saved = saved.get("destination")
                if isinstance(saved, str) and Path(saved).is_absolute():
                    yield "retained destination", Path(saved)
            except (ValueError, OSError, yaml.YAMLError) as error:
                print("Cannot inspect retained repository configuration:", error)
    for name in ("WORK_ROOT", "BB_RUN"):
        if os.environ.get(name):
            location = Path(os.environ[name]) / "spack-packages"
            if location.is_dir():
                yield name, location
    # The standard CSE launch context is login/all. Multiple contexts can
    # contain clean clones at exactly the same admitted commit.
    caches = [root / "cache/login/all", root / "cache"]
    if os.environ.get("SPACK_USER_CACHE_PATH"):
        caches.append(Path(os.environ["SPACK_USER_CACHE_PATH"]))
    for cache in caches:
        for checkout in sorted((cache / "package_repos").glob("*/spack-repo-index.yaml")):
            yield "CSE cache", checkout.parent
    def warn(error):
        print("Cannot inspect recipe path:", error)
    for parent, dirs, files in os.walk(root, onerror=warn):
        dirs[:] = sorted(d for d in dirs if d not in {".git", "gpg", ".spack-env"})
        if "spack-repo-index.yaml" in files:
            yield "CSE state", Path(parent)
            dirs[:] = []
        elif "repo.yaml" in files:
            if Path(parent).name == "builtin":
                yield "CSE state", Path(parent)
            dirs[:] = []
    for checkout in sorted((Path.home() / ".spack/package_repos").glob("*/spack-repo-index.yaml")):
        yield "Spack default cache", checkout.parent


def builtin(root, values, run):
    saved = run / "builtin.path"
    require(not saved.is_symlink(), "Unexpected builtin.path symlink")
    if saved.exists():
        candidates = [("saved selection", Path(saved.read_text().strip()))]
    else:
        candidates = recipe_candidates(root, values)
    checked, valid = set(), []
    print("Required local recipes:", base["RECIPE_TAG"], base["RECIPE_COMMIT"])
    for label, item in candidates:
        try:
            require(item.is_absolute(), "use an absolute recipe path")
            if item.name in {"repo.yaml", "spack-repo-index.yaml"}:
                item = item.parent
            if (item / "spack-repo-index.yaml").is_file():
                item = item / "repos/spack_repo/builtin"
            item = item.resolve()
            if item in checked:
                continue
            checked.add(item)
            path, checkout = build["approved_builtin_path"](
                item, base["RECIPE_COMMIT"], base["RECIPE_ORIGIN"])
            valid.append((path, checkout, label))
            print("Verified", label, path)
        except (build["InputError"], OSError, ValueError, yaml.YAMLError) as error:
            print("Rejected", label, item, error)
    print(f"Verified {len(valid)} of {len(checked)} distinct recipe directories")
    if not valid:
        if saved.exists():
            raise ValueError("Saved recipe selection no longer verifies. Restore its original checkout.")
        if os.environ.get("BB_BUILTIN"):
            raise ValueError("BB_BUILTIN did not verify. Check the rejection above or unset the override.")
        print("CSE state:", root, "| default cache:", Path.home() / ".spack/package_repos")
        if checked:
            raise ValueError("No candidate passed admission. Review the rejection reasons above. See Recipe location.")
        raise ValueError("No local recipe checkout found. See Recipe location for a checkout outside these paths.")
    path, checkout, label = valid[0]
    print("Selected", label, path)
    if any(part in (".spack", "cse-spack", "package_repos") for part in checkout.parts) or Path.home() in checkout.parents:
        print("TEAM ACCESS REVIEW: builder-local recipe candidate. Verify shared access before handoff.")
    record = run / "recipe-selection.json"
    if record.exists():
        previous = json.loads(record.read_text())
        require(previous["path"] == str(path) and previous["commit"] == base["RECIPE_COMMIT"]
                and previous["checkout"] == str(checkout) and previous["origin"] == base["RECIPE_ORIGIN"],
                "Recipe selection differs from recorded checkout")
    else:
        save(record, dict(path=str(path), checkout=str(checkout), origin=base["RECIPE_ORIGIN"],
                          commit=base["RECIPE_COMMIT"], tag=base["RECIPE_TAG"], selected_from=label,
                          equivalent_checkouts=[str(p) for p, _, _ in valid]))
    if not saved.exists():
        with saved.open("x") as stream:
            stream.write(str(path) + "\n")
    return path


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


RECIPE_REFRESH = "044039888d3579d1b7e9a6eed5e89f9979db2a1b"
GCC_REFRESH = "cf188fbc837b0b791d348246d8b919f8811c54c6"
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
    catalog_commit = review_commit = commit
    upgrade = False
    if receipt.exists():
        require(not receipt.is_symlink(), "Unexpected receipt symlink")
        previous = json.loads(receipt.read_text())
        catalog_commit = previous.get("catalog_commit", previous["commit"])
        require(catalog_commit in (commit, ORIGINAL_REFRESH, GCC_REFRESH, RECIPE_REFRESH), "Unrecognized catalog source")
        # Preserve the accepted review byte for byte across recipe and build-values repairs.
        # Full receipt equality below still binds the probe, digests, selections and locks.
        if previous["commit"] in (GCC_REFRESH, RECIPE_REFRESH) and previous["status"] == "READY":
            review_commit = previous["commit"]
        elif previous["commit"] != commit:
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
                  commit=review_commit, catalog_commit=catalog_commit, delta=delta, node_types_reused=sorted(old["node_types"]))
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


def review_legacy(stage, names, logs, templates, selection):
    """No recorded source inventory. Show a local comparison and require explicit admission."""
    import difflib

    lines = []
    for name in names:
        source = stage / "package-repos/spack_repo" / name
        reference = (templates / "package-repos/spack_repo" / name if name.endswith("/hdf5")
                     else Path(os.environ["CSE_BUILTIN_REPO_PATH"]) / "packages/netlib_lapack")
        require((reference / "package.py").is_file(), "Missing pinned comparison for " + name)
        def files(root):
            return {p.relative_to(root) for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        for path in sorted(files(source) | files(reference)):
            def text(root):
                file = root / path
                return file.read_bytes().decode().splitlines(True) if file.exists() else []
            lines.extend(difflib.unified_diff(text(reference), text(source),
                         "pinned/" + name + "/" + str(path), "retained/" + name + "/" + str(path)))
    report = logs / "local-recipe-review.diff"
    report.write_text("".join(lines), encoding="utf-8")
    token = hashlib.sha256(json.dumps(selection, sort_keys=True).encode()).hexdigest()
    print("No historical overlay inventory. Local comparison:", report, flush=True)
    require(sys.stdin.isatty(), "Review the local comparison and retry in an interactive pane")
    for line in lines:
        print("".join(c if c.isprintable() or c in "\n\t" else repr(c) for c in line), end="")
    print("\nReview ALL retained files and patches above. Enter cancels without applying.")
    answer = input("Only if approved for this trial, type ADMIT " + token[:12] + " > ")
    require(answer == "ADMIT " + token[:12], "Legacy overlay admission cancelled. No changes applied.")
    save(logs / "local-recipe-review.json", {"selection_sha256": token, "files": selection,
         "historical_inventory": False, "operator_review": True, "diff_sha256": scope["sha"](report)})
    return token


def carry_overlays(old, workspace, logs):
    """Admit only the two retained site corrections, before any candidate lock."""
    import shutil
    import tempfile

    templates = SCRIPTS.parent / "templates"
    gate = runpy.run_path(str(templates / "scripts/verify-overlay-inputs.py"))
    comparison = runpy.run_path(str(SCRIPTS / "compare-trial-workspaces.py"))
    packages = comparison["overlay_packages"]
    delta = comparison["overlay_delta"]
    prefix = "cse_trials/packages/"
    hdf5, lapack, forge = [prefix + name for name in ("hdf5", "netlib_lapack", "miniforge3")]

    def verify(root, label):
        errors = gate["check"](root / "package-repos")
        require(not errors, label + " overlay inventory needs review: " + "; ".join(errors[:5]))

    def unlocked():
        require(not any((workspace / "environments").rglob("spack.lock")),
                "Existing candidate locks. Use focused overlay recovery before changing recipes.")

    old, workspace = old.resolve(), workspace.resolve()
    require(old != workspace and old not in workspace.parents and workspace not in old.parents,
            "Expected separate trial workspaces")
    verify(workspace, "Candidate")
    baseline, current, pinned = packages(old), packages(workspace), packages(templates)
    before = delta(old, workspace)
    save(logs / "overlays-before.json", {"overlays": before})
    for kind in ("retained_only", "candidate_only", "changed"):
        for name in before[kind]:
            print("Overlay", kind, name, flush=True)
    require(current.get(forge) == pinned[forge], "Unexpected Miniforge overlay or support files")
    # Only a pristine tracked HDF5 recipe may be replaced. Never overwrite a candidate edit.
    require(current.get(hdf5) in (pinned[hdf5], baseline.get(hdf5)) and hdf5 in current,
            "HDF5 differs from both the pinned and retained recipes")
    changes = set(before["retained_only"]) | set(before["changed"])
    pending = (changes - {forge, hdf5, lapack}) | (set(before["candidate_only"]) - {forge, hdf5})
    reviewed = {forge}
    if comparison["reviewed_cmake_update"](baseline, current):
        reviewed.add(comparison["CMAKE_KEY"])
        pending.discard(comparison["CMAKE_KEY"])
        print("Keeping reviewed Trial 002 CMake bootstrap correction")
    if lapack in before["changed"]:
        pending.add(lapack)
    require(not pending, "Overlay review required before solving: " + ", ".join(sorted(pending)))
    carry = sorted(changes & {hdf5, lapack})
    legacy_review = None
    if carry:
        unlocked()
        inventory = old / "package-repos/overlay-inventory.json"
        legacy = not inventory.exists() and not inventory.is_symlink()
        if legacy:
            gate["snapshot"](old / "package-repos")
        else:
            verify(old, "Retained")
        require(gate["repository_identity"](old / "package-repos/spack_repo/cse_trials/repo.yaml") ==
                ("cse_trials", "v2.0"),
                "Retained overlay namespace or API differs from Trial 002")
        # Freeze complete reviewed directories before any dry run. Never execute old helpers.
        with tempfile.TemporaryDirectory(dir=logs, prefix="carry-") as temp:
            stage = Path(temp)
            commands = []
            for name in carry:
                module = name.split("/")[-1]
                source = stage / "package-repos/spack_repo" / name
                shutil.copytree(old / "package-repos/spack_repo" / name, source, symlinks=True)
                require(gate["scan_files"](source) == baseline[name], "Changed retained input: " + name)
                commands.append(["./cse-build", "login", "overlay", "apply", "--package",
                                 module.replace("_", "-"), "--from", str(source)])
            if legacy:
                legacy_review = review_legacy(stage, carry, logs, templates, {k: baseline[k] for k in carry})
            for command in commands:
                subprocess.run(command + ["--dry-run"], cwd=workspace, check=True)
            if not legacy:
                verify(old, "Retained")
            require(packages(old) == baseline, "Retained overlays changed during preview")
            for name, command in zip(carry, commands):
                unlocked()
                require(packages(workspace) == current and gate["scan_files"](Path(command[-1])) == baseline[name],
                        "Overlay inputs changed after preview")
                print("Carrying forward", name, flush=True)
                subprocess.run(command, cwd=workspace, check=True)
                current[name] = baseline[name]
                verify(workspace, "Candidate")
                require(packages(workspace) == current, "Unexpected overlay result for " + name)
    if hdf5 in before["candidate_only"]:
        print("Keeping pinned Trial 002 HDF5 recipe and parallel Fortran patch")
    require(packages(old) == baseline and packages(workspace) == current, "Overlay inputs changed during review")
    after = delta(old, workspace)
    require(not after["retained_only"] and set(after["changed"]) <= reviewed
            and set(after["candidate_only"]) <= {forge, hdf5}, "Unexpected differences after overlay carryover")
    receipt = dict(overlays=after, carried=carry, retained=baseline, candidate=current,
                   legacy_admission_sha256=legacy_review,
                   inventory_sha256=scope["sha"](workspace / "package-repos/overlay-inventory.json"),
                   driver_commit=os.environ.get("BB_DRIVER_COMMIT"))
    save(logs / "overlays.json", receipt)
    print("Overlay check passed. Carried", len(carry), "package directories. Evidence", logs / "overlays.json")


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
    overlay_evidence = {}
    if os.environ.get("BB_DRIVER_COMMIT"):
        report = provenance.parent / "overlays.json"
        reviewed = json.loads(report.read_bytes())
        require(reviewed["driver_commit"] == os.environ["BB_DRIVER_COMMIT"]
                and reviewed["inventory_sha256"] == scope["sha"](root / "package-repos/overlay-inventory.json")
                and not runpy.run_path(str(SCRIPTS.parent / "templates/scripts/verify-overlay-inputs.py"))["check"](
                    root / "package-repos"), "Overlay inputs changed during solve")
        overlay_evidence = dict(driver_commit=reviewed["driver_commit"], overlays_sha256=scope["sha"](report),
                                overlay_inventory_sha256=reviewed["inventory_sha256"])
    if os.environ.get("BB_SEED_RECORD"):
        record = Path(os.environ["BB_SEED_RECORD"])
        recovery = json.loads(record.read_bytes())
        require(recovery["workspace"] == str(root) and recovery["source_commit"] == os.environ["BB_COMMIT"]
                and recovery["correction"] == values["build"]["hardening"]["seed_recovery"],
                "Bootstrap retry record does not match the workspace")
        overlay_evidence.update(bootstrap_record_sha256=scope["sha"](record),
                                bootstrap_seed=recovery["seed"], workspace=str(root))
    save(provenance, dict(**overlay_evidence,
        trial_release=receipt["trial_release"], catalog_release=receipt["catalog_release"],
        reference_trial_release=receipt["reference_trial_release"],
        reference_catalog_release=receipt["reference_catalog_release"],
        recorded_at=datetime.now(timezone.utc).isoformat(), stage="verified-locks",
        session_commit=os.environ.get("BB_SESSION_COMMIT", os.environ.get("BB_COMMIT", receipt["commit"])),
        source_commit=os.environ.get("BB_COMMIT", receipt["commit"]), review_commit=receipt["commit"],
        recipe_commit=values["package_repo"].get("commit"), catalog_source_commit=receipt.get("catalog_commit", receipt["commit"]),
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
        carry_overlays(Path(os.environ["BASELINE_WORKSPACE"]), Path(os.environ["BUILD_WORKSPACE"]), Path(sys.argv[2]))
        return
    if sys.argv[1] == "finish":
        locked_after(run, Path(os.environ["BUILD_WORKSPACE"]), read(Path(os.environ["BUILD_VALUES"])), Path(sys.argv[2]))
        return
    root = Path(os.environ["BASELINE_WORKSPACE"])
    reference = Path(os.environ["BB_REFERENCE_CATALOG"])
    values, locks, _ = base["baseline"](root, reference, Path(os.environ["BASELINE_VALUES"]))
    if sys.argv[1] == "recipes":
        receipt = json.loads((run / "refresh.json").read_text())
        require(receipt["status"] == "READY" and receipt["locks"] == locks, "Verify the catalog before recipes")
        builtin(Path(os.environ["SPACK_USER_STATE_ROOT"]), values, run)
        return
    refresh(run, root, reference, values, locks)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError, subprocess.CalledProcessError) as error:
        stage = {"recipes": "local Spack recipes", "overlays": "overlay review"}.get(sys.argv[1], "catalog refresh")
        sys.exit(f"STOP — {stage}: {error}")
