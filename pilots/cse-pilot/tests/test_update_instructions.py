"""Exercise interactive Git behavior in the copy-and-paste update blocks."""
import os
from pathlib import Path
import pty
import re
import shlex
import subprocess
import sys

import pytest

PILOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("guide", [
    *[f"systems/{system}/UPDATE.md" for system in ("blueback", "raider", "wheat", "fran")],
    "pilots/cse-pilot/SYSTEM-READINESS.md",
    "pilots/cse-pilot/CONTROL-REFRESH.md",
    "pilots/cse-pilot/templates/cse-build.j2",
])
def test_installed_prefix_checks_compile_as_spack_python_commands(guide):
    # Spack 1.2.2 passes -c to InteractiveConsole.runsource(), which compiles
    # one statement. Plain exec() in a mock would miss the operator's error.
    text = (PILOT.parents[1] / guide).read_text()
    checks = [expression for expression in re.findall(r"\bpython -c '([^']*)'", text, re.S)
              if "active_environment().all_specs()" in expression]
    assert checks, guide
    for expression in checks:
        compile(expression, guide, "single")


@pytest.mark.parametrize("guide", ["BLUEBACK-UPDATE.md", "STARTUP-PERMISSIONS.md"])
def test_update_git_does_not_open_configured_pager_or_leak_settings(tmp_path, guide):
    text = (PILOT / guide).read_text()
    helper = re.search(r"^  cse_update_git\(\) \{\n.*?^  \}", text, re.M | re.S).group()
    repo = tmp_path / "repository"
    repo.mkdir()
    for args in (("init", "-q"),
                 ("-c", "user.name=Ravon Venters", "-c", "user.email=ray12514@gmail.com",
                  "commit", "--allow-empty", "-qm", "Fixture")):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    marker = tmp_path / "pager-opened"
    pager = tmp_path / "pager"
    pager.write_text("#!" + sys.executable + "\nfrom pathlib import Path\nimport sys\n"
                     + "Path(" + repr(str(marker)) + ").write_text('opened')\n"
                     + "sys.stdin.read()\n")
    pager.chmod(0o700)
    environment = dict(os.environ, GIT_PAGER=str(pager), GIT_EDITOR="saved-editor",
                       GIT_TERMINAL_PROMPT="1")

    def terminal(command):
        master, slave = pty.openpty()
        try:
            return subprocess.run(["bash", "-c", command], env=environment,
                                  stdin=subprocess.DEVNULL, stdout=slave, stderr=slave,
                                  timeout=10).returncode
        finally:
            os.close(slave)
            os.close(master)

    log = "-C " + shlex.quote(str(repo)) + " log -1 --format='%h %s'"
    # The original command opens the configured pager only with a terminal;
    # ordinary capture_output tests miss this interaction.
    assert terminal("git " + log) == 0
    assert marker.exists()
    marker.unlink()
    script = helper + "\ncse_update_git " + log + "\n" + '''
test "$GIT_PAGER" = "$EXPECTED_PAGER" &&
test "$GIT_EDITOR" = saved-editor &&
test "$GIT_TERMINAL_PROMPT" = 1
'''
    environment["EXPECTED_PAGER"] = str(pager)
    assert terminal(script) == 0
    assert not marker.exists()
