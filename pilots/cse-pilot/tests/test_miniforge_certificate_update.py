"""Exercise the certificate update without running installed trial software."""

import ast
import importlib.util
import json
from pathlib import Path
import shutil
import stat

import pytest
import yaml


PILOT = Path(__file__).resolve().parents[1]
SCRIPTS = PILOT / "templates/scripts"
RECIPE = PILOT / "templates/package-repos/spack_repo/cse_trials/packages/miniforge3/package.py"
spec = importlib.util.spec_from_file_location("miniforge_update", str(SCRIPTS / "update-miniforge-roots.py"))
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.delenv("CSE_BUILD_WORKSPACE", raising=False)
    monkeypatch.delenv("CSE_MAINTENANCE_LOCK_FD", raising=False)
    root = tmp_path / "workspace"
    recipe = root / "package-repos/spack_repo/cse_trials/packages/miniforge3/package.py"
    recipe.parent.mkdir(parents=True)
    shutil.copyfile(RECIPE, recipe)
    repo = recipe.parent.parent.parent
    (repo / "repo.yaml").write_text("repo:\n  namespace: cse_trials\n  api: v2.0\n")
    config = root / "configs/common/repos.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("repos:\n  cse_trials: ../../package-repos/spack_repo/cse_trials\n")
    for name in ("gcc/core", "cce/core", "gcc/serial"):
        environment = root / "environments" / name
        environment.mkdir(parents=True)
        (environment / "spack.yaml").write_text(
            "spack:\n  definitions:\n    - core_independent:\n"
            "        - 'miniforge3@26.1.1-3+mamba target=x86_64'\n"
            "  specs:\n    - group: core-independent\n"
            "      specs:\n        - matrix: [[$core_independent], [target=x86_64]]\n"
            "    - python@3.12.13+ssl\n  view: false\n"
            "  # retain this historical comment: miniforge3@26.1.1-3\n"
        )
        (environment / "spack.lock").write_text(json.dumps({
            "_meta": {"lockfile-version": 6},
            "roots": [{"hash": "a" * 32}],
            "concrete_specs": {"a" * 32: {"name": "miniforge3", "version": "26.1.1-3"}},
        }))
    overlay = update.support()
    manifest = root / overlay.INVENTORY
    manifest.write_bytes(overlay.recovery.json_bytes(overlay.gate.snapshot(root / "package-repos")))
    return root


def inputs(root):
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*")
            if path.is_file() and path.name != ".cse-maintenance.lock"}


def test_preview_is_read_only_and_apply_changes_only_selected_root_with_backups(workspace):
    before = inputs(workspace)
    manifest = workspace / "environments/gcc/core/spack.yaml"
    manifest.chmod(0o660)
    update.update(workspace, "gcc/core")
    assert inputs(workspace) == before
    record = update.update(workspace, "gcc/core", apply=True)
    assert manifest.read_bytes() == before["environments/gcc/core/spack.yaml"].replace(
        b"'miniforge3@26.1.1-3+mamba", b"'miniforge3@26.9.4-1+mamba"
    )
    assert stat.S_IMODE(manifest.stat().st_mode) == 0o660
    assert (record / "spack.yaml.before").read_bytes() == before["environments/gcc/core/spack.yaml"]
    assert (record / "spack.lock.before").read_bytes() == before["environments/gcc/core/spack.lock"]
    for name, content in before.items():
        if name != "environments/gcc/core/spack.yaml":
            assert (workspace / name).read_bytes() == content
    receipt = json.loads((record / "record.json").read_text())
    assert receipt["status"] == "applied"
    assert receipt["lock_sha256"] == update.support().recovery.digest((record / "spack.lock.before").read_bytes())
    after = inputs(workspace)
    assert update.update(workspace, "gcc/core", apply=True) is None
    assert inputs(workspace) == after


def test_legacy_root_selects_overlay_and_preserves_other_specs(workspace):
    manifest = workspace / "environments/gcc/core/spack.yaml"
    manifest.write_text("spack:\n  specs:\n    - builtin.miniforge3@26.1.1-3+mamba\n    - python@3.8.20+ssl\n")
    update.update(workspace, "gcc/core", apply=True)
    assert yaml.safe_load(manifest.read_text())["spack"]["specs"] == [
        "miniforge3@26.9.4-1+mamba", "python@3.8.20+ssl"
    ]


def test_previous_certificate_refresh_updates_and_records_its_actual_version(workspace):
    manifest = workspace / "environments/gcc/core/spack.yaml"
    manifest.write_text("spack:\n  specs:\n    - miniforge3@26.7.2-1+mamba target=x86_64\n")
    record = update.update(workspace, "gcc/core", apply=True)
    assert yaml.safe_load(manifest.read_text())["spack"]["specs"] == [
        "miniforge3@26.9.4-1+mamba target=x86_64"
    ]
    receipt = json.loads((record / "record.json").read_text())
    assert receipt["old_versions"] == ["26.7.2-1"]
    assert receipt["new_version"] == "26.9.4-1"


@pytest.mark.parametrize("root", ["miniforge3", "miniforge3@26.7.2-0", "miniforge3@26.1.1-30"])
def test_unexpected_or_unpinned_versions_stop_without_writes(workspace, root):
    manifest = workspace / "environments/gcc/core/spack.yaml"
    manifest.write_text("spack:\n  specs:\n    - " + root + "\n")
    before = inputs(workspace)
    with pytest.raises(ValueError, match="exact supported"):
        update.update(workspace, "gcc/core", apply=True)
    assert inputs(workspace) == before


def test_unsupported_inline_layout_and_environment_without_miniforge_are_not_guessed(workspace):
    manifest = workspace / "environments/gcc/core/spack.yaml"
    for text, message in (("spack:\n  specs: [miniforge3@26.1.1-3]\n", "Unsupported"),
                          ("spack:\n  specs: [python@3.12.13]\n", "No explicit")):
        manifest.write_text(text)
        before = inputs(workspace)
        with pytest.raises(ValueError, match=message):
            update.update(workspace, "gcc/core", apply=True)
        assert inputs(workspace) == before


def test_missing_overlay_and_inventory_drift_block_root_update(workspace):
    recipe = workspace / "package-repos/spack_repo/cse_trials/packages/miniforge3/package.py"
    recipe.write_text(recipe.read_text() + "\n# unreviewed\n")
    before = inputs(workspace)
    with pytest.raises(ValueError, match="inventory failed"):
        update.update(workspace, "gcc/core", apply=True)
    assert inputs(workspace) == before


def test_symlinked_inputs_cannot_redirect_a_root_edit(workspace, tmp_path):
    lock = workspace / "environments/gcc/core/spack.lock"
    outside = tmp_path / "outside.lock"
    outside.write_bytes(lock.read_bytes())
    lock.unlink()
    lock.symlink_to(outside)
    with pytest.raises(ValueError, match="symlink"):
        update.update(workspace, "gcc/core", apply=True)


def test_failed_manifest_promotion_preserves_original_inputs(workspace, monkeypatch):
    before = inputs(workspace)
    def refuse(source, destination):
        raise OSError("simulated filesystem failure")
    monkeypatch.setattr(update.os, "replace", refuse)
    with pytest.raises(OSError, match="simulated"):
        update.update(workspace, "gcc/core", apply=True)
    for name, content in before.items():
        assert (workspace / name).read_bytes() == content
    records = list(workspace.glob("miniforge-update-*/record.json"))
    assert len(records) == 1
    assert json.loads(records[0].read_text())["status"] == "prepared"


def test_symlinked_environment_tree_cannot_redirect_root_edit(workspace, tmp_path):
    environments = workspace / "environments"
    outside = tmp_path / "outside-environments"
    shutil.move(str(environments), str(outside))
    before = inputs(outside)
    environments.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        update.update(workspace, "gcc/core", apply=True)
    assert inputs(outside) == before


def test_correction_can_be_admitted_to_legacy_workspace_then_root_updated(workspace):
    overlay = update.support()
    (workspace / overlay.INVENTORY).unlink()
    recipe = workspace / "package-repos/spack_repo/cse_trials/packages/miniforge3/package.py"
    recipe.unlink()
    recipe.parent.rmdir()
    # Another site's existing local correction must survive first inventory admission.
    retained = recipe.parent.parent / "local_fix/package.py"
    retained.parent.mkdir()
    retained.write_text("class LocalFix:\n    retained = True\n")
    overlay.apply_overlay(workspace, RECIPE.parent, package="miniforge3", environment="gcc/core")
    update.update(workspace, "gcc/core", apply=True)
    assert retained.read_text() == "class LocalFix:\n    retained = True\n"
    assert not overlay.gate.check(workspace / "package-repos")
    with pytest.raises(ValueError, match="explicit selected reconcretization"):
        overlay.check_workspace(workspace, ["gcc/core"])


def test_failed_receipt_promotion_rolls_back_manifest(workspace, monkeypatch):
    before = inputs(workspace)
    replace = update.os.replace
    def refuse_receipt(source, destination):
        if str(destination).endswith("record.json"):
            raise OSError("simulated receipt failure")
        return replace(source, destination)
    monkeypatch.setattr(update.os, "replace", refuse_receipt)
    with pytest.raises(OSError, match="receipt failure"):
        update.update(workspace, "gcc/core", apply=True)
    for name, content in before.items():
        assert (workspace / name).read_bytes() == content
    records = list(workspace.glob("miniforge-update-*/record.json"))
    assert json.loads(records[0].read_text())["status"] == "prepared"


def test_recipe_uses_official_platform_specific_installer_hashes():
    # Read data, never import or run the package's installer/test hooks.
    tree = ast.parse(RECIPE.read_text())
    versions = next(ast.literal_eval(node.value) for node in tree.body
                    if isinstance(node, ast.Assign) and any(
                        isinstance(target, ast.Name) and target.id == "_versions" for target in node.targets))
    assert versions["26.9.4-1"] == {
        "Linux-x86_64": ("571b410272cc434f28bc6c5c49ca8ffd4a4d1bcba9f57f1b6baccdb46446cfcc",),
        "Linux-aarch64": ("1f4e2f1898c054dd35133f778b92794116c28af330e5d5936d56d5f765401db4",),
    }
    assert "26.1.1-3" in versions
    roster = yaml.safe_load((PILOT / "roster.yaml").read_text())
    assert roster["specs"]["core_independent"] == ["miniforge3@26.9.4-1"]
