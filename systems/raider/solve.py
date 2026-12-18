"""Bind Raider Trial 002 to its saved catalog and selected concrete providers."""
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILOT = ROOT / "pilots/cse-pilot"
SCRIPTS = PILOT / "scripts"
prep = runpy.run_path(str(HERE / "prepare-catalog.py"))
read, check, sha, digest = (prep[k] for k in ("read", "check", "sha", "digest"))
TRIAL, RELEASE = prep["TRIAL"], prep["RELEASE"]
if os.environ.get("RAIDER_SOLVE_CATALOG") == "raider-catalog-003":
    RELEASE = "raider-catalog-003"
FAMILIES = {"gcc": "12.2.1", "aocc": "4.1.0"}
LANGS = {"c", "cxx", "fortran"}
LANES = ("core", "common", "serial", "mpi-openmpi")


def save(path, data):
    check(not path.is_symlink(), "Unexpected symlink " + str(path))
    if path.exists():
        check(json.loads(path.read_bytes()) == data, "Recorded input changed in " + path.name)
    else:
        prep["write"](path, data)


def resolved_provider(catalog, family, version):
    manifest = read(catalog / "manifest.yaml")
    offers = [s for s in manifest["scopes"] if s["kind"] == "compiler" and s["name"] == family]
    print(family, "catalog versions", [s["version"] for s in offers])
    selected = [s for s in offers if str(s["version"]) == version]
    check(len(selected) == 1, f"{family}@{version} needs one exact compiler scope")
    path = (catalog / selected[0]["path"] / "packages.yaml").resolve()
    check(catalog.resolve() in path.parents, "Unexpected catalog scope")
    rows = read(path)["packages"][family]["externals"]
    key = family + "@" + version
    check(len(rows) == 1 and rows[0]["spec"].split()[0] == key, "Check compiler external " + key)
    item = rows[0]
    prefix = Path(item["prefix"])
    modules = item.get("modules") or []
    drivers = item["extra_attributes"]["compilers"]
    check(prefix.is_absolute() and prefix.is_dir() and all(
        Path(drivers[k]).is_absolute() and prefix.resolve() in Path(drivers[k]).resolve().parents
        and os.access(drivers[k], os.X_OK) for k in LANGS), "Check prefix and drivers for " + key)
    check(all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9+._/@:-]*", m) for m in modules),
          "Review module list for " + key)
    return dict(spec=key, prefix=str(prefix.resolve()), modules=modules, drivers=drivers)


def provider_edges(lock, family, selected):
    nodes = lock["concrete_specs"]
    providers = set()
    for node in nodes.values():
        if node.get("external") or (family == "gcc" and node["name"] != "gcc"):
            continue
        for e in node.get("dependencies", []):
            if not LANGS.intersection(e.get("parameters", {}).get("virtuals", [])):
                continue
            dep = nodes[e["hash"]]
            if dep["name"] == family and dep.get("external"):
                providers.add(e["hash"])
    check(len(providers) == 1, "Expected one external compiler on the " + family + " language edges")
    provider = nodes[providers.pop()]
    ext = provider["external"]
    prefix = ext.get("path") or ext.get("prefix")
    check(str(provider["version"]) == FAMILIES[family] and prefix and Path(prefix).is_absolute()
          and str(Path(prefix).resolve()) == selected["prefix"],
          "Locked compiler version or prefix differs from the catalog for " + family)
    return ext.get("modules") or []


def preflight(run, receipt, ws, catalog):
    base = receipt["baseline"]
    check(receipt["trial"] == TRIAL and receipt["release"] == RELEASE and
          receipt["catalog"] == str(catalog) and receipt["catalog_digest"] == digest(catalog)
          and base["workspace"] == str(ws) and base["prior_seeds"] == ["gcc@12.2.1"]
          and len(base["locks"]) == 8 and not base["missing"] and not base["incomplete"]
          and not receipt["mpi_gaps"] and receipt["spack"] == "pin-checked",
          "Check Raider catalog, Spack, eight reference locks and historical GCC producer")
    diff = base["overlays"]
    reviewed = set()
    comparison = runpy.run_path(str(SCRIPTS / "compare-trial-workspaces.py"))
    if diff and comparison["CMAKE_KEY"] in diff["changed"]:
        packages = comparison["overlay_packages"]
        if comparison["reviewed_cmake_update"](packages(ws), packages(PILOT / "templates")):
            reviewed.add(comparison["CMAKE_KEY"])
    check(diff is not None and not diff["retained_only"] and set(diff["changed"]) <= reviewed,
          "Review retained overlay differences before solving")
    old = read(Path(base["snapshot"]) / "profile.yaml")
    current = read(catalog / "profile.yaml")
    check(current["node_types"] == old["node_types"] and current["system"]["name"] == "raider",
          "Check the saved node definitions")
    build = runpy.run_path(str(SCRIPTS / "create-build-values.py"))
    try:
        target, _ = build["portable_cpu_target"](read(catalog / "manifest.yaml"))
    except build["InputError"] as error:
        raise ValueError(str(error)) from error
    print("Portable CPU target", target)
    result = {}
    for family, version in FAMILIES.items():
        choice = resolved_provider(catalog, family, version)
        def rows(profile):
            return [e for e in profile["compiler_providers"]
                    if e["name"] == family and str(e["version"]) == version]
        a, b = rows(old), rows(current)
        changed = [k for k in ("prefix", "modules", "languages") if len(a) != 1 or len(b) != 1
                   or a[0].get(k) != b[0].get(k)]
        print(choice["spec"], "profile differences", changed or "none", "rows", len(a), len(b))
        print("Selected", choice["prefix"], "modules", choice["modules"] or "system")
        check(len(b) == 1 and str(Path(b[0]["prefix"]).resolve()) == choice["prefix"]
              and (b[0].get("modules") or []) == choice["modules"], "Review provider ambiguity for " + family)
        for lane in LANES:
            name = family + "/" + lane
            path = ws / "environments" / name / "spack.lock"
            check(sha(path) == base["locks"][name], "Reference changed in " + name)
            graph = json.loads(path.read_bytes())
            modules = provider_edges(graph, family, choice)
            for entry in graph["roots"]:
                root = graph["concrete_specs"][entry["hash"]]
                if entry.get("group") == "compiler":
                    check(root["name"] == "gcc" and str(root["version"]) == "12.5.0"
                          and root["arch"]["target"] == target, "Review managed GCC version or target in " + name)
            if modules and modules != choice["modules"]:
                print("Historical module chain", name, modules)
                choice["chain_review"] = True
        result[family] = choice
    save(run / "providers.json", result)
    print("Both catalog prefixes and versions match the retained compiler edges.")


def check_drivers(choice, family):
    for lang in sorted(LANGS):
        driver = choice["drivers"][lang]
        option = "-dumpfullversion" if family == "gcc" else "--version"
        response = subprocess.run([driver, option], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, timeout=20, check=True).stdout.strip()
        print(lang, driver, response.splitlines()[0] if response else "no version")
        if family == "gcc":
            check(response == FAMILIES[family], "GCC driver version mismatch")
        elif lang == "c":
            check(re.search(r"(?i)AOCC[^0-9\n]*4\.1\.0(?![0-9.])", response),
                  "AOCC release not established by the selected clang banner. Review it locally.")


def check_lock(root, family, lane, selected):
    path = root / "environments" / family / lane / "spack.lock"
    lock = json.loads(path.read_bytes())
    modules = provider_edges(lock, family, selected)
    check(not modules or modules == selected["modules"], "Check solved module chain for " + family)
    nodes = lock["concrete_specs"]
    if lane == "core":
        check({str(n["version"]) for n in nodes.values() if n["name"] == "miniforge3"} == {"26.9.4-1"},
              "Check Miniforge in " + family)
    if lane == "mpi-openmpi":
        mpi = [n for n in nodes.values() if n["name"] == "openmpi"]
        check(mpi and all(not n.get("external") and str(n["version"]) == "4.1.8" for n in mpi),
              "Expected built Open MPI 4.1.8 for " + family)
    return sha(path)

def session(run, receipt):
    env = os.environ
    shared = runpy.run_path(str(HERE.parent / "blueback/refresh-catalog.py"))
    state = Path(env["SPACK_USER_STATE_ROOT"])
    # Only the local recipe checkout admission helper is shared. No Cray selections.
    shared["builtin"](state, {"package_repo": {}}, run)
    session_dir = Path(env["WORK_ROOT"]) / "operator-sessions/raider" / TRIAL
    activation = session_dir / "activate.sh"
    providers = session_dir / "provider-selections.sh"
    system = Path(env["CSE_TRIAL_ROOT"]) / "restricted"
    ws = system / "workspaces/raider/initial-conversion-trials" / TRIAL
    evidence = system / "evidence/raider" / TRIAL
    base = receipt["baseline"]
    settings = {}
    for entry in base["values"]:
        values = read(Path(entry["path"]))
        if values.get("release") == Path(base["workspace"]).name and values.get("system", {}).get("name") == "raider":
            settings = values
            break
    contexts = settings.get("build", {}).get("contexts", {})
    jobs = env.get("BUILD_JOBS") or settings.get("build_jobs")
    if not jobs and (run / "trial-session.json").is_file():
        jobs = json.loads((run / "trial-session.json").read_bytes()).get("jobs")
    if not jobs:
        with open("/dev/tty") as terminal:
            print("Approved Raider BUILD_JOBS from the old trial?", flush=True)
            jobs = terminal.readline().strip()
    check(str(jobs).isdigit() and int(jobs) > 0, "Check the approved build job count")
    selections = dict(CSE_SHARED_COMPILER_REF="gcc@12.5.0", CSE_SHARED_COMPILER_PUBLIC_NAME="init-GCC",
                      CSE_SHARED_COMPILER_SEED_REF="gcc@12.2.1", CSE_PLATFORM_COMPILER_REF="aocc@4.1.0",
                      CSE_PLATFORM_COMPILER_PUBLIC_NAME="init-AOCC",
                      CSE_SHARED_MPI_SOURCE="build", CSE_PLATFORM_MPI_SOURCE="build",
                      CSE_SHARED_MPI_REF="openmpi@4.1.8", CSE_PLATFORM_MPI_REF="openmpi@4.1.8",
                      CSE_LOGIN_NODE_TYPE=env.get("CSE_LOGIN_NODE_TYPE") or contexts.get("login", {}).get("node_type", "login"),
                      CSE_COMPUTE_NODE_TYPE=env.get("CSE_COMPUTE_NODE_TYPE") or contexts.get("compute", {}).get("node_type", "cpu_compute"),
                      BUILD_JOBS=jobs, CONTENT=ROOT, SYSTEM_DIR=HERE, CSE_PYTHON=sys.executable,
                      STACK_COMPOSER=env["STACK_COMPOSER"], BASELINE_WORKSPACE=base["workspace"],
                      CSE_HARDENING_REFERENCE_WORKSPACE=base["workspace"], CSE_HARDENING_SCOPE="closure",
                      CSE_BUILTIN_REPO_PATH=(run / "builtin.path").read_text().strip(),
                      BUILD_VALUES=evidence / "inputs/cse-trials-build-values.yaml")
    if env.get("CSE_CPU_TARGET"):
        selections["CSE_CPU_TARGET"] = env["CSE_CPU_TARGET"]
    text = "".join("export " + k + "=" + shlex.quote(str(v)) + "\n" for k, v in selections.items())
    check(not session_dir.is_symlink(), "Unexpected session path")
    marker = run / "trial-session.json"
    if not marker.exists():
        for path in (session_dir, ws, evidence, system / "releases/raider" / TRIAL,
                     system / "buildcache/raider" / TRIAL):
            check(not path.exists() and not path.is_symlink(), "Preserve existing release path " + str(path))
        subprocess.run([sys.executable, str(SCRIPTS / "create-operator-session.py"),
                        "--system", "raider", "--work-root", env["WORK_ROOT"], "--trial-root", env["CSE_TRIAL_ROOT"],
                        "--branch", "codex/cse-trial-closure-restart", "--group", env["CSE_GROUP"],
                        "--tools-root", env["CSE_TOOLS_ROOT"], "--bootstrap-python", sys.executable,
                        "--spack-mode", env["SPACK_RUNTIME_MODE"], "--spack-source", env["SPACK_SOURCE"],
                        "--spack-version", env["SPACK_VERSION"], "--spack-commit", env["SPACK_COMMIT"],
                        "--trial-release", TRIAL, "--catalog-release", RELEASE], check=True)
        # Keep the established work and tool roots but load this pinned session helper.
        stub = 'source "$WORK_ROOT/stack-content/pilots/cse-pilot/scripts/operator-session.sh"'
        original = activation.read_text()
        check(original.count(stub) == 1, "Unexpected session template")
        activation.write_text(original.replace(stub, "source " + shlex.quote(str(SCRIPTS / "operator-session.sh"))))
        providers.write_text(text)
    check(providers.read_text() == text, "Session settings differ from the first attempt")
    save(marker, dict(activate=sha(activation), providers=sha(providers), jobs=str(jobs), commit=env["RAIDER_PIN"],
                      catalog=sha(run / "catalog.json"), choices=sha(run / "providers.json")))


def changed_fields(saved, candidate, path=""):
    """Report field names only. Never print site paths or values."""
    if isinstance(saved, dict) and isinstance(candidate, dict) and path.count(".") < 2:
        for key in sorted(set(saved) | set(candidate), key=str):
            field = f"{path}.{key}" if path else str(key)
            if key not in saved or key not in candidate:
                yield field
            else:
                yield from changed_fields(saved[key], candidate[key], field)
    elif type(saved) is not type(candidate) or saved != candidate:
        yield path


def bind_values(path, dest, base, stamp=None):
    values = read(path)
    hardening = values["build"]["hardening"]
    check(hardening["scope"] == "closure" and hardening["reference_lock_sha256"] ==
          {"environments/" + k + "/spack.lock": v for k, v in base["locks"].items()},
          "Hardening reference does not match all eight saved locks")
    compiler = values["shared"]["compiler"]
    check(compiler["build_with"]["version"] == FAMILIES["gcc"] and compiler["version"] == "12.5.0",
          "Wrong seed or managed compiler")
    policy = read(PILOT / "hardening-policy.yaml")
    cc = policy["stack_protector"] + " " + policy["fortify"]
    ld = " ".join(policy["linker"])
    hardening["seed_recovery"] = {"producer_flags": f' cflags="{cc}" cxxflags="{cc}" ldflags="{ld}"'}
    raw = yaml.safe_dump(values, sort_keys=False).encode()
    check(not dest.is_symlink(), "Unexpected build values link")
    if stamp is not None:
        check(dest.is_file() and stamp.is_file() and not stamp.is_symlink() and
              stamp.read_text().splitlines()[:1] == [sha(dest) + "  " + str(dest)],
              "Saved build values do not match the original workspace stamp")
    if not dest.exists():
        with dest.open("xb") as out:
            out.write(raw)
        return "created"
    saved = dest.read_bytes()
    if saved == raw:
        return "identical"
    # Older generators inserted the two compiler keys in set iteration order.
    # Require byte equality after reversing *only* those keys. No YAML rewrite.
    packages = hardening.get("closure_packages")
    if stamp is not None and isinstance(packages, dict) and set(packages) == set(FAMILIES):
        hardening["closure_packages"] = {k: packages[k] for k in reversed(packages)}
        if yaml.safe_dump(values, sort_keys=False).encode() == saved:
            return "compiler-key-order-only"
        hardening["closure_packages"] = packages
    fields = list(changed_fields(read(dest), values))
    detail = ", ".join(fields[:8]) or "unexpected serialization difference"
    raise ValueError("Candidate values changed. Preserve this attempt. Review fields: " + detail)


def main():
    env = os.environ
    mode = sys.argv[1]
    run = Path(env["RAIDER_RUN"])
    receipt = json.loads((run / "catalog.json").read_bytes())
    if RELEASE == "raider-catalog-003":
        check(receipt["supersedes"] == "raider-catalog-002" and
              receipt["original_receipt"] == sha(run.parent / "catalog.json") and
              receipt["correction_sha256"] == sha(run / "correction.json") and
              receipt["source_commit"] == env["RAIDER_PIN"], "AOCC catalog evidence changed")
    catalog = Path(receipt["catalog"])
    base = receipt["baseline"]
    ws = Path(env["BUILD_WORKSPACE"])
    if mode == "preflight":
        check(catalog == Path(env["STATIC_ROOT"]) / "raider/static" / RELEASE, "Wrong catalog root")
        preflight(run, receipt, ws, catalog)
        return
    choices = json.loads((run / "providers.json").read_bytes())
    if mode == "modules":
        for module in choices[sys.argv[2]]["modules"]:
            print(module)
    elif mode == "drivers":
        check_drivers(choices[sys.argv[2]], sys.argv[2])
    elif mode == "session":
        session(run, receipt)
    elif mode == "values":
        path, dest = Path(sys.argv[2]), Path(env["BUILD_VALUES"])
        if env.get("RAIDER_PERMISSION_PIN"):
            check(ROOT.name == "solve-" + env["RAIDER_PERMISSION_PIN"], "Wrong values helper checkout")
            result = bind_values(path, dest, base, stamp=run / "workspace.sha256")
            save(path.parent / "values-check.json", dict(result=result, source=env["RAIDER_PERMISSION_PIN"],
                 generated=sha(path), saved=sha(dest), stamp=sha(run / "workspace.sha256")))
            print("Saved build values verified:", result)
        else:
            bind_values(path, dest, base)
    elif mode in ("workspace", "core", "finish"):
        meta = read(ws / "workspace-manifest.yaml")
        check(meta["catalog"]["release"] == RELEASE and env["TRIAL_RELEASE"] == TRIAL,
              "Workspace release mismatch")
        verification = {}
        if env.get("RAIDER_RESUME_PIN"):
            check(RELEASE == "raider-catalog-003" and HERE.parents[1].name == "solve-" +
                  (env.get("RAIDER_PERMISSION_PIN") or env["RAIDER_RESUME_PIN"]),
                  "Unexpected verification checkout")
            verify = runpy.run_path(str(HERE / "verify-render.py"))["verify"]
            verification = dict(verification_source=env["RAIDER_RESUME_PIN"],
                                render_verification_sha256=verify(run, ws, receipt, env, mode))
            if env.get("RAIDER_PERMISSION_PIN"):
                verification.update(permission_source=env["RAIDER_PERMISSION_PIN"],
                                    permission_repair_sha256=sha(run / "permission-repair.json"),
                                    permission_verified_sha256=sha(run / "permission-verified.json"))
        else:
            check("input_digests" in meta, "Missing input_digests. See Resume Raider after line 89.")
            check(meta["input_digests"]["catalog"] == digest(ws / "catalog") == receipt["catalog_digest"]
                  and meta["input_digests"]["values"] == "sha256:" + sha(Path(env["BUILD_VALUES"])),
                  "Workspace values or catalog mismatch")
        if mode == "workspace":
            delta = prep["overlays"](Path(base["workspace"]), ws)
            check(delta == base["overlays"], "Overlay comparison changed since catalog review")
            comparison = runpy.run_path(str(SCRIPTS / "compare-trial-workspaces.py"))
            if comparison["CMAKE_KEY"] in delta["changed"]:
                packages = comparison["overlay_packages"]
                check(comparison["reviewed_cmake_update"](packages(Path(base["workspace"])), packages(ws)),
                      "Unexpected CMake recipe change after catalog review")
            return
        if mode == "core":
            check_lock(ws, "gcc", "core", choices["gcc"])
            verifier = runpy.run_path(str(ws / "scripts/verify-lockfiles.py"))
            lock = json.loads((ws / "environments/gcc/core/spack.lock").read_bytes())
            errors = verifier["root_hardening_errors"]({"gcc/core": (lock, lock["concrete_specs"])})
            check(not errors, "GCC Core hardening hold. " + " | ".join(errors[:6]))
            print("GCC Core seed and lock hardening passed")
            return
        locks = {family + "/" + lane: check_lock(ws, family, lane, choices[family])
                 for family in FAMILIES for lane in LANES}
        check(prep["inventory"](Path(base["workspace"]), Path(base["snapshot"]))["locks"] == base["locks"],
              "Retained locks changed")
        evidence = Path(sys.argv[2])
        if verification:
            check(sha(evidence / "render-verification.json") == verification["render_verification_sha256"],
                  "Verification evidence copy changed")
        if env.get("RAIDER_PERMISSION_PIN"):
            report = evidence / "values-check.json"
            review = json.loads(report.read_bytes())
            check(review["source"] == env["RAIDER_PERMISSION_PIN"] and
                  review["saved"] == sha(Path(env["BUILD_VALUES"])) and
                  review["stamp"] == sha(run / "workspace.sha256") and
                  review["generated"] == sha(evidence / "generated.yaml") and
                  review["result"] in ("identical", "compiler-key-order-only"), "Values evidence changed")
            verification["values_check_sha256"] = sha(report)
            for tag in ("repair", "verified"):
                check(sha(evidence / ("permission-" + tag + ".json")) == verification["permission_" + tag + "_sha256"],
                      "Permission evidence copy changed")
        save(evidence / "provenance.json", dict(**verification, stage="verified-locks", trial=TRIAL, catalog=RELEASE,
             source=env["RAIDER_PIN"], catalog_record=sha(run / "catalog.json"), providers=choices,
             reference_locks=base["locks"], historical_catalog_digest=base["historical_digest"],
             correction_sha256=receipt.get("correction_sha256"), supersedes=receipt.get("supersedes"),
             recipe=sha(run / "recipe-selection.json"), manifest=sha(ws / "workspace-manifest.yaml"),
             changes=sha(evidence / "changes.json"), locks=locks))
    else:
        raise ValueError("Unknown phase")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, yaml.YAMLError) as error:
        sys.exit(f"HOLD — Raider {sys.argv[1]}: {error}")
