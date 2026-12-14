#!/usr/bin/env python3
"""Blueback trial checks. Only review-legacy writes a separate run receipt."""
import argparse
from datetime import datetime, timezone
import getpass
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


def file_digest(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_record():
    run = Path(os.environ["BB_RUN"])
    require(run.is_absolute() and run.is_dir() and not run.is_symlink(),
            "check the private Blueback run directory")
    return run / "reviewed-baseline.json"


def legacy_identity(root, manifest, catalog):
    meta = manifest["catalog"]
    require("input_digests" not in manifest and manifest.get("schema_version") == 1
            and manifest.get("kind") == "initialized-workspace"
            and manifest.get("blueprint") == "cse-initial-conversion-trials"
            and meta.get("system") == "blueback" and meta.get("workspace_root") == "catalog"
            and meta.get("release") and manifest.get("values"),
            "unsupported legacy workspace identity; review the original manifest")
    require(catalog.resolve() == (root / "catalog").resolve(),
            "legacy review requires the retained workspace catalog snapshot")
    data = read(catalog / "manifest.yaml")
    require(data["system"]["name"] == "blueback" and data["release"] == meta["release"]
            and (catalog / "profile.yaml").is_file(), "wrong or incomplete legacy catalog")


def review_legacy(root, catalog, fallback):
    manifest_path = root / "workspace-manifest.yaml"
    manifest_hash = file_digest(manifest_path)
    manifest = read(manifest_path)
    if "input_digests" in manifest:
        print("PRESENT — checking original digests. Legacy review is disabled.")
        baseline(root, catalog, fallback)
        print("Original inputs and eight locks passed. Retry the baseline.")
        return
    print("LEGACY — no original input_digests. Checking retained evidence.")
    legacy_identity(root, manifest, catalog)
    target = legacy_record()
    if target.exists():
        baseline(root, catalog, fallback)
        print("Existing review still matches. Retry the baseline.")
        return
    meta = manifest["catalog"]
    require(root.name == os.environ["TRIAL_RELEASE"] and
            meta["release"] == os.environ["CATALOG_RELEASE"], "wrong saved trial or catalog")
    other = Path(os.environ.get("BB_VERIFIED_CATALOG") or meta.get("source_root") or "")
    require(other.is_absolute() and other.is_dir() and not other.samefile(catalog),
            "need the separate approved static catalog; see BB_VERIFIED_CATALOG")
    catalog_hash = digest(catalog)
    require(digest(other) == catalog_hash, "catalog copies differ; stop for review")
    print("Catalog snapshot matches", other)
    snapshot = root / "inputs/cse-trials-build-values.yaml"
    evidence = Path(os.environ["BUILD_EVIDENCE"])
    candidates = [snapshot]
    if os.environ.get("CSE_OPERATOR_SESSION_ROOT"):
        session = Path(os.environ["CSE_OPERATOR_SESSION_ROOT"])
        candidates += sorted(session.glob("blueback-update.*/recorded-build-values.yaml"))
    if evidence.is_dir():
        candidates += sorted(evidence.glob("*/recorded-build-values.yaml"))
        candidates += [evidence / "inputs/cse-trials-build-values.yaml"]
    # Prefer retained values over a mutable source checkout. Never pick between
    # different old records based on timestamp alone.
    retained = {file_digest(p) for p in candidates if p.is_absolute() and p.is_file()}
    candidates += [Path(manifest["values"]), fallback]
    if os.environ.get("BB_VERIFIED_VALUES"):
        approved = Path(os.environ["BB_VERIFIED_VALUES"])
        require(approved.is_absolute() and approved.is_file(), "check BB_VERIFIED_VALUES path")
        candidates.insert(0, approved)
    files = []
    for p in candidates:
        if p.is_absolute() and p.is_file() and not any(p.samefile(q) for q in files):
            files.append(p)
            print("Values candidate", file_digest(p), p)
    require(files, "no retained values; recover the approved values for this release")
    require(len(retained) <= 1 or snapshot.is_file() or os.environ.get("BB_VERIFIED_VALUES"),
            "multiple retained values revisions; identify the approved BB_VERIFIED_VALUES")
    path = files[0]
    values_hash = file_digest(path)
    peers = [p for p in files[1:] if file_digest(p) == values_hash]
    require(peers, "need matching retained values evidence; see BB_VERIFIED_VALUES")
    if snapshot.is_file():
        require(file_digest(snapshot) == file_digest(path), "workspace values differ from review copy")
    values = read(path)
    hashes = validate_baseline(root, values)
    print("Release", root.name, "catalog", meta["release"], "8/8 locks structurally valid")
    print("Matching values:", path, "and", peers[0])
    for rel, sha in sorted(hashes.items()):
        print(sha, rel)
    print_selections(values)
    # Capture a prospective review, never manufacture historical input digests.
    record = dict(kind="blueback-legacy-review-v1", workspace=str(root.resolve()),
                  manifest=manifest_hash, catalog=catalog_hash,
                  retained_recipe=repo_fields(values, retained=True),
                  catalog_reference=str(other), values=values_hash,
                  values_reference=str(path), corroboration=str(peers[0]), locks=hashes,
                  reviewed_by=getpass.getuser(),
                  reviewed_at=datetime.now(timezone.utc).isoformat())
    print("Current review only. Original input digests remain unavailable.")
    print("Confirm the prior approved catalog, values, selections and lock evidence before accepting.")
    with open("/dev/tty", "r", encoding="utf-8") as tty:
        print("Type REVIEWED to record this baseline, or Enter to stop: ", end="", flush=True)
        require(tty.readline().strip() == "REVIEWED", "review cancelled; no record saved")
    require(record["manifest"] == file_digest(manifest_path) and
            record["catalog"] == digest(catalog) == digest(other) and
            record["values"] == file_digest(path) == file_digest(peers[0]) and
            locks(root, values) == hashes, "inputs changed during review")
    with target.open("x", encoding="utf-8") as f:
        json.dump(record, f, sort_keys=True, indent=2)
        f.write("\n")
    print("Current review saved separately:", target)


def legacy_baseline(root, manifest, catalog):
    legacy_identity(root, manifest, catalog)
    receipt = legacy_record()
    require(receipt.is_file() and not receipt.is_symlink(),
            "LEGACY: missing input_digests. Use Retained input recovery in MONDAY.md.")
    record = json.loads(receipt.read_text())
    require(isinstance(record, dict), "invalid legacy review record")
    require(record["kind"] == "blueback-legacy-review-v1"
            and record["workspace"] == str(root.resolve())
            and record["manifest"] == file_digest(root / "workspace-manifest.yaml")
            and record["catalog"] == digest(catalog), "legacy manifest or catalog changed")
    path = Path(record["values_reference"])
    require(record["values"] == file_digest(path), "reviewed legacy values changed")
    values = read(path)
    hashes = validate_baseline(root, values)
    require(record["locks"] == hashes, "legacy locks changed after review")
    print("Using reviewed legacy reference. Historical digests unavailable.", file=sys.stderr)
    return values, hashes, path


def baseline(root, catalog, fallback):
    manifest = read(root / "workspace-manifest.yaml")
    require(manifest["catalog"]["system"] == "blueback", "wrong baseline system")
    if "input_digests" not in manifest:
        return legacy_baseline(root, manifest, catalog)
    if os.environ.get("BB_RUN"):
        require(not legacy_record().exists(), "reviewed legacy manifest was replaced")
    hashes = manifest["input_digests"]
    require(isinstance(hashes, dict) and hashes.get("catalog") and hashes.get("values"),
            "incomplete input_digests; recover the original manifest, do not rebaseline")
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
    return values, validate_baseline(root, values), path


def validate_baseline(root, values):
    require(values["system"]["name"] == "blueback" and values["workspace"]["role"] == "build"
            and values["release"] == root.name, "wrong baseline system, role or release")
    require(values["shared"]["compiler"]["name"] == "gcc" and
            values["platform"]["compiler"]["name"] == "cce", "review unexpected compiler pair")
    for key in ("shared", "platform"):
        mpi = values[key]["mpi"]
        require(mpi["name"] == "cray-mpich" and mpi["source"] == "external",
                "review unexpected MPI selection")
    repo_fields(values, retained=True)
    return locks(root, values)


RECIPE_ORIGIN = "https://github.com/spack/spack-packages.git"
RECIPE_TAG = "v2026.06.0"
RECIPE_COMMIT = "d4f7c711a6a42f1c4d551c8fd10fce9a11340a81"


def repo_fields(values, *, retained):
    role = "retained" if retained else "candidate"
    spack = values.get("spack")
    require(isinstance(spack, dict) and spack.get("commit"),
            f"{role} spack.commit missing; recover the approved Spack tool record")
    repo = values.get("package_repo")
    require(isinstance(repo, dict) and repo.get("git") == RECIPE_ORIGIN,
            f"{role} package_repo.git differs from the approved recipe origin")
    require(repo.get("tag") == RECIPE_TAG,
            f"{role} package_repo.tag missing or different from {RECIPE_TAG}")
    # Prior to September 19 the values writer recorded only the origin and tag.
    # Preserve that absence. A present but invalid commit is never a legacy case.
    if retained and "commit" not in repo:
        require(not any(k in repo for k in ("local_path", "local_checkout"))
                and values.get("build", {}).get("hardening", {}).get("scope") != "closure",
                "retained package_repo.commit missing from a pinned workspace")
    else:
        require(repo.get("commit") == RECIPE_COMMIT,
                f"{role} package_repo.commit missing or different from the approved pin")
    return {"package_repo.git": repo["git"], "package_repo.tag": repo["tag"],
            "package_repo.commit": repo.get("commit")}


def selected(values, *, retained=True):
    result = {"architecture": values["architecture"], "catalog_scopes": values["catalog_scopes"]}
    for key in ("shared", "platform"):
        for item in ("compiler", "mpi", "catalog_scopes"):
            result[key + "." + item] = values[key][item]
    result.update(repo_fields(values, retained=retained))
    for field in ("source", "version", "commit"):
        require(values["spack"].get(field), f"missing spack.{field}")
        result["spack." + field] = values["spack"][field]
    return result


def print_selections(values):
    report = selected(values)
    if report["package_repo.commit"] is None:
        print("RECIPE TAG ONLY: previous commit unrecorded. Require the approved pin in step 4.")
    print(yaml.safe_dump(report, sort_keys=False))


def compare(old, new, root, hashes):
    a, b = selected(old), selected(new, retained=False)
    if a["package_repo.commit"] is None:
        # Both origins and tags and the candidate pin were checked above.
        print("RECIPE TAG ONLY: previous commit unrecorded. Candidate pin:", b["package_repo.commit"])
        del a["package_repo.commit"]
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
    parser.add_argument("action", choices=("process-check", "review-legacy", "inspect", "selections", "compare", "finish"))
    args = parser.parse_args()
    if args.action == "process-check":
        process_check()
        return
    env = os.environ
    root = Path(env["BASELINE_WORKSPACE"])
    if args.action == "review-legacy":
        review_legacy(root, Path(env["CATALOG"]), Path(env["BASELINE_VALUES"]))
        return
    catalog = Path(env["CATALOG"])
    reference = Path(env.get("BB_REFERENCE_CATALOG", env["CATALOG"]))
    old, hashes, path = baseline(root, reference, Path(env["BASELINE_VALUES"]))
    if reference.resolve() != catalog.resolve():
        receipt = json.loads(Path(env["BB_CATALOG_RECEIPT"]).read_text())
        require(receipt["status"] == "READY" and receipt["locks"] == hashes and
                receipt["reference"] == digest(reference) and
                receipt["catalog"] == str(catalog.resolve()) and
                receipt["candidate"] == digest(catalog) and
                receipt.get("trial_release") == env["TRIAL_RELEASE"] and
                receipt.get("catalog_release") == receipt["release"] == env["CATALOG_RELEASE"] and
                read(catalog / "manifest.yaml")["release"] == env["CATALOG_RELEASE"],
                "catalog refresh receipt does not match this session")
    if args.action == "selections":
        selections(old)
        return
    print("Verified baseline catalog, eight locks and values at", path)
    if args.action == "inspect":
        print_selections(old)
        return
    new = read(Path(env["BUILD_VALUES"]))
    compare(old, new, root, hashes)
    require(new["release"] == env["TRIAL_RELEASE"], "session and candidate release differ")
    print("Provider, architecture, scope, Spack and recipe selections match.")
    if args.action == "finish":
        workspace = Path(env["BUILD_WORKSPACE"])
        manifest = read(workspace / "workspace-manifest.yaml")
        if reference.resolve() != catalog.resolve():
            require(manifest["catalog"]["release"] == env["CATALOG_RELEASE"], "workspace catalog release differs")
        require(isinstance(manifest.get("input_digests"), dict),
                "new workspace lacks input_digests; check Composer before proceeding")
        require(manifest["input_digests"]["values"] == "sha256:" + hashlib.sha256(
            Path(env["BUILD_VALUES"]).read_bytes()).hexdigest(), "values changed since render")
        require(digest(workspace / "catalog") == digest(Path(env["CATALOG"])) ==
                manifest["input_digests"].get("catalog"),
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
    except KeyError as exc:
        sys.exit(f"Blueback check stopped: missing required field or session variable {exc}")
    except (OSError, ValueError, TypeError, AttributeError, yaml.YAMLError, subprocess.SubprocessError) as exc:
        sys.exit(f"Blueback check stopped: {exc}")
