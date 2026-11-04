#!/usr/bin/env python3
"""Preview or update one trial environment's explicit Miniforge version pin.

Run with the prepared Spack tool's Python. This changes only spack.yaml and
retains its previous bytes and lock for review; it never runs Miniforge,
concretizes, installs, refreshes modules or uninstalls anything.
"""

import argparse
import copy
import difflib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile


OLD_VERSIONS = ("26.1.1-3", "26.7.2-1")
NEW_VERSION = "26.9.4-1"
SUPPORTED_VERSIONS = "(?:" + "|".join(re.escape(v) for v in OLD_VERSIONS + (NEW_VERSION,)) + ")"
SPEC = re.compile(r"^(?:(?:builtin|cse_trials)\.)?miniforge3(?=@|\s|$)")
LINE = re.compile(
    r"^([ \t]*-[ \t]*[\"']?)(?:(?:builtin|cse_trials)\.)?miniforge3@"
    + SUPPORTED_VERSIONS + r"(?=$|[ \t\"'~+%^])", re.MULTILINE
)


def support():
    path = Path(__file__).with_name("workspace-overlay.py")
    spec = importlib.util.spec_from_file_location("miniforge_workspace_overlay", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def root_intent(document, previous_versions=None):
    """Change only explicit root/definition specs, preserving every other field."""
    if not isinstance(document, dict) or not isinstance(document.get("spack"), dict):
        raise ValueError("Expected a Spack environment manifest")
    expected = copy.deepcopy(document)
    found = []

    def replace(value):
        if isinstance(value, str) and SPEC.match(value):
            match = re.match(
                r"^(?:(?:builtin|cse_trials)\.)?miniforge3@"
                + "(" + SUPPORTED_VERSIONS + r")(?=$|[ \t~+%^])(.*)$", value
            )
            if not match:
                raise ValueError("Expected an exact supported Miniforge pin: " + value)
            found.append(value)
            if previous_versions is not None:
                previous_versions.append(match.group(1))
            return "miniforge3@" + NEW_VERSION + match.group(2)
        if isinstance(value, list):
            return [replace(item) for item in value]
        if isinstance(value, dict):
            return {key: replace(item) for key, item in value.items()}
        return value

    spack = expected["spack"]
    for field in ("specs", "definitions"):
        if field in spack:
            spack[field] = replace(spack[field])
    if not found:
        raise ValueError("No explicit Miniforge root in this environment; select its Core environment")
    return expected


def update(workspace, environment, apply=False):
    overlay = support()
    workspace = overlay.safe_workspace(workspace)
    overlay.select_environment(workspace, environment)
    manifest = workspace / "environments" / environment / "spack.yaml"
    lock = manifest.with_name("spack.lock")
    for path in (workspace / "environments", manifest.parent.parent, manifest.parent, manifest, lock):
        if path.is_symlink():
            raise ValueError("Refusing a symlinked environment input: " + str(path))
    with overlay.maintenance(workspace):
        overlay.require_build_idle(workspace)
        overlay.ready(workspace)
        overlay.validate_repository(workspace, "cse_trials")
        recipe = workspace / "package-repos/spack_repo/cse_trials/packages/miniforge3/package.py"
        if not recipe.is_file():
            raise ValueError("Apply the reviewed Miniforge overlay before updating the root")
        before = manifest.read_bytes()
        document = overlay.recovery.read_yaml(manifest)
        previous_versions = []
        expected = root_intent(document, previous_versions)
        after = LINE.sub(lambda match: match.group(1) + "miniforge3@" + NEW_VERSION,
                         before.decode("utf-8")).encode("utf-8")
        # Compare parsed documents before touching the workspace. Unsupported
        # inline/matrix spellings must be reviewed manually, never guessed.
        with tempfile.TemporaryDirectory(prefix="miniforge-root-preview-") as temporary:
            candidate = Path(temporary) / "spack.yaml"
            candidate.write_bytes(after)
            if overlay.recovery.read_yaml(candidate) != expected:
                raise ValueError("Unsupported Miniforge root layout; review the selected manifest manually")
        if before == after:
            print(environment + ": root already selects miniforge3@" + NEW_VERSION)
            print("This does not prove that its lock or installed prefix has been updated.")
            return None
        print("".join(difflib.unified_diff(
            before.decode("utf-8").splitlines(True), after.decode("utf-8").splitlines(True),
            fromfile=str(manifest), tofile=str(manifest) + " (proposed)")), end="")
        if not apply:
            print("Preview only. Repeat with --apply after reviewing this diff.")
            return None
        record = Path(tempfile.mkdtemp(prefix="miniforge-update-", dir=str(workspace)))
        print("Root update record: " + str(record))
        shutil.copy2(str(manifest), str(record / "spack.yaml.before"))
        lock_before = lock.read_bytes() if lock.is_file() else None
        if lock_before is not None:
            shutil.copy2(str(lock), str(record / "spack.lock.before"))
        receipt = {
            "environment": environment, "workspace": str(workspace),
            "old_versions": sorted(set(previous_versions)), "new_version": NEW_VERSION,
            "manifest_before_sha256": overlay.recovery.digest(before),
            "manifest_after_sha256": overlay.recovery.digest(after),
            "lock_sha256": overlay.recovery.digest(lock_before) if lock_before is not None else None,
            "status": "prepared",
        }
        receipt_path = record / "record.json"
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        mode = stat.S_IMODE(manifest.stat().st_mode)
        fd, temporary = tempfile.mkstemp(prefix=".miniforge-root-", dir=str(manifest.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(after)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, mode)
            os.replace(temporary, str(manifest))
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        receipt["status"] = "applied"
        try:
            overlay.recovery.atomic_write(receipt_path, overlay.recovery.json_bytes(receipt))
        except BaseException:
            # A failed receipt must not leave an apparently failed operation
            # with a changed root. Retain the original prepared receipt.
            overlay.recovery.atomic_write(manifest, before)
            manifest.chmod(mode)
            raise
        print("The selected lock is unchanged; explicitly reconcretize before resuming.")
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=os.environ.get("CSE_BUILD_WORKSPACE"))
    parser.add_argument("--environment", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.workspace:
        parser.error("use the prepared CSE shell or --workspace")
    try:
        update(args.workspace, args.environment, args.apply)
    except (ValueError, OSError) as error:
        parser.exit(1, "Miniforge root update failed: " + str(error) + "\n")


if __name__ == "__main__":
    main()
