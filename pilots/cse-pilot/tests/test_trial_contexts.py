"""Exercise the closure launcher and the in-place Trial 002 admission."""
import fcntl
import json
from pathlib import Path
import runpy
import subprocess

import pytest
import yaml

from test_toolchain_templates import render_text

PILOT = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(PILOT / "scripts/enable-trial-build-contexts.py"))
digest = API["digest"]
migrate = API["migrate"]


def launcher():
    values = yaml.safe_load((PILOT / "site-values.example.yaml").read_text())
    values["build"]["hardening"] = {"scope": "closure"}
    return render_text("cse-build.j2", values=values)


def prepare(tmp_path, site="fran"):
    ws = tmp_path.resolve() / (site + "-trial-002")
    evidence = tmp_path / "solve.1"
    evidence.mkdir()
    for folder in ("configs/common", "configs/surfaces", "catalog", "package-repos"):
        (ws / folder).mkdir(parents=True)
    release = site + "-catalog-002"
    manifest = ws / "workspace-manifest.yaml"
    manifest.write_text(yaml.safe_dump(dict(blueprint="cse-pilot", catalog=dict(system=site, release=release))))
    script = ws / "cse-build"
    old = launcher().replace(API["BOTH"], API["GATE"]).replace(
        'note "$CSE_NODE_CONTEXT-context source', 'note "compute-context source')
    script.write_text(old)
    script.chmod(0o770)
    locks = {}
    sums = []
    platform = {"raider": "aocc", "wheat": "intel-oneapi-compilers"}.get(site, "cce")
    for family in ("gcc", platform):
        for lane in ("core", "common", "serial", "mpi-openmpi" if site in ("raider", "wheat") else "mpi-cray-mpich"):
            name = family + "/" + lane
            folder = ws / "environments" / name
            folder.mkdir(parents=True)
            (folder / "spack.yaml").write_text("spack: {specs: [zlib]}\n")
            lock = folder / "spack.lock"
            lock.write_text(name)
            rel = lock.relative_to(ws).as_posix()
            locks[rel if site == "blueback" else name] = digest(lock)
            sums.append(digest(lock) + "  " + rel)
    (evidence / "locks.sha256").write_text("\n".join(sums) + "\n")
    proof = evidence / "render-verification.json"
    proof.write_text(json.dumps({"rendered_files": {"cse-build": digest(script)}}))
    record = dict(stage="verified-locks", locks=locks)
    if site == "blueback":
        record.update(trial_release=ws.name, catalog_release=release, workspace_manifest_sha256=digest(manifest))
    else:
        record.update(trial=ws.name, catalog=release, manifest=digest(manifest), render_verification_sha256=digest(proof))
    (evidence / "provenance.json").write_text(json.dumps(record))
    return ws, evidence, script


@pytest.mark.parametrize("site", ["fran", "raider", "blueback"])
def test_refresh_once(tmp_path, site):
    ws, evidence, script = prepare(tmp_path, site)
    old = script.read_bytes()
    migrate(ws, evidence)
    assert script.read_bytes() == old and not (ws / ".cse-control-refresh").exists()
    migrate(ws, evidence, True)
    migrate(ws, evidence, True)
    assert script.read_text() == launcher()
    assert script.stat().st_mode & 0o7777 == 0o770
    backup, = (ws / ".cse-control-refresh").glob("*/0/old")
    assert backup.read_bytes() == old
    (ws / "environments/gcc/core/spack.lock").write_text("changed")
    with pytest.raises(ValueError, match="lock hashes"):
        migrate(ws, evidence, True)


def test_active_writer_and_unreviewed_launcher(tmp_path):
    ws, evidence, script = prepare(tmp_path)
    with (ws / ".cse-maintenance.lock").open("w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        with pytest.raises(API["CONTROL"]["RefreshError"], match="operation is active"):
            migrate(ws, evidence, True)
    script.write_text(script.read_text() + "# changed\n")
    with pytest.raises(ValueError, match="recorded render"):
        migrate(ws, evidence, True)


@pytest.mark.parametrize("context", ["login", "compute"])
@pytest.mark.parametrize("action", ["install", "resume"])
def test_context_and_receipt_gate(tmp_path, context, action):
    text = launcher()
    # Run the generated parser and action bodies without a site runtime.
    preamble = text.split('case "$ACTION" in\n  shell|tmux) ;;')[0]
    install = text.split("install_selected() {", 1)[1].split("\n}", 1)[0]
    resume = text.split("\n  resume)\n", 1)[1].split("\n    ;;", 1)[0]
    script = tmp_path / "cse-build"
    folder = tmp_path / "environments/gcc/core"
    folder.mkdir(parents=True)
    (folder / "spack.yaml").write_text("/hardening.yaml\n")
    script.write_text(preamble + """
CSE_ACTION_ENVIRONMENTS=(gcc/core)
BUILD_JOBS=1
note() { echo "$*"; }
verify_locks() { echo verified; }
check_overlay_build_inputs() { :; }
source_fetch_receipt() { echo "$*"; test -s "$CSE_WORKSPACE_ROOT/receipt"; }
cse_run_spack() { echo "SPACK $*"; }
refresh_environment_modules() { :; }
case "$ACTION" in
  install)
    install_selected() {
""" + install + "\n    }\n    install_selected\n    ;;\n  resume)\n" + resume + "\n    ;;\nesac\n")
    cmd = ["bash", str(script), context, action, "--environment", "gcc/core"]
    blocked = subprocess.run(cmd, capture_output=True, text=True)
    assert blocked.returncode and "gcc/core check" in blocked.stdout and "SPACK" not in blocked.stdout
    (tmp_path / "receipt").write_text("ok")
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert context + "-context source" in result.stdout
    assert "verified" in result.stdout and "SPACK" in result.stdout
    assert ("--source-only" if action == "resume" else "--only-concrete --use-buildcache=never") in result.stdout


@pytest.mark.parametrize("context", ["login", "compute"])
@pytest.mark.parametrize("action", ["shell", "tmux", "status", "verify", "install", "permissions", "resume"])
def test_implicit_shared_never_uses_private_checkout(tmp_path, context, action):
    # Run the real parser, selection and closure admission without requiring Spack.
    import os
    text = launcher()
    preamble = text.split('case "$ACTION" in\n  shell|tmux) ;;')[0]
    selection = text[text.index('SELECTED_SPACK_MODE="$REQUESTED_SPACK_MODE"'):text.index('export SPACK_ROOT\n')]
    admission = next(line for line in text.splitlines() if 'approved Spack runtime is missing' in line)
    script = tmp_path / "cse-build"
    script.write_text(preamble + '\nCSE_LOCAL_SPACK_ROOT="$HOME/local"\n' + selection +
                      '\n' + admission + '\necho "$SELECTED_SPACK_MODE $SPACK_ROOT"\n')
    local = tmp_path / "local"
    (local / "bin").mkdir(parents=True)
    (local / "bin/spack").touch()
    shared = tmp_path / "shared"
    script.write_text("\n".join(
        'readonly CSE_RECORDED_SHARED_SPACK_ROOT="$HOME/shared"' if line.startswith("readonly CSE_RECORDED_SHARED_SPACK_ROOT=")
        else line for line in script.read_text().splitlines()) + "\n")
    env = dict(PATH=os.environ["PATH"], HOME=str(tmp_path), CSE_SPACK_MODE_SELECTED="local", SPACK_ROOT=str(local))
    cmd = ["bash", str(script), context, action]
    if action == "resume":
        cmd.extend(["--environment", "gcc/core"])
    blocked = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert blocked.returncode and "shared mode" in blocked.stderr
    shared.mkdir()
    for flags, expected in [([], "shared " + str(shared)), (["--spack-mode", "shared"], "shared " + str(shared)),
                            (["--spack-mode=local"], "local " + str(local)), (["--spack-mode", "auto"], "local " + str(local))]:
        result = subprocess.run(cmd + flags, env=env, capture_output=True, text=True, check=True)
        assert result.stdout.strip() == expected


def test_shared_default_after_prior_controls(tmp_path, monkeypatch):
    from test_foundation_views import legacy

    ws, evidence, script = legacy(tmp_path, "fran")
    old = script.read_text()
    for before, after in API["SHARED_DEFAULT"]:
        old = old.replace(after, before)
    script.write_text(old)
    proof = evidence / "render-verification.json"
    data = json.loads(proof.read_text())
    data["rendered_files"]["cse-build"] = digest(script)
    proof.write_text(json.dumps(data))
    history = evidence / "provenance.json"
    data = json.loads(history.read_text())
    data["render_verification_sha256"] = digest(proof)
    history.write_text(json.dumps(data))
    # Reproduce the original two transactions before applying the mode change.
    with monkeypatch.context() as patch:
        patch.setitem(migrate.__globals__, "with_shared_default", lambda text: text)
        migrate(ws, evidence, True)
        migrate(ws, evidence, True, foundation=True)
    assert 'REQUESTED_SPACK_MODE="auto"' in script.read_text()
    previous = {p: digest(p) for p in ws.glob("environments/*/*/spack.*")}
    migrate(ws, evidence, True, foundation=True)
    assert script.read_text() == launcher()
    migrate(ws, evidence, True, foundation=True)
    assert len(list(ws.glob(".cse-control-refresh/*/record.json"))) == 3
    assert all(digest(p) == value for p, value in previous.items())
