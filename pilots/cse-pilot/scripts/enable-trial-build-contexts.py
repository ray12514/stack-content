"""Admit Trial 002 launcher and optional Foundation updates under the CSE refresh lock."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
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



SHARED_DEFAULT = (
    ("REQUESTED_SPACK_MODE=\"auto\"",
     "REQUESTED_SPACK_MODE=\"shared\""),
    ("  auto        Use the recorded checkout when accessible; otherwise follow the\n              workspace's recorded shared/local preference (default).",
     "  auto        Explicitly allow inherited or recorded runtime selection.\n  Default     Use shared unless a different --spack-mode is requested."),
    ("approved Spack runtime is missing; return to controlled tool admission",
     "approved Spack runtime is missing ($SELECTED_SPACK_MODE mode). Check the recorded checkout."),
)


def with_shared_default(text):
    """Change only the reviewed launcher default, help and missing-runtime diagnostic."""
    for old, new in SHARED_DEFAULT:
        require(text.count(old) + text.count(new) == 1, "Unexpected Spack selection policy")
        text = text.replace(old, new)
    return text


def with_foundation(text):
    """Use the exact, render-independent checks from the pinned launcher."""
    template = (Path(__file__).resolve().parents[1] / "templates/cse-build.j2").read_text()
    start = "# CSE merged Foundation v1"
    end = "# End CSE merged Foundation"
    check = template[template.index(start):template.index(end) + len(end)]
    refresh = '  cse_run_spack -e "$CSE_WORKSPACE_ROOT/environments/$environment" env view regenerate'
    publishing = "publish_presentation_modules() {\n  verify_locks"
    replacements = (
        ("refresh_environment_modules() {", check + "\n\nrefresh_environment_modules() {"),
        (refresh, '  check_foundation_view "$environment" before\n' + refresh +
         '\n  check_foundation_view "$environment" after'),
        (publishing, template[template.index(publishing):template.index("\n\n", template.index(publishing))]),
    )
    for anchor, new in replacements:
        require(template.count(new) == 1 and text.count(anchor) == 1, "Unexpected launcher anchor")
        if start in text and anchor == "refresh_environment_modules() {":
            require(new in text, "Unknown Foundation checker")
        if new not in text:
            text = text.replace(anchor, new)
    return text


def require_idle(workspace):
    build = runpy.run_path(str(Path(__file__).resolve().parents[1] / "templates/scripts/workspace-build.py"))
    try:
        build["require_recovery_idle"](workspace)
        build["_reject_unfinished_overlay"](workspace)
    except build["BuildError"] as error:
        raise ValueError(str(error)) from error


def foundation_updates(workspace, locks):
    require_idle(workspace)
    roster = yaml.safe_load((Path(__file__).resolve().parents[1] / "roster.yaml").read_bytes())
    approved = sorted(roster["specs"]["foundation"])
    core = [p for p in locks if p.parent.name == "core"]
    require(len(core) == 2, "Expected two Core environments")
    updates = {}
    bases = set()
    for lock in core:
        lane = lock.parent.parent.name
        tree = json.loads(lock.read_bytes())
        nodes = [tree["concrete_specs"][root["hash"]] for root in tree["roots"]
                 if root.get("group") == "foundation"]
        require(sorted(n["name"] + "@" + str(n["version"]) for n in nodes) == approved
                and all(not n.get("external") for n in nodes), "Unapproved Foundation roots for " + lane)
        relative = lock.relative_to(workspace).with_name("spack.yaml")
        path = CONTROL["_safe_path"](workspace, relative)
        raw = path.read_bytes()
        doc = yaml.safe_load(raw)
        view = doc["spack"]["view"]["foundation"]
        root = Path(view["root"])
        require(root.is_absolute() and ".." not in root.parts and root.parts[-2:] == (lane, "foundation"),
                "Unexpected Foundation root for " + lane)
        bases.add(root.parent.parent)
        projection = view.pop("projections", None)
        require(view == dict(root=str(root), link="roots", link_type="symlink", group="foundation"),
                "Unexpected Foundation settings for " + lane)
        if projection is None:
            require(doc == yaml.safe_load(raw), "Unexpected empty projection")
            continue
        require(projection == {"all": "{name}"}, "Unrecognized Foundation projection for " + lane)
        old = b"      group: foundation\n      projections:\n        all: '{name}'\n"
        require(raw.count(old) == 1, "Unrecognized Core formatting for " + lane)
        revised = raw.replace(old, b"      group: foundation\n")
        require(yaml.safe_load(revised) == doc and path.stat().st_uid == os.geteuid(),
                "Check Core manifest ownership or non-view differences")
        updates[relative] = (raw, revised, stat.S_IMODE(path.stat().st_mode))
    require(len(bases) == 1, "Compiler surfaces have different view parents")
    roots = [shlex.split(line) for line in (workspace / "cse-build").read_text().splitlines()
             if line.startswith("export CSE_VIEWS_ROOT=")]
    require(roots == [["export", "CSE_VIEWS_ROOT=" + str(next(iter(bases)))]],
            "Foundation root differs from the launcher")
    return updates


def recipe_api():
    return runpy.run_path(str(Path(__file__).with_name("trial-recipe-location.py")))


def migrate(workspace, evidence, apply=False, foundation=False, share_recipes=False):
    require(workspace.is_absolute() and not workspace.is_symlink(), "Use the verified shared workspace")
    workspace = workspace.resolve(strict=True)
    with CONTROL["_refresh_access"](workspace, not apply):
        manifest = workspace / "workspace-manifest.yaml"
        identity = CONTROL["_workspace_identity"](yaml.safe_load(manifest.read_bytes()))
        site = identity[1]
        require(site in ("fran", "blueback", "raider", "wheat") and workspace.name == site + "-trial-002",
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
        revised = with_shared_default(update(original))
        updates = {}
        if foundation:
            updates = foundation_updates(workspace, locks)
            revised = with_foundation(revised)
        proof = evidence / "render-verification.json"
        if site in ("fran", "raider", "wheat"):
            require(digest(proof) == history["render_verification_sha256"], "Render proof changed")
            expected = json.loads(proof.read_bytes())["rendered_files"]["cse-build"]
            if expected != digest(launcher):
                require(admitted(workspace, expected, original),
                        "Launcher differs from the recorded render and admission history")
        if share_recipes:
            require(not foundation and revised == original and
                    "# CSE merged Foundation v1" in original,
                    "Complete the Trial 002 context update before relocating recipes")
            require_idle(workspace)
            api = recipe_api()
            files = (api["seed_proof"](workspace, original, history, CONTROL) if site == "blueback"
                     else json.loads(proof.read_bytes())["rendered_files"])
            revised, updates = api["prepare"](workspace, original, files, CONTROL, apply)
        subprocess.run(["bash", "-n"], input=revised, text=True, check=True)
        print("Workspace", workspace)
        print("Launcher SHA-256", digest(launcher), "->", hashlib.sha256(revised.encode()).hexdigest())
        if original != revised:
            updates = {Path("cse-build"): (original.encode(), revised.encode(), 0o770), **updates}
        if not updates:
            print("Requested controls already enabled")
            return
        for path in updates:
            print("Change", path)
        if not apply:
            print("Preview only. No files changed.")
            return
        guards = CONTROL["_input_guards"](workspace)
        with tempfile.TemporaryDirectory() as folder:
            entries = []
            for index, (path, (before, after, mode)) in enumerate(updates.items()):
                staged = Path(folder) / str(index)
                staged.write_bytes(after)
                staged.chmod(mode)
                require((workspace / path).read_bytes() == before, "Input changed during review")
                entries.append((path, staged))
            policy = "foundation" if foundation else "startup"
            if share_recipes:
                policy = "recipe-location"
                config = CONTROL["RECIPE_CONFIG"]
                require([path for path, _ in entries] == [Path("cse-build"), config],
                        "Expected a paired recipe update")
                guards = CONTROL["_input_guards"](workspace, recipe_config=[
                    CONTROL["_fingerprint"](workspace / config), CONTROL["_fingerprint"](entries[1][1])])
            record = CONTROL["_apply_transaction"](workspace, entries, identity, policy,
                                                   path_policy=policy, guards=guards)
        print("Launcher refresh record", record)
        print("Both contexts enabled. Eight locks preserved.")


def admitted(workspace, expected, current, remaining=5):
    """Replay reviewed changes through the shared default and recipe relocation."""
    if remaining == 0:
        return False
    for record in (workspace / ".cse-control-refresh").glob("*/record.json"):
        row = json.loads(record.read_bytes())
        if row.get("status") != "applied" or row.get("workspace") != str(workspace):
            continue
        entries = row.get("entries", [])
        if not entries or entries[0]["path"] != "cse-build":
            continue
        old = record.parent / "0/old"
        if (not old.is_file() or old.is_symlink() or
                entries[0]["new"]["sha256"] != hashlib.sha256(current.encode()).hexdigest()):
            continue
        source = old.read_bytes().decode()
        policy = row.get("path_policy")
        if policy == "foundation":
            revised = with_foundation(update(source))
        elif (policy == "recipe-location" and len(entries) == 2 and
              entries[1]["path"] == str(CONTROL["RECIPE_CONFIG"])):
            api = recipe_api()
            revised = api["relocate"](source, workspace if
                Path(api["field"](current, "BUILTIN_REPO_CHECKOUT")) == api["target"](workspace) else None)
        elif policy == "startup" and len(entries) == 1:
            revised = update(source)
        else:
            continue
        if current == source or current not in (revised, with_shared_default(revised)):
            continue
        if digest(old) == expected or admitted(workspace, expected, source, remaining - 1):
            return True
    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--foundation", action="store_true", help="Also merge the two Trial 002 Core views")
    parser.add_argument("--share-recipes", action="store_true", help="Relocate Trial 002 recipes after context admission")
    args = parser.parse_args()
    os.umask(0o007)
    try:
        migrate(args.workspace, args.evidence, args.apply, args.foundation, args.share_recipes)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError,
            CONTROL["RefreshError"], yaml.YAMLError) as error:
        sys.exit("HOLD — context update: " + str(error))
