"""Compare Fran site recipes to the exact trial and builtin inputs, before solving."""
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PILOT = HERE.parents[1] / "pilots/cse-pilot"
TEMPLATES = PILOT / "templates"
GATE = runpy.run_path(str(TEMPLATES / "scripts/verify-overlay-inputs.py"))
COMPARE = runpy.run_path(str(PILOT / "scripts/compare-trial-workspaces.py"))
packages = COMPARE["overlay_packages"]
delta = COMPARE["overlay_delta"]
PREFIX = "cse_trials/packages/"
SITE = {"gsl", "netcdf_c", "netcdf_cxx", "netcdf_cxx4", "netcdf_fortran"}
ALLOWED = {PREFIX + name for name in SITE | {"hdf5", "netlib_lapack"}}
TRACKED = {PREFIX + name for name in ("miniforge3", "dakota")}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open("x") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def inventory(root, historical=False):
    repo = root / "package-repos"
    index = repo / "overlay-inventory.json"
    if historical and not index.exists() and not index.is_symlink():
        GATE["snapshot"](repo)
    else:
        errors = GATE["check"](repo)
        require(not errors, "Check overlay inventory. " + " ".join(errors[:4]))
    require(GATE["repository_identity"](repo / "spack_repo/cse_trials/repo.yaml") ==
            ("cse_trials", "v2.0"), "Unexpected CSE recipe repository")
    return packages(root)


def comparison(source, reference, name):
    """Compare complete directories as data. Never import a site recipe."""
    old = GATE["scan_files"](source)
    new = GATE["scan_files"](reference) if reference.is_dir() else {}
    new = {k: v for k, v in new.items() if "__pycache__" not in Path(k).parts}
    changes = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    lines = []
    for file in changes:
        left = (reference / file).read_bytes().decode().splitlines(True) if file in new else []
        right = (source / file).read_bytes().decode().splitlines(True) if file in old else []
        if left == right:
            lines.append("File membership or line endings changed: " + name + "/" + file + "\n")
        lines.extend(difflib.unified_diff(left, right, "pinned/" + name + "/" + file,
                                          "retained/" + name + "/" + file))
    status = "identical" if not changes else "different"
    if changes == ["package.py"] and "package.py" in new:
        def syntax(root):
            return ast.dump(ast.parse((root / "package.py").read_bytes(), type_comments=True))
        if syntax(source) == syntax(reference):
            status = "same-syntax"
    return dict(status=status, files=changes, reference=new), "".join(lines)


def usage(old):
    result = {}
    for file in sorted((old / "environments").glob("*/*/spack.lock")):
        lane = file.parent.relative_to(old / "environments").as_posix()
        for node in json.loads(file.read_bytes())["concrete_specs"].values():
            key = node["name"].replace("-", "_")
            result.setdefault(key, set()).add(lane)
    return {k: sorted(v) for k, v in result.items()}


def select(old, pinned, retained, builtin, before, logs, historical):
    lanes = usage(old)
    touched = set(before["changed"]) | set(before["retained_only"]) | set(before["candidate_only"])
    unknown = touched - ALLOWED - TRACKED
    if COMPARE["reviewed_cmake_update"](retained, pinned):
        unknown.discard(COMPARE["CMAKE_KEY"])
    require(not unknown, "Unrecognized Fran overlays: " + ", ".join(sorted(unknown)))
    plan, proposed, reports = {}, [], []
    review = False
    for key in sorted(touched):
        name = key.split("/")[-1]
        source = old / "package-repos/spack_repo" / key
        if key not in retained:
            plan[key] = dict(status="candidate-only", action="pinned")
        elif key in (PREFIX + "miniforge3", COMPARE["CMAKE_KEY"]):
            plan[key] = dict(status="approved-update", action="pinned")
        else:
            reference = (TEMPLATES / "package-repos/spack_repo" / key if key in pinned
                         else builtin / "packages" / name)
            info, diff = comparison(source, reference, name)
            info["action"] = "pinned" if key in pinned else "builtin"
            if info["status"] != "identical":
                reports.append(diff)
                review = True
                if key in ALLOWED and info["status"] != "same-syntax":
                    proposed.append(name)
                    info["action"] = "carry"
            plan[key] = info
        plan[key]["prior_lanes"] = lanes.get(name, [])
        print("OVERLAY", name, plan[key]["status"], "prior_lanes=" + str(len(lanes.get(name, []))),
              "proposed=" + plan[key]["action"], "files=" + ",".join(plan[key].get("files") or []))
    report = logs / "fran-recipes.diff"
    report.write_text("".join(reports), encoding="utf-8")
    selected = proposed
    if review:
        print("Private comparison", report, flush=True)
        print("Pinned Dakota and Miniforge stay in place. Proposed carry:", ", ".join(proposed) or "none")
        print("SHOW displays the comparison. REVIEWED accepts the proposal.")
        print("KEEP followed by space-separated names selects only those eligible site recipes.")
        print("PINNED drops all proposed carryovers from this trial. Enter stops without applying.")
        while True:
            answer = input("Fran overlay decision > ").strip()
            if answer != "SHOW":
                break
            print("".join(c if c.isprintable() or c in '\n\t' else repr(c) for c in "".join(reports)))
        if answer == "PINNED":
            selected = []
        elif answer.startswith("KEEP "):
            selected = answer.split()[1:]
            require(selected and len(set(selected)) == len(selected) and all(
                    PREFIX + name in ALLOWED and PREFIX + name in plan and
                    PREFIX + name in retained and plan[PREFIX + name]["status"] != "identical"
                    for name in selected), "Unrecognized selection. No overlay applied.")
        else:
            require(answer == "REVIEWED", "Overlay review cancelled. No overlay applied.")
    for key, row in plan.items():
        row["action"] = ("carry" if key.split("/")[-1] in selected
                         else "pinned" if key in pinned else "builtin")
    return dict(decisions=plan, carried=sorted(PREFIX + name for name in selected),
                operator_review=review, historical_inventory=historical,
                diff_sha256=sha(report), diff=str(report), retained=retained, pinned=pinned,
                review_commit=os.environ.get("FRAN_REVIEW_PIN") or os.environ["FRAN_PIN"])


def carry(old, ws, log, original):
    def unlocked():
        require(not any((ws / "environments").rglob("spack.lock")),
                "Candidate locks exist. Preserve them and review before changing recipes.")

    unlocked()
    require(old.resolve() != ws.resolve() and old.resolve() not in ws.resolve().parents and
            ws.resolve() not in old.resolve().parents, "Expected separate trial roots")
    baseline = inventory(old, historical=True)
    current = inventory(ws)
    pinned = packages(TEMPLATES)
    require(TRACKED <= pinned.keys(), "Missing pinned Fran trial recipes")
    require(delta(old, TEMPLATES) == original, "Retained overlay comparison changed since Step 1")
    log.mkdir(mode=0o700, exist_ok=True)
    attempt = Path(tempfile.mkdtemp(dir=log, prefix="fran."))
    marker = log / "fran-plan.json"
    builtin = Path(os.environ["CSE_BUILTIN_REPO_PATH"])
    require(builtin.is_absolute() and (builtin / "packages").is_dir(), "Check pinned builtin recipes")
    if not marker.exists():
        require(current == pinned, "Candidate contains unexpected recipe edits. Preserve this attempt.")
        plan = select(old, pinned, baseline, builtin, original, attempt,
                      (old / "package-repos/overlay-inventory.json").is_file())
        write(marker, plan)
    plan = json.loads(marker.read_bytes())
    require(plan["pinned"] == pinned and plan["retained"] == baseline and
            plan["review_commit"] == (os.environ.get("FRAN_REVIEW_PIN") or os.environ["FRAN_PIN"]) and
            sha(Path(plan["diff"])) == plan["diff_sha256"], "Saved overlay inputs or review changed")
    carry = plan["carried"]
    require(set(carry) <= ALLOWED & baseline.keys(), "Unexpected recipe in Fran plan")
    expected = dict(pinned)
    for key in carry:
        if current.get(key) == baseline[key]:
            expected[key] = baseline[key]
    require(current == expected, "Unrecognized recipe changes after Fran review")
    with tempfile.TemporaryDirectory(dir=attempt, prefix="sources.") as folder:
        pending = []
        for key in carry:
            if current.get(key) == baseline[key]:
                continue
            source = Path(folder) / key
            shutil.copytree(old / "package-repos/spack_repo" / key, source, symlinks=True)
            require(GATE["scan_files"](source) == baseline[key], "Retained recipe changed: " + key)
            command = ["./cse-build", "login", "overlay", "apply", "--package",
                       source.name.replace("_", "-"), "--from", str(source)]
            pending.append((key, source, command))
        for _, _, command in pending:
            subprocess.run(command + ["--dry-run"], cwd=ws, check=True)
        for key, source, command in pending:
            unlocked()
            require(inventory(old, historical=True) == baseline and inventory(ws) == expected and
                    GATE["scan_files"](source) == baseline[key], "Overlay inputs changed after preview")
            print("Applying reviewed overlay", key, flush=True)
            subprocess.run(command, cwd=ws, check=True)
            expected[key] = baseline[key]
            require(inventory(ws) == expected, "Unexpected result for " + key)
    require(inventory(old, historical=True) == baseline and inventory(ws) == expected,
            "Overlay inputs changed during admission")
    print("Fran overlay review complete. Carried", len(carry), "site recipes.", flush=True)
    return dict(overlays=delta(old, ws), carried=carry, retained=baseline, candidate=expected,
                inventory_sha256=sha(ws / "package-repos/overlay-inventory.json"),
                decisions=plan["decisions"], plan_sha256=sha(marker), review_commit=plan["review_commit"],
                driver_commit=os.environ["FRAN_PIN"])
