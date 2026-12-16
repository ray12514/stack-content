"""Check a stamped Fran render and approved overlay carryover."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

prep = runpy.run_path(str(Path(__file__).with_name("prepare-catalog.py")))
read, check, sha, digest = (prep[k] for k in ("read", "check", "sha", "digest"))


def fingerprint(path):
    return "sha256:" + sha(path)


def render_files(root):
    files = {}
    for item in root.rglob("*"):
        check(not item.is_symlink(), "Unexpected link in the initial render")
        if item.is_dir():
            continue
        check(item.is_file(), "Unexpected non-file in the initial render")
        files[item.relative_to(root).as_posix()] = sha(item)
    return files


def verify_files(root, expected):
    for name, fingerprint in expected.items():
        rel = Path(name)
        check(not rel.is_absolute() and ".." not in rel.parts, "Unsafe render record")
        file = root / rel
        check(file.resolve() == root.resolve() / rel and file.is_file() and sha(file) == fingerprint,
              "Rendered file changed: " + name)


def verify(run, ws, receipt, env, phase):
    marker = run / "render-verification.json"
    stamp = run / "workspace.sha256"
    pilot = Path(env["CONTENT"]) / "pilots/cse-pilot"
    composer = Path(env["STACK_COMPOSER"])
    catalog = Path(receipt["catalog"])
    values = Path(env["BUILD_VALUES"])
    manifest = ws / "workspace-manifest.yaml"
    inputs = [values, manifest] + [run / name for name in (
        "catalog.json", "providers.json", "recipe-selection.json", "trial-session.json")]
    check(not marker.is_symlink() and not stamp.is_symlink() and stamp.is_file() and
          all(p.is_file() and not p.is_symlink() for p in inputs), "Missing or linked render evidence")
    check(stamp.read_text().splitlines() == [sha(p) + "  " + str(p) for p in inputs],
          "Original render checksums changed. Preserve the initial stamp.")
    meta = read(manifest)
    bp = read(pilot / "blueprint.yaml")
    info = meta["catalog"]
    check(meta["schema_version"] == 1 and meta["kind"] == "initialized-workspace" and
          meta["blueprint"] == bp["name"] and info["system"] == "fran" and
          info["release"] == receipt["release"] == env["CATALOG_RELEASE"] and
          info["workspace_root"] == "catalog" and Path(info["source_root"]) == catalog.resolve()
          == Path(env["CATALOG"]).resolve() and Path(meta["values"]) == values.resolve(),
          "Review the stamped Fran manifest paths and release")
    check(sha(composer) == receipt["tools"]["composer"] and sys.executable == receipt["tools"]["python"],
          "Original rendering tools changed")
    check(not (ws / "catalog").is_symlink() and digest(catalog) == receipt["catalog_digest"]
          == digest(ws / "catalog"), "Catalog copy differs from the original receipt")
    computed = dict(catalog=receipt["catalog_digest"], values=fingerprint(values),
                    blueprint=fingerprint(pilot / "blueprint.yaml"), templates=digest(pilot / bp["template_root"]),
                    data_files={k: fingerprint(pilot / v) for k, v in bp.get("data_files", {}).items()})
    check("input_digests" not in meta or meta["input_digests"] == computed,
          "Existing input digests are incomplete or changed. Keep the original manifest.")
    identity = dict(trial=receipt["trial"], catalog=receipt["release"], source=env["FRAN_PIN"],
                    composer_sha256=sha(composer),
                    stamp_sha256=sha(stamp), manifest_sha256=sha(manifest),
                    manifest_has_input_digests="input_digests" in meta, verified_inputs=computed)
    if not marker.exists():
        check(phase == "workspace" and not any((ws / "environments").rglob("spack.lock")),
              "Independent verification requires the initial unsolved workspace")
        print("Checking an isolated render with the original Composer, catalog and values", flush=True)
        with tempfile.TemporaryDirectory(prefix="render.", dir=run) as temp:
            candidate = Path(temp) / "workspace"
            subprocess.run([sys.executable, "-B", str(composer), "init-workspace", "--blueprint", str(pilot),
                            "--catalog", str(catalog), "--values", str(values), "--output", str(candidate)],
                           check=True, umask=0o007)
            expected = render_files(candidate)
            actual = render_files(ws)
            delta = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
            check(not delta, "Separate render differs. First changed files: " + ", ".join(delta[:5]))
        prep["write"](marker, dict(identity, rendered_files=expected))
    proof = json.loads(marker.read_bytes())
    files = proof.pop("rendered_files")
    check(proof == identity and files.get("workspace-manifest.yaml") == sha(manifest)
          and "cse-build" in files and sum(k.endswith("/spack.yaml") for k in files if
          k.startswith("environments/")) == 8, "Independent render evidence changed")
    overlay = run / "overlay-review/overlays.json"
    if not overlay.exists():
        overlay = run / "overlay-review/fran-plan.json"
    if overlay.is_file():
        # The overlay gate independently compares every recipe and the regenerated inventory.
        carried = json.loads(overlay.read_bytes())["carried"]
        allowed = runpy.run_path(str(Path(__file__).with_name("review-overlays.py")))["ALLOWED"]
        check(set(carried) <= allowed, "Unexpected carried overlay")
        prefixes = tuple("package-repos/spack_repo/" + name + "/" for name in carried)
        files = {k: v for k, v in files.items() if k != "package-repos/overlay-inventory.json"
                 and not k.startswith(prefixes)}
    verify_files(ws, files)
    print("Verified", len(files), "rendered files. Original manifest input digests:",
          "present" if identity["manifest_has_input_digests"] else "absent, separate verification recorded")
    return sha(marker)
