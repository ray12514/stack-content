"""A post-solve sharing failure must not silently replace the GCC Core lock."""
import grp
import json
import os
from pathlib import Path
import runpy
import stat

import pytest
import yaml

HERE = Path(__file__).resolve().parents[3] / "systems/raider"
P = runpy.run_path(str(HERE / "repair-permissions.py"))
verify_files = runpy.run_path(str(HERE / "verify-render.py"))["verify_files"]
sha = P["sha"]


def sample(tmp_path):
    root = tmp_path.resolve()
    ws, run, evidence, state = (root / n for n in ("ws", "run", "evidence", "state"))
    core = ws / "environments/gcc/core"
    journal = ws / ".cse-build-recovery/attempt/recovery.json"
    helper = ws / P["CONTROL"]
    original = root / "pilots/cse-pilot/templates" / P["CONTROL"]
    for folder in (run, evidence / "solve.one", state, core, journal.parent, helper.parent, original.parent):
        folder.mkdir(parents=True)
    (run / "render-verification.json").write_text("{}")
    for path in (helper, original):
        path.write_text("old permission helper")
    lock = core / "spack.lock"
    lock.write_text('{"concrete_specs":{}}')
    lock.chmod(0o600)
    journal.write_text(json.dumps(dict(tool="workspace-build", action="concretize", environment="gcc/core",
                                      status="concretized", workspace=str(ws), record=str(journal.parent),
                                      lock_after_sha256=sha(lock))))
    receipt = state / "cse-outputs.123abc"
    receipt.write_text(json.dumps(dict(entries=[str(ws), str(core), str(lock), str(journal)], trees=[])))
    (evidence / "solve.one/core.log").write_text(
        f"Recovery record: {journal.parent}\ncse-build: retained action output receipt: {receipt}\n")
    values = root / "values.yaml"
    paths = {name: str(root / name) for name in ("source_cache", "misc_cache", "views_root",
                                                "modules_root", "install_tree")}
    values.write_text(yaml.safe_dump(dict(paths=paths, buildcache=dict(url=""))))
    env = dict(CONTENT=str(root), BUILD_EVIDENCE=str(evidence), BUILD_VALUES=str(values),
               SPACK_USER_STATE_ROOT=str(state), RAIDER_PERMISSION_PIN="c"*40,
               CSE_GROUP=grp.getgrgid(os.getgid()).gr_name)
    return run, ws, env, {P["CONTROL"]: sha(original)}, lock


def test_repair_resume_and_verify(tmp_path):
    run, ws, env, files, lock = sample(tmp_path)
    previous = sha(lock)
    untouched = ws / "other"
    untouched.write_text("outside receipt")
    untouched.chmod(0o600)
    for phase in ("workspace", "workspace", "core", "finish"):
        P["reconcile"](run, ws, env, files.copy(), verify_files, phase)
    assert previous == sha(lock)
    assert stat.S_IMODE(lock.stat().st_mode) == 0o660
    assert stat.S_IMODE(untouched.stat().st_mode) == 0o600
    assert sha(ws / P["CONTROL"]) == sha(P["PILOT"] / "templates" / P["CONTROL"])
    assert json.loads((run / "permission-verified.json").read_bytes())["verified"]
    (ws / P["CONTROL"]).write_text("unrecorded change")
    with pytest.raises(ValueError, match="Unrecorded"):
        P["reconcile"](run, ws, env, files.copy(), verify_files, "finish")


@pytest.mark.parametrize("issue", ["lock", "missing", "link", "receipt", "mismatch", "outside"])
def test_reject_drift(tmp_path, issue):
    run, ws, env, files, lock = sample(tmp_path)
    receipt = Path(env["SPACK_USER_STATE_ROOT"]) / "cse-outputs.123abc"
    if issue == "lock":
        lock.write_text("changed")
    if issue in ("missing", "link"):
        lock.rename(ws / "saved")
        if issue == "link":
            lock.symlink_to(ws / "saved")
    if issue == "receipt":
        receipt.unlink()
    if issue == "mismatch":
        receipt.write_text('{"entries":[],"trees":[]}')
    if issue == "outside":
        data = json.loads(receipt.read_bytes())
        data["entries"].append(str(tmp_path / "unrelated"))
        receipt.write_text(json.dumps(data))
    import subprocess
    with pytest.raises((ValueError, OSError, subprocess.CalledProcessError)):
        P["reconcile"](run, ws, env, files.copy(), verify_files, "workspace")
    assert sha(ws / P["CONTROL"]) == files[P["CONTROL"]]
    assert not (run / "permission-verified.json").exists()
