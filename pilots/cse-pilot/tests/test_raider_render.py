"""Line 89 recovery for a stamped Raider workspace made with legacy Composer."""
import json
from pathlib import Path
import runpy
import shutil
import sys

import pytest
import yaml

HERE = Path(__file__).resolve().parents[3] / "systems/raider"
R = runpy.run_path(str(HERE / "verify-render.py"))
sha = R["sha"]


def setup_render(root, digests=False):
    run, ws, cat = root / "run", root / "workspace", root / "source"
    pilot = root / "pilots/cse-pilot"
    for path in (run, cat, ws, pilot / "templates"):
        path.mkdir(parents=True)
    (cat / "manifest.yaml").write_text("release: raider-catalog-003\n")
    shutil.copytree(cat, ws / "catalog")
    (pilot / "blueprint.yaml").write_text("name: pilot\ntemplate_root: templates\n")
    values = root / "values.yaml"
    values.write_text("release: raider-trial-002\n")
    composer = root / "composer.py"
    composer.write_text("import sys, shutil, pathlib\n"
                        "shutil.copytree(pathlib.Path(__file__).parent / 'reference', sys.argv[-1])\n")
    (ws / "cse-build").write_text("launcher")
    for i in range(8):
        lane = ws / "environments" / str(i)
        lane.mkdir(parents=True)
        (lane / "spack.yaml").write_text("spack: {}\n")
    receipt = dict(trial="raider-trial-002", release="raider-catalog-003", catalog=str(cat),
                   tools=dict(python=sys.executable, composer=sha(composer)), catalog_digest=R["digest"](cat))
    data = dict(schema_version=1, kind="initialized-workspace", blueprint="pilot", values=str(values),
                catalog=dict(source_root=str(cat), workspace_root="catalog", system="raider", release=receipt["release"]))
    if digests:
        data["input_digests"] = dict(values="sha256:wrong")
    manifest = ws / "workspace-manifest.yaml"
    manifest.write_text(yaml.safe_dump(data))
    shutil.copytree(ws, root / "reference")
    inputs = [values, manifest]
    for name in ("catalog.json", "providers.json", "recipe-selection.json", "trial-session.json"):
        file = run / name
        file.write_text(json.dumps(receipt if name == "catalog.json" else {}))
        inputs.append(file)
    (run / "workspace.sha256").write_text("".join(sha(p) + "  " + str(p) + "\n" for p in inputs))
    env = dict(CONTENT=str(root), BUILD_VALUES=str(values), STACK_COMPOSER=str(composer), CATALOG=str(cat),
               CATALOG_RELEASE=receipt["release"], RAIDER_PIN="a"*40, RAIDER_RESUME_PIN="b"*40)
    return run, ws, receipt, env


def test_reproduce_then_check_through_finish(tmp_path):
    args = setup_render(tmp_path)
    run, ws, _, _ = args
    initial = R["digest"](ws)
    proof = R["verify"](*args, "workspace")
    assert initial == R["digest"](ws)
    assert not json.loads((run / "render-verification.json").read_bytes())["manifest_has_input_digests"]
    (ws / "environments/0/spack.lock").write_text("{}")
    for stage in ("workspace", "core", "finish"):
        assert R["verify"](*args, stage) == proof
    (ws / "cse-build").write_text("changed")
    with pytest.raises(ValueError, match="Rendered file changed"):
        R["verify"](*args, "finish")


@pytest.mark.parametrize("issue", ["values", "manifest", "snapshot", "existing_digests", "composer",
                                  "extra", "missing", "changed", "lock", "stamp"])
def test_no_rebaseline(tmp_path, issue):
    args = setup_render(tmp_path, digests=issue == "existing_digests")
    run, ws, _, _ = args
    targets = dict(values=tmp_path / "values.yaml", manifest=ws / "workspace-manifest.yaml",
                   snapshot=ws / "catalog/manifest.yaml", composer=tmp_path / "composer.py",
                   extra=ws / "new", changed=ws / "cse-build", lock=ws / "environments/0/spack.lock",
                   stamp=run / "workspace.sha256")
    if issue == "missing":
        (ws / "cse-build").unlink()
    elif issue in targets:
        targets[issue].write_text("changed")
    with pytest.raises(ValueError):
        R["verify"](*args, "workspace")
    assert not (run / "render-verification.json").exists()
