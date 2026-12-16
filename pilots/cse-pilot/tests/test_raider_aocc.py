"""Raider AOCC recovery must preserve unrelated selections and fail on drift."""
from pathlib import Path
import runpy

import pytest

HERE = Path(__file__).resolve().parents[3] / "systems/raider"
R = runpy.run_path(str(HERE / "recover-aocc.py"))
setup_case = runpy.run_path(str(Path(__file__).with_name("test_raider_solve.py")))["setup_case"]


def test_retain_all_four_locks(tmp_path):
    receipt, ws, _ = setup_case(tmp_path)
    selected = R["retained"](receipt["baseline"])
    assert selected["modules"] == ["amd/aocc/4.1.0"]
    assert selected["version"] == "4.1.0"
    (ws / "environments/aocc/mpi-openmpi/spack.lock").write_text("{}")
    with pytest.raises(ValueError, match="Retained lock changed"):
        R["retained"](receipt["baseline"])


def test_aliases_and_mpi_are_scoped(tmp_path):
    original, _, _ = setup_case(tmp_path)
    selected = R["retained"](original["baseline"])
    other = dict(selected, version="5.0.0", prefix=str(tmp_path / "other"))
    compilers = [other] + [dict(selected, version=v) for v in sorted(R["ALIASES"])]
    mpi = [dict(compiler="gcc@12.2.1"), dict(compiler="aocc@4.1.6"),
           dict(compatibility=dict(compilers=["aocc@4.2.0"]))]
    profile = dict(compiler_providers=compilers, mpi_providers=mpi, node_types=dict(login={}))
    data, proof = R["reconcile"](profile, selected)
    assert data["compiler_providers"] == [other, selected]
    assert data["node_types"] == profile["node_types"]
    assert data["mpi_providers"] == mpi[:1]
    assert proof == dict(superseded_compilers=compilers[1:], excluded_site_mpi=mpi[1:])
    assert len(profile["compiler_providers"]) == len(profile["mpi_providers"]) == 3
    for rows in (compilers[:-1], compilers + [selected], compilers + [dict(selected, version="4.3.0")]):
        with pytest.raises(ValueError):
            R["reconcile"](dict(compiler_providers=rows), selected)


def test_product_banner_and_active_path(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    for name in R["NAMES"].values():
        exe = folder / name
        exe.write_text("#!/bin/sh\necho 'AMD clang version 16.0.3 (CLANG: AOCC_4.1.0-Build)'\n")
        exe.chmod(0o700)
    monkeypatch.setenv("PATH", str(folder))
    provider = dict(prefix=str(tmp_path))
    assert len(R["drivers"](provider)[0]) == 3
    for text in ("clang version 16.0.3", "AOCC_4.2.0", "AOCC_4.1.0 AOCC_4.2.0"):
        (folder / "clang").write_text("#!/bin/sh\necho '" + text + "'\n")
        with pytest.raises(ValueError, match="product banner"):
            R["drivers"](provider)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ValueError, match="differs"):
        R["drivers"](provider)
