"""Real launcher regressions: preflight must not hand off historical output."""
import os
import stat
import subprocess
from pathlib import Path
import pytest

from test_startup_refresh_cli import make_workspace, runtime_fixture


def test_rejected_install_does_not_repair_historical_recovery(tmp_path, request):
    values, environment = runtime_fixture(tmp_path, request)
    workspace, _, _, _ = make_workspace(tmp_path, values)
    history = workspace / '.cse-build-recovery/years-old/snapshot/private.log'
    history.parent.mkdir(parents=True)
    history.write_text('unrelated recovery snapshot')
    history.chmod(0o600)
    (workspace / 'env/prepare-module-state.sh').write_text(
        'cse_prepare_module_state() { printf "rejected before Spack\\n" >&2; return 1; }\n')
    result = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'install'],
                            env=environment, capture_output=True, text=True, timeout=20)
    assert result.returncode != 0
    assert 'rejected before Spack' in result.stderr
    assert stat.S_IMODE(history.stat().st_mode) == 0o600, result.stdout + result.stderr


def test_written_outputs_are_shared_without_visiting_history(tmp_path, monkeypatch):
    import importlib.util
    import grp
    from test_toolchain_templates import TEMPLATE_ROOT
    tracker_path = TEMPLATE_ROOT / 'scripts/workspace-output-tracker.py'
    spec = importlib.util.spec_from_file_location('output_tracker', tracker_path)
    tracker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tracker)
    workspace = tmp_path / 'workspace'
    source = tmp_path / 'source-cache'
    store = workspace / 'store'
    for key, value in {'CSE_BUILD_WORKSPACE': workspace,
                       'CSE_SHARED_SOURCE_CACHE_ROOT': source,
                       'CSE_INSTALL_TREE_ROOT': store}.items():
        monkeypatch.setenv(key, str(value))
    receipt = tmp_path / 'receipt'
    receipt.write_text('')
    history = workspace / '.cse-build-recovery/years-old/log'
    history.parent.mkdir(parents=True)
    history.write_text('old')
    history.chmod(0o600)
    with tracker.tracking(str(receipt)):
        record = workspace / '.cse-build-recovery/current'
        record.mkdir()
        (record / 'log').write_text('new')
        (record / 'log').chmod(0o600)
        source.mkdir()
        temporary = source / '.new.tmp'
        temporary.write_bytes(b'archive')
        os.replace(temporary, source / 'new.tar')
        (source / 'new.tar').chmod(0o600)
        store.mkdir()
        (store / 'installed').write_text('private installed prefix')
        (store / 'installed').chmod(0o600)
    def no_walk(*args, **kwargs):
        raise AssertionError('receipt-based repair walked a directory')
    spec = importlib.util.spec_from_file_location('permissions', TEMPLATE_ROOT / 'scripts/workspace-permissions.py')
    permissions = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(permissions)
    monkeypatch.setattr(permissions.os, 'scandir', no_walk)
    entries, trees = permissions.receipt_paths([receipt])
    assert trees == []
    result = permissions.maintain([], [], [str(store)], grp.getgrgid(os.getgid()).gr_name,
                                  'repair', 1, entries=entries)
    assert result['failures'] == 0
    assert result['visited'] < 12
    assert stat.S_IMODE((record / 'log').stat().st_mode) == 0o660
    assert stat.S_IMODE((source / 'new.tar').stat().st_mode) == 0o660
    assert stat.S_IMODE(history.stat().st_mode) == 0o600
    assert stat.S_IMODE((store / 'installed').stat().st_mode) == 0o600


def test_tracker_retains_only_partial_outputs_on_failure_and_moves_complete_recipe(tmp_path, monkeypatch):
    import importlib.util
    import grp
    import pytest
    from test_toolchain_templates import TEMPLATE_ROOT
    spec = importlib.util.spec_from_file_location('output_tracker', TEMPLATE_ROOT / 'scripts/workspace-output-tracker.py')
    tracker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tracker)
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    monkeypatch.setenv('CSE_BUILD_WORKSPACE', str(workspace))
    receipt = tmp_path / 'receipt'
    receipt.write_text('')
    old_recipe = workspace / 'package-repos/old-package'
    old_recipe.mkdir(parents=True)
    (old_recipe / 'patch').write_text('support file')
    (old_recipe / 'patch').chmod(0o600)
    moved = workspace / '.cse-overlay/new/original/package'
    with pytest.raises(RuntimeError, match='interrupted'):
        with tracker.tracking(str(receipt)):
            moved.parent.mkdir(parents=True)
            os.replace(old_recipe, moved)
            (moved.parent / 'failure.log').write_text('partial failure')
            raise RuntimeError('interrupted')
    result = subprocess.run([os.sys.executable, str(TEMPLATE_ROOT / 'scripts/workspace-permissions.py'),
                             '--mode', 'repair', '--group', grp.getgrgid(os.getgid()).gr_name,
                             '--jobs', '1', '--receipt', str(receipt), '--allowed-root', str(workspace)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert stat.S_IMODE((moved / 'patch').stat().st_mode) == 0o660
    assert stat.S_IMODE((moved.parent / 'failure.log').stat().st_mode) == 0o660


def test_empty_receipt_produces_no_repair_visit(tmp_path, monkeypatch):
    import importlib.util
    from test_toolchain_templates import TEMPLATE_ROOT
    spec = importlib.util.spec_from_file_location('output_tracker', TEMPLATE_ROOT / 'scripts/workspace-output-tracker.py')
    tracker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tracker)
    monkeypatch.setenv('CSE_BUILD_WORKSPACE', str(tmp_path / 'workspace'))
    receipt = tmp_path / 'receipt'
    receipt.write_text('')
    with tracker.tracking(str(receipt)):
        pass
    assert receipt.read_bytes() == b''


def tracked_action_fixture(tmp_path, request):
    values, environment = runtime_fixture(tmp_path, request)
    workspace, _, _, _ = make_workspace(tmp_path, values)
    (workspace / 'scripts/verify-lockfiles.py').write_text(
        'def workspace_input_errors():\n    return []\n')
    for manifest in (workspace / 'environments').glob('*/*/spack.yaml'):
        manifest.with_suffix('.lock').write_text('{}')
    modules = tmp_path / 'stub-modules/spack'
    modules.mkdir(parents=True)
    (modules / '__init__.py').write_text('')
    (modules / 'main.py').write_text('''import os
from pathlib import Path
def main(args):
    if 'fetch' in args:
        path = Path(os.environ['CSE_SHARED_SOURCE_CACHE_ROOT']) / 'new/archive'
    elif 'module' in args:
        path = Path(os.environ['CSE_MODULES_ROOT']) / 'cce/serial/new/module'
    else:
        path = Path(os.environ['CSE_VIEWS_ROOT']) / 'cce/serial/new/output'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('generated by this operation')
    path.chmod(0o600)
    return int(os.environ.get('CSE_FAKE_ACTION_STATUS', '0'))
''')
    environment['PYTHONPATH'] = str(modules.parent)
    history = workspace / '.cse-build-recovery/old/snapshot/log'
    history.parent.mkdir(parents=True)
    history.write_text('old snapshot')
    history.chmod(0o600)
    cache = Path(values['paths']['source_cache']) / 'old/archive'
    cache.parent.mkdir(parents=True)
    cache.write_text('old unrelated cache')
    cache.chmod(0o600)
    return workspace, values, environment, history, cache


def test_launcher_success_and_partial_failure_share_only_written_cache(tmp_path, request):
    workspace, values, environment, history, old_cache = tracked_action_fixture(tmp_path, request)
    for exit_code in (0, 7):
        result = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'fetch',
                                 '--environment', values['platform']['compiler']['name'] + '/serial'],
                                env=dict(environment, CSE_FAKE_ACTION_STATUS=str(exit_code)),
                                capture_output=True, text=True, timeout=20)
        assert result.returncode == exit_code, result.stdout + result.stderr
        assert stat.S_IMODE((Path(values['paths']['source_cache']) / 'new/archive').stat().st_mode) == 0o660
        assert stat.S_IMODE(history.stat().st_mode) == 0o600
        assert stat.S_IMODE(old_cache.stat().st_mode) == 0o600
    verified = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'verify'],
                              env=environment, capture_output=True, text=True, timeout=20)
    assert verified.returncode != 0
    assert 'restricted group contract' in verified.stderr
    assert stat.S_IMODE(history.stat().st_mode) == 0o600
    assert stat.S_IMODE(old_cache.stat().st_mode) == 0o600
    full = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'permissions'],
                          env=environment, capture_output=True, text=True, timeout=20)
    assert full.returncode == 0, full.stdout + full.stderr
    assert stat.S_IMODE(history.stat().st_mode) == 0o660
    assert stat.S_IMODE(old_cache.stat().st_mode) == 0o660
    verified = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'verify'],
                              env=environment, capture_output=True, text=True, timeout=20)
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_read_only_and_rejected_commands_never_walk_history(tmp_path, request):
    workspace, values, environment, history, _ = tracked_action_fixture(tmp_path, request)
    helper = workspace / 'scripts/workspace-permissions.py'
    implementation = workspace / 'scripts/permission-implementation.py'
    helper.rename(implementation)
    helper.write_text('''import os, runpy
from pathlib import Path
original = os.scandir
def bounded(path):
    path = Path(path)
    history = Path(os.environ['CSE_BUILD_WORKSPACE']) / '.cse-build-recovery'
    if path == history or history in path.parents:
        raise RuntimeError('historical permission walk attempted')
    return original(path)
os.scandir = bounded
runpy.run_path(str(Path(__file__).with_name('permission-implementation.py')), run_name='__main__')
''')
    for arguments, expected in ((['status'], 0), (['overlay', 'status'], 0),
                                (['concretize', '--environment', 'cse-probe/nonexistent'], 2)):
        result = subprocess.run(['bash', str(workspace / 'cse-build'), 'login'] + arguments,
                                env=environment, capture_output=True, text=True, timeout=20)
        assert result.returncode == expected, result.stdout + result.stderr
        assert 'historical permission walk attempted' not in result.stderr
    # Prove the sentinel catches the retained complete release check.
    full = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'verify'],
                          env=environment, capture_output=True, text=True, timeout=20)
    assert full.returncode != 0
    assert 'historical permission walk attempted' in full.stderr
    assert stat.S_IMODE(history.stat().st_mode) == 0o600


def test_launcher_reconcile_shares_selected_live_edits_not_old_recipes(tmp_path, request):
    workspace, values, environment, history, old_cache = tracked_action_fixture(tmp_path, request)
    packages = workspace / 'package-repos/spack_repo/cse_trials/packages'
    recipe = packages / 'hdf5/package.py'
    recipe.write_text(recipe.read_text() + '\n# reviewed live correction\n')
    recipe.chmod(0o600)
    unrelated = packages / 'cce/package.py'
    unrelated.chmod(0o600)
    result = subprocess.run(['bash', str(workspace / 'cse-build'), 'login', 'overlay',
                             'reconcile', '--package', 'hdf5'],
                            env=environment, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    assert stat.S_IMODE(recipe.stat().st_mode) == 0o660
    assert stat.S_IMODE(unrelated.stat().st_mode) == 0o600
    assert stat.S_IMODE(history.stat().st_mode) == 0o600
    assert stat.S_IMODE(old_cache.stat().st_mode) == 0o600


@pytest.mark.parametrize("entry_point", ["script", "module"])
def test_multiprocessing_build_workers_record_source_outputs(tmp_path, entry_point):
    import json
    import sys
    from test_toolchain_templates import TEMPLATE_ROOT
    worker = tmp_path / 'output_worker.py'
    worker.write_text('''from pathlib import Path
def write(path):
    Path(path).write_text('worker source archive')
''')
    script = tmp_path / 'workers.py'
    script.write_text('''import multiprocessing as mp
from pathlib import Path
import os, sys
sys.path.insert(0, str(Path(__file__).parent))
import output_worker
if __name__ == '__main__':
    for method in mp.get_all_start_methods():
        p=mp.get_context(method).Process(target=output_worker.write,
                                        args=(str(Path(os.environ['CSE_BUILD_WORKSPACE']) / method),))
        p.start()
        p.join(15)
        assert p.exitcode == 0, (method, p.exitcode)
''')
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    receipt = tmp_path / 'receipt'
    receipt.write_text('')
    entry = ([str(TEMPLATE_ROOT / 'scripts/workspace-output-tracker.py')] if entry_point == 'script'
             else ['-m', 'workspace_output_tracker'])
    result = subprocess.run([sys.executable] + entry + ['python', str(script)],
                            env=dict(os.environ, CSE_BUILD_WORKSPACE=str(workspace),
                                     CSE_OUTPUT_RECEIPT=str(receipt), PYTHONDONTWRITEBYTECODE='1',
                                     PYTHONPATH=str(TEMPLATE_ROOT / 'scripts') +
                                     (os.pathsep + os.environ['PYTHONPATH'] if os.environ.get('PYTHONPATH') else '')),
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    entries = set()
    for line in receipt.read_text().splitlines():
        entries.update(json.loads(line)['entries'])
    for output in workspace.iterdir():
        assert str(output) in entries, (output, entries)


def test_receipt_cannot_repair_outside_outputs_or_scan_shared_root(tmp_path):
    import json
    import grp
    import sys
    from test_toolchain_templates import TEMPLATE_ROOT
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    outside = tmp_path / 'outside'
    outside.write_text('outside output roots')
    outside.chmod(0o600)
    old = workspace / 'old-snapshot'
    old.write_text('unrelated snapshot')
    old.chmod(0o600)
    receipt = tmp_path / 'receipt'
    for document in ({'entries': [str(outside)], 'trees': []},
                     {'entries': [], 'trees': [str(workspace)]}):
        receipt.write_text(json.dumps(document) + '\n')
        result = subprocess.run([sys.executable, str(TEMPLATE_ROOT / 'scripts/workspace-permissions.py'),
                                 '--mode', 'repair', '--group', grp.getgrgid(os.getgid()).gr_name,
                                 '--receipt', str(receipt), '--allowed-root', str(workspace)],
                                capture_output=True, text=True)
        assert result.returncode != 0
        assert stat.S_IMODE(outside.stat().st_mode) == 0o600
        assert stat.S_IMODE(old.stat().st_mode) == 0o600
