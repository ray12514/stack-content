"""Admit a launcher-only Trial 002 context change under the CSE refresh lock."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile

import yaml

CONTROL = runpy.run_path(str(Path(__file__).with_name("refresh-workspace-controls.py")))
GATE = '''case "$ACTION" in
  install|resume)
    [ "$CSE_NODE_CONTEXT" = compute ] || fail "closure trial installation requires the compute context; fetch separately first"
    ;;
esac'''
MARKER = 'readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"'
BOTH = "# Closure source checks apply in both contexts.\n" + MARKER
BEFORE = '''  login      Use for preparation, verification, source fetch and handoff.
  compute    Install and resume require compute context and current fetch
             receipts. Enter a site compute allocation before starting.'''
AFTER = '''  login      Install and resume with verified fetch receipts where permitted.
  compute    Install or resume the same locks inside a compute allocation.
             Context selects the stage. It does not allocate a node.'''


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def update(text):
    for token in ('source_fetch_receipt "$environment" check',
                  'source_fetch_receipt "$REQUESTED_ENVIRONMENT" check',
                  'install --only-concrete --use-buildcache=never', '--source-only',
                  'check_overlay_build_inputs', 'cse_select_build_context "$CSE_NODE_CONTEXT"',
                  'approved Spack runtime is missing', 'case "$CSE_NODE_CONTEXT" in'):
        require(token in text, "Unexpected closure launcher. Missing " + token)
    if MARKER in text:
        require(GATE not in text and text.count(MARKER) == 1, "Conflicting context policy")
        return text
    require(text.count(GATE) == 1, "Expected one known Trial 002 build-context gate")
    text = text.replace(GATE, BOTH)
    for action in ("build", "resume"):
        old = 'note "compute-context source ' + action
        require(text.count(old) == 1, "Unexpected source context message")
        text = text.replace(old, 'note "$CSE_NODE_CONTEXT-context source ' + action)
    return (text.replace(BEFORE, AFTER)
            .replace("hashes on compute. Module and view refresh remain separate.",
                     "hashes in either context. Module and view refresh remain separate.")
            .replace("Verify and fetch on login. After source review, run ./cse-build compute install in an allocation.",
                     "Verify and fetch first. After source review use login or compute install where permitted."))


def migrate(workspace, evidence, apply=False):
    require(workspace.is_absolute() and not workspace.is_symlink(), "Use the verified shared workspace")
    workspace = workspace.resolve(strict=True)
    with CONTROL["_refresh_access"](workspace, not apply):
        manifest = workspace / "workspace-manifest.yaml"
        identity = CONTROL["_workspace_identity"](yaml.safe_load(manifest.read_bytes()))
        site = identity[1]
        require(site in ("fran", "blueback", "raider") and workspace.name == site + "-trial-002",
                "Expected a verified Trial 002 workspace")
        require(identity[2] in ({site + "-catalog-002", "raider-catalog-003"} if site == "raider"
                               else {site + "-catalog-002"}), "Unexpected catalog release")
        history = json.loads((evidence / "provenance.json").read_bytes())
        require(history["stage"] == "verified-locks" and
                history.get("trial", history.get("trial_release")) == workspace.name and
                history.get("manifest", history.get("workspace_manifest_sha256")) == digest(manifest),
                "Verify the original manifest against the completed solve")
        locks = sorted(workspace.glob("environments/*/*/spack.lock"))
        actual = sorted(digest(p) + "  " + p.relative_to(workspace).as_posix() for p in locks)
        require(len(locks) == 8 and all(p.is_file() and not p.is_symlink() for p in locks)
                and actual == sorted((evidence / "locks.sha256").read_text().splitlines()),
                "Eight verified lock hashes are required")
        mapping = {p.relative_to(workspace).as_posix() if site == "blueback" else
                   p.parent.relative_to(workspace / "environments").as_posix(): digest(p)
                   for p in locks}
        require(mapping == history["locks"] and
                history.get("catalog", history.get("catalog_release")) == identity[2],
                "Lock set or catalog differs from the recorded solve")
        launcher = CONTROL["_safe_path"](workspace, Path("cse-build"))
        info = launcher.stat()
        require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o770,
                "Run as the original launcher owner after the permissions handoff")
        original = launcher.read_bytes().decode()
        revised = update(original)
        proof = evidence / "render-verification.json"
        if site in ("fran", "raider"):
            require(digest(proof) == history["render_verification_sha256"], "Render proof changed")
            expected = json.loads(proof.read_bytes())["rendered_files"]["cse-build"]
            if expected != digest(launcher):
                require(original == revised and admitted(workspace, expected, original),
                        "Launcher differs from the recorded render and admission history")
        subprocess.run(["bash", "-n"], input=revised, text=True, check=True)
        print("Workspace", workspace)
        print("Launcher SHA-256", digest(launcher), "->", hashlib.sha256(revised.encode()).hexdigest())
        if original == revised:
            print("Both contexts already enabled")
            return
        if not apply:
            print("Preview only. No files changed.")
            return
        guards = CONTROL["_input_guards"](workspace)
        with tempfile.TemporaryDirectory() as folder:
            staged = Path(folder) / "cse-build"
            staged.write_bytes(revised.encode())
            staged.chmod(0o770)
            require(launcher.read_bytes() == original.encode(), "Launcher changed during review")
            record = CONTROL["_apply_transaction"](workspace, [(Path("cse-build"), staged)],
                        identity, "startup", path_policy="startup", guards=guards)
        print("Launcher refresh record", record)
        print("Both contexts enabled. Eight locks preserved.")


def admitted(workspace, expected, current):
    for record in (workspace / ".cse-control-refresh").glob("*/record.json"):
        row = json.loads(record.read_bytes())
        if row.get("status") != "applied" or row.get("workspace") != str(workspace):
            continue
        entries = row.get("entries", [])
        if len(entries) != 1 or entries[0]["path"] != "cse-build":
            continue
        old = record.parent / "0/old"
        if (old.is_file() and not old.is_symlink() and digest(old) == expected
                and entries[0]["new"]["sha256"] == digest(workspace / "cse-build")
                and update(old.read_bytes().decode()) == current):
            return True
    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o007)
    try:
        migrate(args.workspace, args.evidence, args.apply)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError,
            CONTROL["RefreshError"], yaml.YAMLError) as error:
        sys.exit("HOLD — context update: " + str(error))
