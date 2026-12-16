"""Admit only the permission helper change after the GCC Core exit hook failed."""
import grp
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PILOT = HERE.parents[1] / "pilots/cse-pilot"
CONTROL = "scripts/workspace-permissions.py"
prep = runpy.run_path(str(HERE / "prepare-catalog.py"))
check, sha, read = (prep[k] for k in ("check", "sha", "read"))


def completed_core(ws):
    lock = ws / "environments/gcc/core/spack.lock"
    check(lock.is_file() and lock.resolve() == ws.resolve() / "environments/gcc/core/spack.lock",
          "GCC Core lock missing or linked. Preserve the solve evidence.")
    matches = []
    for file in (ws / ".cse-build-recovery").glob("*/recovery.json"):
        row = json.loads(file.read_bytes())
        if (row.get("tool"), row.get("action"), row.get("environment")) == (
                "workspace-build", "concretize", "gcc/core"):
            matches.append((file, row))
    check(len(matches) == 1, "Expected one original GCC Core solve record")
    file, row = matches[0]
    check(file.resolve() == ws.resolve() / file.relative_to(ws) and row["workspace"] == str(ws.resolve())
          and row["record"] == str(file.parent.resolve()) and row["status"] == "concretized"
          and row["lock_after_sha256"] == sha(lock), "GCC Core lock and recovery record differ")
    return file, row["lock_after_sha256"]


def capture_receipt(run, env, journal):
    saved = run / "gcc-core-outputs.jsonl"
    check(not saved.is_symlink(), "Linked output receipt")
    if not saved.exists():
        candidates = set()
        for log in Path(env["BUILD_EVIDENCE"]).glob("solve.*/core.log"):
            if log.is_symlink() or not log.is_file():
                continue
            lines = log.read_text(errors="replace").splitlines()
            if "Recovery record: " + str(journal.parent.resolve()) in lines:
                prefix = "cse-build: retained action output receipt: "
                candidates.update(line[len(prefix):] for line in lines if line.startswith(prefix))
        check(len(candidates) == 1, "Expected one retained action receipt in the original core.log")
        path = Path(candidates.pop())
        check(path.parent.resolve() == Path(env["SPACK_USER_STATE_ROOT"]).resolve()
              and re.fullmatch(r"cse-outputs\.[A-Za-z0-9]+", path.name) and not path.is_symlink()
              and path.is_file() and path.stat().st_uid == os.geteuid() and path.stat().st_size,
              "Check the private GCC Core output receipt")
        with saved.open("xb") as stream:
            stream.write(path.read_bytes())
    return saved


def share_outputs(source, saved, ws, env):
    values = read(Path(env["BUILD_VALUES"]))
    paths = values["paths"]
    args = [sys.executable, "-B", str(source), "--receipt", str(saved),
            "--group", env["CSE_GROUP"], "--jobs", "1", "--allowed-root", str(ws)]
    for name in ("source_cache", "misc_cache", "views_root", "modules_root"):
        args.extend(["--allowed-root", paths[name]])
    url = values["buildcache"]["url"]
    if url.startswith("file:///"):
        args.extend(["--allowed-root", url[len("file://"):]])
    for root in (paths["install_tree"], env["SPACK_USER_STATE_ROOT"], env.get("CSE_BUILD_STAGE")):
        if root:
            args.extend(["--exclude-tree", root])
    entries, trees = runpy.run_path(str(source))["receipt_paths"]([saved])
    core = ws.resolve() / "environments/gcc/core"
    check(str(core) in entries + trees or str(core / "spack.lock") in entries,
          "Receipt is not tied to the current workspace")
    args.extend(["--entry", str(core / "spack.lock")])
    for mode in ("repair", "verify"):
        subprocess.run(args + ["--mode", mode], check=True)


def install_helper(target, source, group):
    fd, name = tempfile.mkstemp(dir=target.parent, prefix=".permissions-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(source.read_bytes())
            out.flush()
            gid = grp.getgrnam(group).gr_gid
            if os.fstat(fd).st_gid != gid:
                os.fchown(fd, -1, gid)
            os.fchmod(fd, 0o660)
            os.fsync(fd)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def reconcile(run, ws, env, files, verify_files, phase):
    source = PILOT / "templates" / CONTROL
    target = ws / CONTROL
    old = Path(env["CONTENT"]) / "pilots/cse-pilot/templates" / CONTROL
    before, after = sha(old), sha(source)
    check(files[CONTROL] == before and before != after, "Original permission helper differs")
    marker = run / "permission-repair.json"
    done = run / "permission-verified.json"
    check(not marker.is_symlink() and not done.is_symlink(), "Linked permission evidence")
    build = runpy.run_path(str(PILOT / "templates/scripts/workspace-build.py"))
    with build["maintenance_lock"](ws):
        journal, lock_hash = completed_core(ws)
        current = sha(target)
        check(current == before or (marker.exists() and current == after), "Unrecorded permission helper change")
        verify_files(ws, {**files, CONTROL: current})
        if not done.exists():
            check(phase == "workspace", "Incomplete permission recovery")
        saved = capture_receipt(run, env, journal)
        change = dict(path=CONTROL, original=before, replacement=after, commit=env["RAIDER_PERMISSION_PIN"],
                      render=sha(run / "render-verification.json"), receipt=sha(saved),
                      journal=sha(journal), core_lock=lock_hash)
        if not marker.exists():
            check(not done.exists(), "Missing permission transition")
            prep["write"](marker, change)
        check(json.loads(marker.read_bytes()) == change, "Permission transition evidence changed")
        if not done.exists():
            print("GCC Core lock matches its completed solve. Repairing recorded outputs only.", flush=True)
            share_outputs(source, saved, ws, env)
            if current == before:
                install_helper(target, source, env["CSE_GROUP"])
            check(sha(target) == after and completed_core(ws)[1] == lock_hash, "Repair changed a protected input")
            prep["write"](done, dict(repair=sha(marker), verified=True))
        check(json.loads(done.read_bytes()) == dict(repair=sha(marker), verified=True),
              "Permission verification evidence changed")
        files[CONTROL] = after
        verify_files(ws, files)
        print("GCC Core lock retained. Permission helper and output receipt verified.")
