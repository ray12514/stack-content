"""Bind Fran Trial 002 to its saved catalog and selected concrete providers."""
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PILOT = ROOT / "pilots/cse-pilot"
SCRIPTS = PILOT / "scripts"
prep = runpy.run_path(str(HERE / "prepare-catalog.py"))
read, check, sha, digest = (prep[k] for k in ("read", "check", "sha", "digest"))
TRIAL, RELEASE = prep["TRIAL"], prep["RELEASE"]
LANGS = {"c", "cxx", "fortran"}
LANES = ("core", "common", "serial", "mpi-cray-mpich")


def save(path, data):
    check(not path.is_symlink(), "Unexpected symlink " + str(path))
    if path.exists():
        check(json.loads(path.read_bytes()) == data, "Recorded input changed in " + path.name)
    else:
        prep["write"](path, data)


CCE_NAMES = {"c": "craycc", "cxx": "crayCC", "fortran": "crayftn"}
PE_NAMES = {"c": "cc", "cxx": "CC", "fortran": "ftn"}


def driver_status(prefix, lang, driver, family, active):
    """Check the catalog entry point before following a possible Cray PE link."""
    if not isinstance(driver, str) or not driver:
        return "missing-entry"
    path = Path(driver)
    if not path.is_absolute() or ".." in path.parts:
        return "invalid-path"
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError:
        return "broken-link" if path.is_symlink() else "missing"
    except PermissionError:
        return "access-denied"
    except (OSError, RuntimeError):
        return "unresolved"
    if not resolved.is_file() or not os.access(path, os.X_OK):
        return "not-executable"
    if prefix in resolved.parents:
        return "local"
    if family != "cce" or not active or path.name != CCE_NAMES[lang]:
        return "outside-prefix"
    # Only the catalog's own bin entry may delegate to this loaded PE.
    # Do not substitute a PATH compiler, change the catalog or invoke the target directly.
    if path.parent.name != "bin" or path.parent.parent.resolve() != prefix:
        return "outside-prefix"
    wrapper = shutil.which(PE_NAMES[lang])
    if not wrapper or not Path(wrapper).is_absolute():
        return "no-pe-wrapper"
    pe = Path(wrapper).resolve(strict=True)
    if (prefix.parent.name != "cce" or prefix.name != "20.0.0" or
            prefix.parent.parent / "craype" not in pe.parents or pe.parent.name != "bin"):
        return "unverified-pe"
    if resolved.parent != pe.parent:
        return "foreign-target"
    if not resolved.samefile(pe) and resolved.name != CCE_NAMES[lang]:
        return "unexpected-pe-target"
    command = shutil.which(CCE_NAMES[lang])
    if command and not path.samefile(command):
        return "path-conflict"
    return "active-pe"


def validate_drivers(choice, family):
    prefix = Path(choice["prefix"])
    state = "ok" if prefix.is_absolute() and prefix.is_dir() else "missing"
    module = "unset"
    if family == "cce":
        exported = os.environ.get("CRAY_PE_CCE_PREFIX")
        if exported:
            module = "match" if Path(exported).is_absolute() and Path(exported).resolve() == prefix else "conflict"
        elif "cce/20.0.0" in choice["modules"] and "cce/20.0.0" in os.environ.get("LOADEDMODULES", "").split(":"):
            module = "version"
    statuses = {k: driver_status(prefix, k, choice["drivers"].get(k), family,
                                 module in ("match", "version")) for k in sorted(LANGS)}
    summary = " ".join(f"{key}={value}" for key, value in statuses.items())
    print(f"{family.upper()}_CHECK prefix={state} module={module} {summary}", flush=True)
    check(state == "ok" and module != "conflict" and
          all(v in ("local", "active-pe") for v in statuses.values()),
          f"Check {family.upper()}_CHECK above. No unverified compiler was invoked.")
    return statuses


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
    check(prefix.is_absolute(), "Non-absolute installation prefix for " + key)
    check(isinstance(drivers, dict), "Missing driver mapping for " + key)
    check(all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9+._/@:-]*", m) for m in modules),
          "Review module list for " + key)
    choice = dict(spec=key, prefix=str(prefix.resolve()), modules=modules, drivers=drivers)
    if family == "gcc":
        validate_drivers(choice, family)
    return choice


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
    check(family + "@" + str(provider["version"]) == selected["spec"] and prefix and Path(prefix).is_absolute()
          and str(Path(prefix).resolve()) == selected["prefix"],
          "Locked compiler version or prefix differs from the catalog for " + family)
    return ext.get("modules") or []


def families(base):
    seeds = base["prior_seeds"]
    check(len(seeds) == 1 and re.fullmatch(r"gcc@\d+(?:\.\d+)*", seeds[0]),
          "Expected one GCC seed from the retained producer edges. Review prior seed candidates.")
    return {"gcc": seeds[0].split("@")[1], "cce": "20.0.0"}


def cray_scope(catalog, family, build):
    scopes = read(catalog / "manifest.yaml")["scopes"]
    version = "12.5.0" if family == "gcc" else "20.0.0"
    try:
        scope = build["mpi_scope"](scopes, name="cray-mpich", version="9.0.1",
                                   compiler_ref=family + "@" + version)
    except build["InputError"] as error:
        raise ValueError(str(error)) from error
    common = [s for s in scopes if s["kind"] == "common"]
    check(len(common) == 1, "Review common scope")
    result = {}
    for name in ("cray-mpich", "cray-pmi", "libfabric"):
        source = common[0] if name == "libfabric" else scope
        path = (catalog / source["path"] / "packages.yaml").resolve()
        check(catalog.resolve() in path.parents, "Unexpected external scope path")
        package = read(path)["packages"].get(name, {})
        rows = package.get("externals", [])
        check(package.get("buildable") is False and len(rows) == 1, "Review external " + name)
        row = rows[0]
        prefix = Path(row["prefix"])
        spec = row["spec"].split()[0].replace("@=", "@")
        check(spec.startswith(name + "@") and prefix.is_absolute() and prefix.is_dir(),
              family + " missing external prefix for " + name)
        if name == "cray-mpich":
            check(spec == "cray-mpich@9.0.1", "Unexpected Cray MPICH version")
        result[name] = dict(spec=spec, prefix=str(prefix.resolve()), modules=row.get("modules") or [])
    print(family, scope["compiler_ref"], "selected externals", result)
    return dict(scope=scope["path"], externals=result)


def check_mpi(nodes, selected):
    for name, expected in selected["mpi"]["externals"].items():
        found = [n for n in nodes.values() if n["name"] == name]
        # PMI and fabric may be supplied entirely through the platform scope.
        check(name != "cray-mpich" or len(found) == 1, "Expected one Cray MPICH in MPI lane")
        for node in found:
            ext = node.get("external") or {}
            path = ext.get("path") or ext.get("prefix")
            check(name + "@" + str(node["version"]) == expected["spec"] and path and
                  Path(path).is_absolute() and str(Path(path).resolve()) == expected["prefix"] and
                  (not ext.get("modules") or ext["modules"] == expected["modules"]),
                  "Check locked external version, prefix and modules for " + name)


def preflight(run, receipt, ws, catalog):
    base = receipt["baseline"]
    check(receipt["trial"] == TRIAL and receipt["release"] == RELEASE and
          receipt["catalog"] == str(catalog) and receipt["catalog_digest"] == digest(catalog)
          and base["workspace"] == str(ws)
          and len(base["locks"]) == 8 and not base["missing"] and not base["incomplete"]
          and not receipt["mpi_gaps"] and receipt["spack"] == "pin-checked",
          "Check Fran catalog, Spack, eight reference locks and historical GCC producer")
    check(base["overlays"] is not None, "Missing reference overlay repository")
    print("Prior CCE Serial HDF5", base["serial"]["status"], "| candidate must pass both NetCDF chains")
    old = read(Path(base["snapshot"]) / "profile.yaml")
    current = read(catalog / "profile.yaml")
    check(current["node_types"] == old["node_types"] and current["system"]["name"] == "fran",
          "Check the saved node definitions")
    build = runpy.run_path(str(SCRIPTS / "create-build-values.py"))
    try:
        target, _ = build["portable_cpu_target"](read(catalog / "manifest.yaml"))
    except build["InputError"] as error:
        raise ValueError(str(error)) from error
    print("Portable CPU target", target)
    result = {}
    for family, version in families(base).items():
        choice = resolved_provider(catalog, family, version)
        choice["mpi"] = cray_scope(catalog, family, build)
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
            if lane == "mpi-cray-mpich":
                check_mpi(graph["concrete_specs"], choice)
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
    validate_drivers(choice, family)
    banners = []
    for lang in sorted(LANGS):
        driver = choice["drivers"][lang]
        option = "-dumpfullversion" if family == "gcc" else "--version"
        try:
            response = subprocess.run([driver, option], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, timeout=20, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(f"{family.upper()}_CHECK {lang}=version-query-failed") from error
        print(lang, driver, response.splitlines()[0] if response else "no version")
        if family == "gcc":
            version = choice["spec"].split("@")[1]
            check(response == version or (version.count(".") == 1 and response == version + ".0"),
                  "GCC driver version mismatch")
        else:
            check(response, "Empty CCE banner for " + lang)
            banners.append(response)
    if family == "cce":
        check(any(re.search(r"(?i)(cray|\bcce\b).*?(?<![0-9.])20\.0\.0(?![0-9.])", line)
                  for banner in banners for line in banner.splitlines()),
              "CCE 20.0.0 product version absent from driver banners. Check the selected module.")


def check_lock(root, family, lane, selected):
    path = root / "environments" / family / lane / "spack.lock"
    lock = json.loads(path.read_bytes())
    modules = provider_edges(lock, family, selected)
    check(not modules or modules == selected["modules"], "Check solved module chain for " + family)
    nodes = lock["concrete_specs"]
    if lane == "core":
        check({str(n["version"]) for n in nodes.values() if n["name"] == "miniforge3"} == {"26.9.4-1"},
              "Check Miniforge in " + family)
    if lane == "mpi-cray-mpich":
        check_mpi(nodes, selected)
    if family == "cce" and lane == "serial":
        check(prep["serial_review"](lock)["status"] == "expected", "Review CCE Serial HDF5 roots and NetCDF consumers")
    return sha(path)


def session(run, receipt):
    env = os.environ
    shared = runpy.run_path(str(HERE.parent / "blueback/refresh-catalog.py"))
    state = Path(env["SPACK_USER_STATE_ROOT"])
    session_dir = Path(env["WORK_ROOT"]) / "operator-sessions/fran" / TRIAL
    activation = session_dir / "activate.sh"
    providers = session_dir / "provider-selections.sh"
    system = Path(env["CSE_TRIAL_ROOT"]) / "restricted"
    ws = system / "workspaces/fran/initial-conversion-trials" / TRIAL
    evidence = system / "evidence/fran" / TRIAL
    base = receipt["baseline"]
    settings = {}
    for entry in base["values"]:
        values = read(Path(entry["path"]))
        if values.get("release") == Path(base["workspace"]).name and values.get("system", {}).get("name") == "fran":
            settings = values
            break
    shared["builtin"](state, {"package_repo": settings.get("package_repo") or {}}, run)
    contexts = settings.get("build", {}).get("contexts", {})
    jobs = env.get("BUILD_JOBS") or settings.get("build_jobs")
    if not jobs and (run / "trial-session.json").is_file():
        jobs = json.loads((run / "trial-session.json").read_bytes()).get("jobs")
    if not jobs:
        with open("/dev/tty") as terminal:
            print("Approved Fran BUILD_JOBS from the old trial?", flush=True)
            jobs = terminal.readline().strip()
    check(str(jobs).isdigit() and int(jobs) > 0, "Check the approved build job count")
    selections = dict(CSE_SHARED_COMPILER_REF="gcc@12.5.0", CSE_SHARED_COMPILER_PUBLIC_NAME="init-GCC",
                      CSE_SHARED_COMPILER_SEED_REF=base["prior_seeds"][0], CSE_PLATFORM_COMPILER_REF="cce@20.0.0",
                      CSE_PLATFORM_COMPILER_PUBLIC_NAME="init-CCE",
                      CSE_SHARED_MPI_SOURCE="external", CSE_PLATFORM_MPI_SOURCE="external",
                      CSE_SHARED_MPI_REF="cray-mpich@9.0.1", CSE_PLATFORM_MPI_REF="cray-mpich@9.0.1",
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
        for path in (session_dir, ws, evidence, system / "releases/fran" / TRIAL,
                     system / "buildcache/fran" / TRIAL):
            check(not path.exists() and not path.is_symlink(), "Preserve existing release path " + str(path))
        subprocess.run([sys.executable, str(SCRIPTS / "create-operator-session.py"),
                        "--system", "fran", "--work-root", env["WORK_ROOT"], "--trial-root", env["CSE_TRIAL_ROOT"],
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
    save(marker, dict(activate=sha(activation), providers=sha(providers), jobs=str(jobs), commit=env["FRAN_PIN"],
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
    check(compiler["build_with"]["version"] == families(base)["gcc"] and compiler["version"] == "12.5.0",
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
    if stamp is not None and isinstance(packages, dict) and set(packages) == set(families(base)):
        hardening["closure_packages"] = {k: packages[k] for k in reversed(packages)}
        if yaml.safe_dump(values, sort_keys=False).encode() == saved:
            return "compiler-key-order-only"
        hardening["closure_packages"] = packages
    fields = list(changed_fields(read(dest), values))
    detail = ", ".join(fields[:8]) or "unexpected serialization difference"
    raise ValueError("Candidate values changed. Preserve this attempt. Review fields: " + detail)


def verify_overlays(run, ws, base, phase):
    previous = Path(base["workspace"])
    shared = runpy.run_path(str(HERE.parent / "blueback/refresh-catalog.py"))
    compare = runpy.run_path(str(SCRIPTS / "compare-trial-workspaces.py"))
    log = run / "overlay-review"
    receipt = log / "overlays.json"
    if not receipt.exists():
        check(phase == "workspace" and not any((ws / "environments").rglob("spack.lock")),
              "Missing initial overlay evidence. Preserve existing locks.")
        check(prep["overlays"](previous, ws) == base["overlays"],
              "Overlay comparison changed since catalog review")
        log.mkdir(mode=0o700, exist_ok=True)
        attempt = Path(tempfile.mkdtemp(dir=log, prefix="attempt."))
        shared["carry_overlays"](previous, ws, attempt)
        save(receipt, json.loads((attempt / "overlays.json").read_bytes()))
    expected = json.loads(receipt.read_bytes())
    check(expected["inventory_sha256"] == sha(ws / "package-repos/overlay-inventory.json")
          and expected["candidate"] == compare["overlay_packages"](ws)
          and expected["retained"] == compare["overlay_packages"](previous),
          "Changed overlay evidence. Preserve the workspace and locks.")
    return sha(receipt)


def verify_fetch(ws, locks, cache, evidence, record):
    check(len(locks) == 8, "Expected eight concrete lanes")
    gate = runpy.run_path(str(ws / "scripts/workspace-build.py"))["fetch_receipt"]
    receipts = {}
    for lane, digest_before in sorted(locks.items()):
        check(sha(ws / "environments" / lane / "spack.lock") == digest_before, "Lock changed " + lane)
        gate(ws, lane, "check", cache)
        receipts[lane] = sha(ws / ".cse-source-fetch" / lane / "receipt.json")
        print("Fetch receipt OK", lane)
    save(evidence / "source-intake.json", dict(trial=TRIAL, catalog=RELEASE, locks=locks,
         verified=record, receipts=receipts, network_isolation_verified=False))


def main():
    env = os.environ
    mode = sys.argv[1]
    run = Path(env["FRAN_RUN"])
    receipt = json.loads((run / "catalog.json").read_bytes())
    catalog = Path(receipt["catalog"])
    base = receipt["baseline"]
    ws = Path(env["BUILD_WORKSPACE"])
    if mode == "preflight":
        check(catalog == Path(env["STATIC_ROOT"]) / "fran/static" / RELEASE, "Wrong catalog root")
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
        candidate = read(path)
        for key, family in (("shared", "gcc"), ("platform", "cce")):
            check(candidate[key]["catalog_scopes"]["mpi"] == choices[family]["mpi"]["scope"],
                  "Selected MPI scope changed for " + family)
        stamp = run / "workspace.sha256"
        print("Values", bind_values(path, dest, base, stamp if stamp.exists() else None))
    elif mode in ("workspace", "core", "finish", "intake", "fetched"):
        meta = read(ws / "workspace-manifest.yaml")
        check(meta["catalog"]["release"] == RELEASE and env["TRIAL_RELEASE"] == TRIAL,
              "Workspace release mismatch")
        verify = runpy.run_path(str(HERE / "verify-render.py"))["verify"]
        verification = dict(render_verification_sha256=verify(run, ws, receipt, env, mode),
                            overlays_sha256=verify_overlays(run, ws, base, mode))
        if mode == "workspace":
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
                 for family in families(base) for lane in LANES}
        check(prep["inventory"](Path(base["workspace"]), Path(base["snapshot"]))["locks"] == base["locks"],
              "Retained locks changed")
        evidence = Path(sys.argv[2])
        saved = run / "verified-locks.json"
        if mode in ("intake", "fetched"):
            record = json.loads(saved.read_bytes())
            proof = Path(record["provenance"])
            check(proof.parent.parent.resolve() == Path(env["BUILD_EVIDENCE"]).resolve() and
                  record["sha256"] == sha(proof), "Check the verified-lock evidence")
            prior = json.loads(proof.read_bytes())
            check(prior["locks"] == locks and prior["source"] == env["FRAN_PIN"] and
                  prior["catalog_record"] == sha(run / "catalog.json") and
                  all(prior[k] == v for k, v in verification.items()), "Inputs changed since verification")
            if mode == "fetched":
                verify_fetch(ws, locks, read(Path(env["BUILD_VALUES"]))["paths"]["source_cache"], evidence, record)
            return
        check(sha(evidence / "render-verification.json") == verification["render_verification_sha256"],
              "Verification evidence copy changed")
        save(evidence / "provenance.json", dict(**verification, stage="verified-locks", trial=TRIAL, catalog=RELEASE,
             source=env["FRAN_PIN"], catalog_record=sha(run / "catalog.json"), providers=choices,
             reference_locks=base["locks"], historical_catalog_digest=base["historical_digest"],
             values_sha256=sha(Path(env["BUILD_VALUES"])),
             recipe=sha(run / "recipe-selection.json"), manifest=sha(ws / "workspace-manifest.yaml"),
             changes=sha(evidence / "changes.json"), locks=locks))
        proof = evidence / "provenance.json"
        save(saved, dict(provenance=str(proof), sha256=sha(proof)))
    else:
        raise ValueError("Unknown phase")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError, yaml.YAMLError) as error:
        sys.exit(f"HOLD — Fran {sys.argv[1]}: {error}")
