"""Optional pinned-runtime regressions for environment-scoped tracked dispatch.

Set CSE_SPACK_TEST_ROOT to an existing Spack 1.2.2 checkout. All repository,
cache, store and environment state used by these tests is private to tmp_path.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from test_toolchain_templates import TEMPLATE_ROOT, render_text


@pytest.fixture
def pinned_runtime(tmp_path):
    value = os.environ.get("CSE_SPACK_TEST_ROOT")
    if not value:
        pytest.skip("CSE_SPACK_TEST_ROOT is required for pinned Spack integration checks")
    spack = Path(value) / "bin/spack"
    assert spack.is_file(), "pinned Spack executable is missing"
    version = subprocess.run([str(spack), "--version"], capture_output=True, text=True, check=True)
    assert version.stdout.strip().split()[0] == "1.2.2"
    root = tmp_path / "workspace"
    for namespace in ("builtin", "cse_trials"):
        repo = root / "package-repos/spack_repo" / namespace
        (repo / "packages/tiny").mkdir(parents=True)
        (repo / "repo.yaml").write_text("repo:\n  namespace: " + namespace + "\n  api: v2.0\n")
        (repo / "packages/tiny/package.py").write_text(
            'from spack.package import *\nclass Tiny(Package):\n    version("1.0", sha256="' + "a" * 64 + '")\n')
    base = tmp_path / "base"
    base.mkdir()
    (base / "repos.yaml").write_text("repos:\n  builtin: " + str(root / "package-repos/spack_repo/builtin") + "\n")
    (base / "config.yaml").write_text(yaml.safe_dump({"config": {
        "misc_cache": str(tmp_path / "base-misc"), "source_cache": str(tmp_path / "base-source"),
        "install_tree": {"root": str(tmp_path / "base-store")}}}))
    common = root / "configs/common"
    common.mkdir(parents=True)
    (common / "repos.yaml").write_text("repos::\n  cse_trials: ../../package-repos/spack_repo/cse_trials\n  builtin: "
                                      + str(root / "package-repos/spack_repo/builtin") + "\n")
    paths = {"misc": str(root / "selected-misc"), "source": str(root / "selected-source"),
             "store": str(root / "selected-store")}
    (common / "config.yaml").write_text(yaml.safe_dump({"config": {
        "misc_cache": paths["misc"], "source_cache": paths["source"], "install_tree": {"root": paths["store"]}}}))
    selected = root / "environments/cce/mpi"
    selected.mkdir(parents=True)
    (selected / "spack.yaml").write_text("spack:\n  include:\n  - ../../../configs/common\n  specs: [tiny]\n  view: false\n")
    hash_value = "a" * 32
    (selected / "spack.lock").write_text(json.dumps({
        "_meta": {"file-type": "spack-lockfile", "lockfile-version": 6, "specfile-version": 5},
        "roots": [{"hash": hash_value, "spec": "tiny"}],
        "concrete_specs": {hash_value: {"name": "tiny", "namespace": "cse_trials", "version": "1.0",
            "parameters": {}, "arch": {"platform": "linux", "platform_os": "rhel8", "target": "x86_64_v3"}}}}))
    scripts = root / "scripts"
    scripts.mkdir()
    for name in ("workspace-output-tracker.py", "workspace_output_tracker.py", "workspace-build.py", "overlay-recovery.py"):
        shutil.copyfile(TEMPLATE_ROOT / "scripts" / name, scripts / name)
    empty = tmp_path / "empty-system"
    empty.mkdir()
    receipt = tmp_path / "receipt"
    receipt.write_text("")
    environment = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CSE_BUILD_WORKSPACE=str(root),
                       CSE_WORKSPACE_ROOT=str(root), CSE_TEST_PINNED_SPACK=str(spack),
                       SPACK_USER_CONFIG_PATH=str(base), SPACK_SYSTEM_CONFIG_PATH=str(empty),
                       SPACK_USER_CACHE_PATH=str(tmp_path / "user"), CSE_OUTPUT_RECEIPT=str(receipt),
                       CSE_INSTALL_TREE_ROOT=paths["store"])
    environment.pop("SPACK_ENV", None)
    environment.pop("SPACK_DISABLE_LOCAL_CONFIG", None)
    return root, selected, spack, environment, paths


def test_launcher_uses_selected_namespace_store_and_caches(pinned_runtime):
    root, selected, _, environment, paths = pinned_runtime
    values = yaml.safe_load((TEMPLATE_ROOT.parent / "site-values.example.yaml").read_text())
    launcher = render_text("cse-build.j2", values=values)
    function = launcher.split("cse_run_spack() {", 1)[1].split("\n}\n", 1)[0]
    code = ('import json,spack.repo,spack.store,spack.caches;'
            'print(json.dumps({"namespace":spack.repo.PATH.get_repo("cse_trials").namespace,'
            '"store":str(spack.store.STORE.root),"misc":str(spack.caches.MISC_CACHE.root),'
            '"source":str(spack.caches.FETCH_CACHE.root)}))')
    shell = ('fail() { echo "$*" >&2; exit 2; }\n'
             'spack() { "$CSE_TEST_PINNED_SPACK" "$@"; }\n'
             'cse_start_output_tracking() { :; }\n'
             'cse_run_spack() {' + function + '\n}\ncse_run_spack "$@"')
    before = (selected / "spack.lock").read_bytes()
    result = subprocess.run(["bash", "-c", shell, "bash", "-e", str(selected), "python", "-c", code],
                            env=environment, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    reported = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"namespace"')))
    assert reported == dict(paths, namespace="cse_trials")
    assert (selected / "spack.lock").read_bytes() == before


def test_resume_child_validates_locked_roots_in_selected_namespace(pinned_runtime):
    root, selected, spack, environment, _ = pinned_runtime
    runner = root / "validate.py"
    runner.write_text('''import importlib.util, json, os
from pathlib import Path
root = Path(os.environ['CSE_BUILD_WORKSPACE'])
spec = importlib.util.spec_from_file_location('workspace_build', root / 'scripts/workspace-build.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
directory = root / '.cse-build-recovery/current'
directory.mkdir(parents=True)
record = {'spack': os.environ['CSE_TEST_PINNED_SPACK'], 'commands': []}
helper._validate_concrete_roots(record, directory, root / 'environments/cce/mpi', helper._recovery())
assert record['commands'][0]['session_checked']
print('LOCKED_MPI_ROOTS_VALIDATED')
''')
    environment["PYTHONPATH"] = str(root / "scripts") + (os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else "")
    before = (selected / "spack.lock").read_bytes()
    result = subprocess.run([str(spack), "python", "-m", "workspace_output_tracker", "python", str(runner)],
                            env=environment, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "LOCKED_MPI_ROOTS_VALIDATED" in result.stdout
    assert (selected / "spack.lock").read_bytes() == before


def test_logged_tracked_spack_child_skips_interactive_terminal_input(pinned_runtime):
    import pty

    root, selected, spack, environment, _ = pinned_runtime
    runner = root / 'terminal.py'
    runner.write_text('''import importlib.util, json, os, sys
from pathlib import Path
root = Path(os.environ['CSE_BUILD_WORKSPACE'])
spec = importlib.util.spec_from_file_location('workspace_build', root / 'scripts/workspace-build.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
assert sys.stdin.isatty(), 'fixture must supply terminal input to the parent'
directory = root / '.cse-build-recovery/terminal'
directory.mkdir(parents=True)
record = {'spack': os.environ['CSE_TEST_PINNED_SPACK'], 'commands': []}
code = ('import json,os,sys; from spack.new_installer import TerminalState; '
        'print(json.dumps({"interactive":TerminalState.stdin_is_interactive(),'
        '"eof":sys.stdin.read() == "","separate_session":os.getsid(0) == os.getpid()}))')
output = helper._recovery().command(record, directory,
    ['-e', str(root / 'environments/cce/mpi'), 'python', '-c', code], 'resume-terminal', capture=True)
reported = json.loads(next(line for line in output.splitlines() if line.startswith('{')))
assert reported == {'interactive': False, 'eof': True, 'separate_session': True}, reported
assert record['commands'][0]['session_checked']
print('TRACKED_SPACK_INPUT_ISOLATED')
''')
    environment['PYTHONPATH'] = str(root / 'scripts') + (
        os.pathsep + environment['PYTHONPATH'] if environment.get('PYTHONPATH') else '')
    before = (selected / 'spack.lock').read_bytes()
    master, slave = pty.openpty()
    try:
        result = subprocess.run([str(spack), 'python', '-m', 'workspace_output_tracker',
                                 'python', str(runner)], stdin=slave, env=environment,
                                capture_output=True, text=True, timeout=30)
    finally:
        os.close(master)
        os.close(slave)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'TRACKED_SPACK_INPUT_ISOLATED' in result.stdout
    assert (selected / 'spack.lock').read_bytes() == before


def test_logged_tracked_spack_keeps_dashboard_and_job_adjustment(pinned_runtime):
    from test_overlay_recovery import run_with_terminal

    root, selected, spack, environment, _ = pinned_runtime
    probe = root / 'dashboard.py'
    probe.write_text('''import json, os, selectors, sys
from spack.new_installer import BuildStatus, JobServer, TerminalState
assert sys.stdin.isatty() and sys.stdout.isatty()
assert os.tcgetpgrp(0) == os.getpgrp()
selector = selectors.DefaultSelector()
status = BuildStatus(0)
jobs = JobServer(2)
terminal = TerminalState(selector, status)
try:
    terminal.setup()
    reader = terminal.create_stdin_reader()
    print('JOB_SERVER_READY', flush=True)
    assert any(key.data == 'stdin' for key, events in selector.select(10))
    assert reader.read() == '+'
    jobs.increase_parallelism()
    status.set_jobs(jobs.num_jobs, jobs.target_jobs)
    status.update(finalize=True)
    print('TRACKED_SPACK_DASHBOARD_OK', flush=True)
    assert jobs.num_jobs == jobs.target_jobs == 3
finally:
    terminal.teardown_input()
    jobs.close()
    selector.close()
''')
    runner = root / 'dashboard-runner.py'
    runner.write_text('''import importlib.util, os
from pathlib import Path
root = Path(os.environ['CSE_BUILD_WORKSPACE'])
spec = importlib.util.spec_from_file_location('workspace_build', root / 'scripts/workspace-build.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
directory = root / '.cse-build-recovery/dashboard'
directory.mkdir(parents=True)
record = {'spack': os.environ['CSE_TEST_PINNED_SPACK'], 'commands': []}
helper._recovery().command(record, directory,
    ['-e', str(root / 'environments/cce/mpi'), 'python', str(root / 'dashboard.py')], 'resume')
assert record['commands'][0]['session_checked']
''')
    environment['PYTHONPATH'] = str(root / 'scripts') + (
        os.pathsep + environment['PYTHONPATH'] if environment.get('PYTHONPATH') else '')
    before = (selected / 'spack.lock').read_bytes()
    result, output, sent = run_with_terminal(
        [str(spack), 'python', '-m', 'workspace_output_tracker', 'python', str(runner)], environment)
    assert result == 0, output
    assert sent and 'TRACKED_SPACK_DASHBOARD_OK' in output
    log = (root / '.cse-build-recovery/dashboard/logs/0000-resume.log').read_text()
    assert 'TRACKED_SPACK_DASHBOARD_OK' in log
    assert (selected / 'spack.lock').read_bytes() == before


def test_handoff_allows_real_spack_provenance_copy_without_foreign_chmod(pinned_runtime):
    root, selected, spack, environment, _ = pinned_runtime
    runner = root / 'handoff.py'
    runner.write_text('''import importlib.util, os
from pathlib import Path
from types import SimpleNamespace
import spack.llnl.util.filesystem as fs
root = Path(os.environ['CSE_BUILD_WORKSPACE'])
source = root / 'package-repos/spack_repo/cse_trials/packages/tiny/package.py'
snapshot = root / 'environments/cce/mpi/.spack-env/repos'
recipe = snapshot / 'cse_trials/packages/tiny/package.py'
recipe.parent.mkdir(parents=True)
recipe.write_bytes(source.read_bytes())
directories = [path for path in recipe.parents if path == snapshot or snapshot in path.parents]
for path in directories:
    path.chmod(0o2770)
old_inode = recipe.stat().st_ino
foreign_inodes = {old_inode} | {path.stat().st_ino for path in directories}
original_stat, original_chmod = Path.lstat, os.chmod
attributes = ('st_mode', 'st_uid', 'st_gid', 'st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
def foreign(path):
    info = original_stat(path)
    if info.st_ino in foreign_inodes:
        return SimpleNamespace(**{name: os.geteuid() + 1 if name == 'st_uid' else getattr(info, name)
                                  for name in attributes})
    return info
def owner_chmod(path, *args, **kwargs):
    if os.stat(path).st_ino in foreign_inodes:
        raise PermissionError('simulated foreign-owner chmod denial')
    return original_chmod(path, *args, **kwargs)
Path.lstat, os.chmod = foreign, owner_chmod
try:
    fs.install(str(source), str(recipe.parent))
except PermissionError as error:
    assert 'foreign-owner chmod denial' in str(error)
else:
    raise AssertionError('real Spack copy did not attempt its foreign-file chmod')
spec = importlib.util.spec_from_file_location('workspace_build', root / 'scripts/workspace-build.py')
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
directory = root / '.cse-build-recovery/handoff'
directory.mkdir(parents=True)
record = {}
helper._share_snapshot_files(root / 'environments/cce/mpi',
                            helper._check_snapshot_ownership(root / 'environments/cce/mpi'),
                            directory, record, helper._recovery())
assert recipe.stat().st_ino != old_inode
fs.install(str(source), str(recipe.parent))
assert recipe.read_bytes() == source.read_bytes()
assert Path(record['snapshot_handoff'][0]['backup']).read_bytes() == source.read_bytes()
print('REAL_SPACK_PROVENANCE_HANDOFF_OK')
''')
    environment['PYTHONPATH'] = str(root / 'scripts') + (os.pathsep + environment['PYTHONPATH'] if environment.get('PYTHONPATH') else '')
    before = (selected / 'spack.lock').read_bytes()
    result = subprocess.run([str(spack), 'python', '-m', 'workspace_output_tracker', 'python', str(runner)],
                            env=environment, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'REAL_SPACK_PROVENANCE_HANDOFF_OK' in result.stdout
    assert (selected / 'spack.lock').read_bytes() == before
