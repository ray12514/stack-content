"""Exercise the user command contract with synthetic modules, never a site compiler."""
import fcntl
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess

import pytest

from test_trial_contexts import PILOT, launcher, prepare

MODEL = runpy.run_path(str(PILOT / "scripts/mock-cse-modules.py"))
API = runpy.run_path(str(PILOT / "scripts/refresh-cray-selector.py"))
put = MODEL["put"]
render = MODEL["render"]


def setup_surface(out, site, side, pe=False):
    v = MODEL["settings"](site, out)
    root = out / "modules"
    compiler, mpi = v[side]["compiler"], v[side]["mpi"]
    if pe:
        compiler["modules"].insert(0, "PrgEnv-cray")
        mpi["modules"].insert(0, "PrgEnv-cray")
        put(root / "entrances/PrgEnv-cray", "#%Module1.0\n")
        compiler["commands"] = MODEL["ACTIVATION"]["compiler_activation_commands"]("cce", compiler["modules"])
    family = root / compiler["name"]
    entry = "cse/" + compiler["public_name"]
    if compiler["source"] == "build":
        put(family / "compiler/cse/gcc/12.5.0", "#%Module1.0\n")
    if mpi["source"] == "build":
        put(family / "mpi-openmpi-provider/cse/openmpi/4.1.8", "#%Module1.0\n")
    put(root / "entrances" / entry,
        render("modulefiles/cse/{{ values." + side + ".compiler.public_name }}.j2", v))
    for lane in ("MPI", "Serial"):
        put(family / "lanes" / lane,
            render("modulefiles/{{ values." + side + ".compiler.name }}/lanes/" + lane + ".j2", v))
    return entry


def load(out, entry, lane, before=""):
    harness = (PILOT / "scripts/mock-load.tcl").read_text().split("lassign $argv entrances entry")[0]
    program = out / "consumer.tcl"
    program.write_text(harness + "\nmodule load [lindex $argv 1]\n" + before + """
module load [lindex $argv 2]
foreach key {CSE_CC CSE_CXX CSE_FC CSE_MPICC CSE_MPICXX CSE_MPIFC MPICH_CC MPICH_CXX MPICH_FC CC CXX FC} {
    if {[info exists env($key)]} {puts "$key=$env($key)"}
}
puts "loaded=$loaded"
""")
    return subprocess.run([shutil.which("tclsh"), program, out / "modules/entrances", entry, lane],
                          env=dict(CC="keep-c", CXX="keep-cxx", FC="keep-fc"), capture_output=True, text=True)


@pytest.mark.skipif(not shutil.which("tclsh"), reason="Tcl required")
@pytest.mark.parametrize("site", MODEL["SITES"])
@pytest.mark.parametrize("side", ["shared", "platform"])
@pytest.mark.parametrize("lane", ["Serial", "MPI"])
def test_same_command_on_each_surface(tmp_path, site, side, lane):
    entry = setup_surface(tmp_path, site, side)
    result = load(tmp_path, entry, lane)
    assert result.returncode == 0, result.stderr
    env = dict(line.split("=", 1) for line in result.stdout.splitlines())
    assert [env[key] for key in ("CC", "CXX", "FC")] == ["keep-c", "keep-cxx", "keep-fc"]
    expected = {"gcc": ["gcc", "g++", "gfortran"], "cce": ["craycc", "crayCC", "crayftn"],
                "aocc": ["clang", "clang++", "flang"], "intel-oneapi-compilers": ["icx", "icpx", "ifx"]}
    family = "gcc" if side == "shared" else MODEL["SITES"][site][0]
    drivers = expected[family]
    assert [env[k] for k in ("CSE_CC", "CSE_CXX", "CSE_FC")] == drivers
    if lane == "MPI":
        drivers = ["mpicc", "mpicxx", "mpifort"]
        if family == "cce":
            drivers = ["cc", "CC", "ftn"]
            assert env["loaded"].split().count("cray-mpich/" + MODEL["SITES"][site][3]) == 1
        elif family == "gcc" and site in ("fran", "blueback"):
            assert [env[k] for k in ("MPICH_CC", "MPICH_CXX", "MPICH_FC")] == expected["gcc"]
            assert "cray-mpich/" not in env["loaded"]
            assert all(Path(env[k]).parent == tmp_path / "mock-mpich/bin"
                       for k in ("CSE_MPICC", "CSE_MPICXX", "CSE_MPIFC"))
    else:
        assert "CSE_MPICC" not in env and "cray-mpich/" not in env["loaded"]
    for i, language in enumerate(("CC", "CXX", "FC")):
        key = "CSE_" + ("MPI" if lane == "MPI" else "") + language
        assert Path(env[key]).name == drivers[i]
        bindir = tmp_path / language
        path = bindir / env[key]
        assert path.is_relative_to(tmp_path)
        put(path, '#!/bin/sh\nprintf "%s\\n" "$0" "$@"\n')
        path.chmod(0o700)
        result = subprocess.run(["/bin/sh", "-c", '"$' + key + '" -c "example file"'],
                                env=dict(env, PATH=str(bindir)), text=True, capture_output=True, check=True)
        assert result.stdout.splitlines() == [str(path), "-c", "example file"]


@pytest.mark.skipif(not shutil.which("tclsh"), reason="Tcl required")
def test_native_prgenv_and_provider_checks(tmp_path):
    entry = setup_surface(tmp_path, "fran", "platform", pe=True)
    for before in ("", "rename depends-on {}", "module load cray-mpich/9.0.1"):
        result = load(tmp_path, entry, "MPI", before)
        assert result.returncode == 0, result.stderr
        assert "CSE_CC=cc\n" in result.stdout
        assert result.stdout.count("cray-mpich/9.0.1") == 1
    result = load(tmp_path, entry, "MPI", "lappend loaded cray-mpich/8.0.0")
    assert result.returncode and "different Cray MPICH" in result.stderr
    (tmp_path / "modules/entrances/cray-mpich/9.0.1").unlink()
    result = load(tmp_path, entry, "MPI")
    assert result.returncode and "unresolved module cray-mpich/9.0.1" in result.stderr


@pytest.mark.parametrize("site", ["blueback", "fran"])
def test_refresh_existing_selector(tmp_path, site):
    ws, evidence, script = prepare(tmp_path, site)
    script.write_text(launcher())
    setup_surface(tmp_path, site, "platform")
    current = (tmp_path / "modules/cce/lanes/MPI").read_text()
    old = re.sub(r"# CSE native MPI dependency v1.*?# End CSE native MPI dependency\n", "", current, flags=re.S)
    assert old != current
    selector = ws / API["SELECTOR"]
    put(selector, old)
    lock = ws / "environments/cce/mpi-cray-mpich/spack.lock"
    spec = dict(name="cray-mpich", version="0.0.0", external={"path": "/mock"})
    lock.write_text(json.dumps(dict(concrete_specs=dict(key=spec))))
    with pytest.raises(ValueError, match="exact Cray MPICH"):
        API["refresh"](ws, True)
    spec["version"] = MODEL["SITES"][site][3]
    lock.write_text(json.dumps(dict(concrete_specs=dict(key=spec))))
    locks = {p: p.read_bytes() for p in ws.glob("environments/*/*/spack.lock")}
    with (ws / ".cse-maintenance.lock").open("w") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        with pytest.raises(API["CONTROL"]["RefreshError"], match="operation is active"):
            API["refresh"](ws, True)
    API["refresh"](ws, False)
    assert selector.read_text() == old
    API["refresh"](ws, True)
    API["refresh"](ws, True)
    assert selector.read_text() == current
    record, = (ws / ".cse-control-refresh").glob("*/record.json")
    assert all(p.read_bytes() == content for p, content in locks.items())
    API["CONTROL"]["restore_control_files"](workspace=ws, record_path=record)
    assert selector.read_text() == old
