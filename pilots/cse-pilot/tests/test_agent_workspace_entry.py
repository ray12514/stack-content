"""Native group selection must preserve module functions and literal argv."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from test_toolchain_templates import render_text


@pytest.fixture
def entry(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace with ' quote"
    workspace.mkdir()
    for name in ("cse-build", "BUILD-AGENT.md"):
        (workspace / name).write_text("fixture\n")
    path = workspace / "entry.py"
    path.write_text(render_text("cse-agent-workspace.j2", values={
        "permissions": {"group": "fixture-build"}, "workspace": {"role": "build"}}))
    ast.parse(path.read_text(), feature_version=(3, 6))
    spec = importlib.util.spec_from_file_location("cse_agent_entry", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for key in ("SPACK_ENV", "WS_LAYOUT", "WS_CONTAINER"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("WORKDIR", str(tmp_path))
    group_id = os.getgid()
    monkeypatch.setattr(module.grp, "getgrnam", lambda name: SimpleNamespace(gr_gid=group_id))
    monkeypatch.setattr(module.os, "getgroups", lambda: [group_id])
    monkeypatch.chdir(workspace)
    return module, workspace, group_id


@pytest.mark.parametrize("arguments", [[], ["--", "./cse-build", "login", "shell", "literal ; $(value)"]])
def test_group_entry_restores_functions_and_keeps_snapshot_private(entry, tmp_path, monkeypatch, arguments):
    module, workspace, group_id = entry
    monkeypatch.setattr(module.os, "getgid", lambda: group_id + 1000)
    tools = tmp_path / "native tools"
    tools.mkdir()
    ws = tools / "ws"
    ws.write_text("#!" + sys.executable + "\n" + '''import json, os, subprocess, sys
from pathlib import Path
module = subprocess.check_output(['bash', '--noprofile', '--norc', '-c', 'module load fixture'], text=True)
Path(os.environ['ENTRY_RESULT']).write_text(json.dumps({'argv': sys.argv[1:], 'module': module,
    'sentinel': os.environ.get('ENTRY_SENTINEL'), 'cwd': os.getcwd()}))
''')
    sg = tools / "sg"
    sg.write_text("#!" + sys.executable + "\n" + '''import json, os, shlex, stat, sys
from pathlib import Path
snapshot = Path(shlex.split(sys.argv[3])[-1])
Path(os.environ['ENTRY_SNAPSHOT']).write_text(json.dumps({'path': str(snapshot),
    'mode': stat.S_IMODE(snapshot.stat().st_mode), 'parent_mode': stat.S_IMODE(snapshot.parent.stat().st_mode),
    'argv': sys.argv[1:]}))
environment = {key: value for key, value in os.environ.items() if not key.startswith('BASH_FUNC_')}
os.execve('/bin/sh', ['sh', '-c', sys.argv[3]], environment)
''')
    for tool in (ws, sg):
        tool.chmod(0o700)
    result = tmp_path / "result.json"
    snapshot = tmp_path / "snapshot.json"
    monkeypatch.setenv("PATH", str(tools) + ":/usr/bin:/bin")
    monkeypatch.setenv("ENTRY_RESULT", str(result))
    monkeypatch.setenv("ENTRY_SNAPSHOT", str(snapshot))
    monkeypatch.setenv("ENTRY_SENTINEL", "private fixture value")
    monkeypatch.setenv("BASH_FUNC_module%%", "() { printf 'native-module-%s\\n' \"$1\"; }")
    monkeypatch.setattr(sys, "argv", [str(module.__file__)] + arguments)
    assert module.main() == 0
    observed = json.loads(result.read_text())
    expected = ["enter" if arguments else "session", "--project", str(workspace)]
    if arguments:
        expected += arguments
    assert observed == {"argv": expected, "module": "native-module-load\n",
                        "sentinel": "private fixture value", "cwd": str(workspace)}
    private = json.loads(snapshot.read_text())
    assert private["mode"] == 0o600 and private["parent_mode"] == 0o700
    assert not Path(private["path"]).exists()
    assert not Path(private["path"]).parent.exists()
    assert "private fixture value" not in " ".join(private["argv"])


@pytest.mark.parametrize("problem", ["not-member", "nested", "active-spack", "workdir"])
def test_entry_rejects_invalid_host_context_before_launch(entry, monkeypatch, capsys, problem):
    module, _, group_id = entry
    monkeypatch.setattr(sys, "argv", [str(module.__file__)])
    if problem == "not-member":
        monkeypatch.setattr(module.os, "getgid", lambda: group_id + 1000)
        monkeypatch.setattr(module.os, "getgroups", lambda: [])
    elif problem == "nested":
        monkeypatch.setenv("WS_LAYOUT", "thin-v1")
    elif problem == "active-spack":
        monkeypatch.setenv("SPACK_ENV", "/existing/environment")
    else:
        monkeypatch.setenv("WORKDIR", "relative")
    assert module.main() == 2
    assert "cse-agent-workspace:" in capsys.readouterr().err
