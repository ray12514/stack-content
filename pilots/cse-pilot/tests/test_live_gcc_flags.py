"""Exercise the published Linux probe with a synthetic procfs and Spack stage."""
import json
import subprocess
import sys
from pathlib import Path

PILOT = Path(__file__).resolve().parents[1]
DOC = (PILOT / "TRIAL-002-HANDOFF.md").read_text()
BLOCK = DOC.split("## Check live GCC flags\n", 1)[1].split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
HASH = "abcde234" * 4
C = ["-fstack-protector-strong", "-D_FORTIFY_SOURCE=2"]


def workspace(root):
    lock = root / "environments/gcc/core/spack.lock"
    lock.parent.mkdir(parents=True)
    node = {"name": "gcc", "version": "12.5.0",
            "parameters": {"bootstrap": True, "cflags": C, "cxxflags": C,
                           "ldflags": ["-Wl,-z,relro", "-Wl,-z,now"]}}
    lock.write_text(json.dumps({"roots": [{"group": "compiler", "hash": HASH}],
                                "concrete_specs": {HASH: node, "seed": {"name": "gcc", "external": True}}}))
    (root / "proc/self").mkdir(parents=True)
    (root / "proc/self/cmdline").touch()
    stage = root / ("spack-stage-gcc-12.5.0-" + HASH)
    stage.mkdir()
    return stage


def process(root, pid, stage, tool, *args):
    p = root / "proc" / str(pid)
    p.mkdir()
    (p / "cwd").symlink_to(stage / "spack-src" / "build")
    (p / "comm").write_text(tool + "\n")
    (p / "cmdline").write_bytes(("\0".join((tool, *args, "PRIVATE_ARGUMENT", ""))).encode())


def probe(root):
    code = BLOCK.replace('Path("/proc")', 'Path.cwd() / "proc"').replace("time.sleep(1)", "pass")
    result = subprocess.run([sys.executable, "-I", "-B", "-c", code], cwd=root,
                            capture_output=True, text=True, check=True)
    assert "PRIVATE" not in result.stdout + result.stderr
    return result.stdout


def test_live_flags(tmp_path):
    stage = workspace(tmp_path)
    process(tmp_path, 1, stage, "cc1plus", C[0], "-D", "_FORTIFY_SOURCE=2")
    process(tmp_path, 2, stage, "ld", "-z", "relro", "-znow")
    process(tmp_path, 3, stage, "ld", "-r")
    process(tmp_path, 4, stage, "cc1", *C, "-U_FORTIFY_SOURCE", "-O0")
    process(tmp_path, 5, stage, "cc1", "-Wall")
    (stage / "spack-build-02-build-out.txt").write_text(
        "PRIVATE -fstack-protector-strong\nwarning: PRIVATE _FORTIFY_SOURCE requires compiling with optimization\n")
    out = probe(tmp_path)
    assert "LOCK cflags requested" in out and "bootstrap=True" in out
    assert "LIVE cc1plus stack fortify2 processes 1" in out
    assert "LIVE ld relro now processes 1" in out
    assert "LIVE ld partial/static" in out
    assert "LIVE cc1 stack fortify2 review-override review-O0" in out
    assert "LIVE cc1 - - processes 1" in out
    assert "diagnostics in last 2 MiB: 1" in out


def test_unrelated_process_is_not_evidence(tmp_path):
    workspace(tmp_path)
    process(tmp_path, 6, tmp_path / "spack-stage-gcc-12.5.0-other", "cc1plus", *C)
    out = probe(tmp_path)
    assert "Inconclusive" in out and "LIVE cc1plus" not in out
