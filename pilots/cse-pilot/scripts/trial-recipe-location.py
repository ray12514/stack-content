"""Publish an independent, group-readable copy of the exact admitted Trial 002 recipes."""
import grp
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import stat
import subprocess
import tempfile

import yaml

PIN = "d4f7c711a6a42f1c4d551c8fd10fce9a11340a81"
ORIGIN = "https://github.com/spack/spack-packages.git"
BUILTIN = Path("repos/spack_repo/builtin")
CONFIG = Path("configs/common/repos.yaml")
validate = runpy.run_path(str(Path(__file__).with_name("create-build-values.py")))["approved_builtin_path"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def field(text, name):
    prefix = "readonly CSE_" + name + "="
    raw, = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
    value, = shlex.split(raw)
    return value


def target(text):
    root = Path(field(text, "RECORDED_SHARED_SPACK_ROOT"))
    require(root.is_absolute() and root.parts[-2:] == ("spack", "1.2.2") and ".." not in root.parts,
            "Check the recorded shared Spack tools root")
    return root.parent.parent / ("spack-packages-" + PIN)


def relocate(text):
    dest = target(text)
    for key, path in (("BUILTIN_REPO_CHECKOUT", dest), ("BUILTIN_REPO_PATH", dest / BUILTIN)):
        prefix = "readonly CSE_" + key + "="
        old, = [line for line in text.splitlines() if line.startswith(prefix)]
        text = text.replace(old + "\n", prefix + shlex.quote(str(path)) + "\n", 1)
    return text


def config_bytes(raw, source, dest):
    config = yaml.safe_load(raw)
    builtin = config["repos"]["builtin"]
    require(builtin == dict(git=ORIGIN, commit=PIN, destination=str(source)),
            "Check the rendered recipe origin, pin and destination")
    line, = [line for line in raw.splitlines() if line.startswith(b"    destination: ")]
    changed = raw.replace(line, b"    destination: " + json.dumps(str(dest)).encode(), 1)
    builtin["destination"] = str(dest)
    require(yaml.safe_load(changed) == config, "Unexpected repository policy change")
    return changed


def verify(checkout):
    require(checkout.is_absolute() and checkout.resolve(strict=True) == checkout and
            (checkout / ".git").is_dir() and not (checkout / ".git").is_symlink(),
            "Expected a real, independent recipe checkout")
    require(validate(checkout / BUILTIN, PIN, ORIGIN) == (checkout / BUILTIN, checkout),
            "Unexpected builtin recipe layout")


def access(root, gid, seal=False):
    def fail(error):
        raise error
    for directory, dirs, files in os.walk(root, topdown=False, onerror=fail):
        for path in [*(Path(directory) / f for f in files), Path(directory)]:
            info = path.lstat()
            require(stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
                    "Unsafe entry in shared recipe checkout")
            mode = 0o550 if stat.S_ISDIR(info.st_mode) or info.st_mode & 0o111 else 0o440
            if seal:
                if info.st_gid != gid:
                    os.chown(path, -1, gid)
                path.chmod(mode)
            else:
                require(info.st_gid == gid and stat.S_IMODE(info.st_mode) == mode,
                        "Check existing recipe copy permissions with its owner")
        require(not any((Path(directory) / d).is_symlink() for d in dirs), "Linked recipe directory")


def publish(source, dest, gid, apply):
    if dest.exists() or dest.is_symlink():
        require(dest.is_dir() and not dest.is_symlink(), "Unsafe existing recipe destination")
        access(dest, gid)
        verify(dest)
        print("Verified existing shared recipe checkout", dest)
        return
    verify(source)
    require(source != dest and source not in dest.parents, "Check the original recipe checkout")
    if not apply:
        return
    require(os.access(dest.parent, os.W_OK | os.X_OK),
            "Shared tools owner must stage the pinned checkout in " + str(dest.parent))
    # Fetch just the commit from disk. Never inherit private Git config, hooks, refs or hard links.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".recipe-") as private:
        stage = Path(private) / "checkout"
        stage.mkdir()
        def git(*args):
            subprocess.run(["git", "-C", str(stage), "-c", "core.logAllRefUpdates=false",
                            *args], env=env, check=True)
        git("init", "-q", "--template=")
        git("fetch", "-q", "--no-tags", "--no-recurse-submodules", "--depth=1", str(source), PIN)
        (stage / ".git/FETCH_HEAD").unlink()
        git("checkout", "-q", "--detach", PIN)
        git("remote", "add", "origin", ORIGIN)
        verify(stage)
        access(stage, gid, seal=True)
        access(stage, gid)
        require(not dest.exists() and not dest.is_symlink(), "Recipe destination appeared. Retry while idle.")
        # Moving across parents can require write access on the moved directory.
        # Keep it owner-only during the rename. Children are already sealed.
        stage.chmod(0o700)
        stage.rename(dest)
        dest.chmod(0o550)
    verify(dest)
    print("Published read-only shared recipe checkout", dest)


def check_receipts(ws, expected):
    """Only renew a prior successful intake automatically for a destination-only change."""
    build = runpy.run_path(str(Path(__file__).resolve().parents[1] / "templates/scripts/workspace-build.py"))
    cache = str(Path(os.environ["CSE_RESTRICTED_ROOT"]) / "cache/source")
    for lock in sorted(ws.glob("environments/*/*/spack.lock")):
        lane = str(lock.parent.relative_to(ws / "environments"))
        directory = ws / ".cse-source-fetch" / lane
        path = directory / "receipt.json"
        if not path.exists():
            continue
        log = directory / "fetch.log"
        require(path.resolve() == path and log.resolve() == log, "Linked source evidence for " + lane)
        receipt = json.loads(path.read_bytes())
        try:
            snap = build["fetch_snapshot"](ws, lane, cache)
        except (build["BuildError"], RuntimeError) as exc:
            raise ValueError(str(exc)) from exc
        if receipt["snapshot"] == snap:
            continue
        snap["inputs"][str(CONFIG)] = expected
        require(receipt.get("schema_version") == 1 and receipt.get("status") == "fetched" and
                receipt["snapshot"] == snap and log.is_file() and
                hashlib.sha256(log.read_bytes()).hexdigest() == receipt.get("fetch_log_sha256"),
                "Additional input drift or incomplete source evidence for " + lane +
                ". Review the original receipt and log before a separate intake retry.")


def prepare(ws, text, proof, control, apply):
    dest = target(text)
    tools = dest.parent
    require(tools.resolve(strict=True) == tools and str(tools) == os.environ["CSE_TOOLS_ROOT"]
            and tools != ws and ws not in tools.parents and Path.home() not in dest.parents,
            "Use the original shared CSE tools area outside the workspace and home")
    for key in ("WORKDIR", "WORK_ROOT", "SPACK_USER_STATE_ROOT", "SPACK_USER_CACHE_PATH"):
        if os.environ.get(key):
            require(Path(os.environ[key]).resolve() not in dest.parents, "Shared tools are under " + key)
    group = field(text, "RECORDED_GROUP")
    require(group == os.environ["CSE_GROUP"], "Recorded builder group differs from session")
    gid = grp.getgrnam(group).gr_gid
    require(gid in [os.getegid(), *os.getgroups()], "Check builder group membership")
    src = Path(field(text, "BUILTIN_REPO_CHECKOUT"))
    require(str(src / BUILTIN) == field(text, "BUILTIN_REPO_PATH"), "Recipe paths disagree")
    path = control["_safe_path"](ws, CONFIG)
    raw = path.read_bytes()
    expected = proof[str(CONFIG)]
    if hashlib.sha256(raw).hexdigest() != expected:
        require(src == dest, "Repository configuration differs from the verified render")
        for record in (ws / ".cse-control-refresh").glob("*/record.json"):
            row = json.loads(record.read_bytes())
            if (row.get("status") == "applied" and row.get("path_policy") == "recipe-location"
                    and row.get("workspace") == str(ws)):
                old = control["_safe_path"](record.parent, Path("1/old")).read_bytes()
                if hashlib.sha256(old).hexdigest() == expected:
                    original = Path(yaml.safe_load(old)["repos"]["builtin"]["destination"])
                    require(config_bytes(old, original, dest) == raw, "Changed shared recipe configuration")
                    break
        else:
            raise ValueError("Missing verified recipe relocation history")
    changed = config_bytes(raw, src, dest)
    check_receipts(ws, expected)
    print("Approved recipes", PIN, "from", src, "to", dest)
    publish(src, dest, gid, apply)
    if src == dest:
        return text, {}
    return relocate(text), {CONFIG: (raw, changed, 0o660)}
