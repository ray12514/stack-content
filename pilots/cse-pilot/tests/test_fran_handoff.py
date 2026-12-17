"""Run the Fran handoff against real synthetic fetch receipts and a stand-in launcher."""
import os
from pathlib import Path
import runpy
import subprocess

import pytest

PILOT = Path(__file__).resolve().parents[1]
BUILD = runpy.run_path(str(PILOT / "templates/scripts/workspace-build.py"))
HANDOFF = (PILOT / "TRIAL-002-HANDOFF.md").read_text()
CHECK = HANDOFF.split("## 3. Teammate login check")[1].split("```bash\n")[1].split("\n```")[0]


def put(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)


@pytest.fixture
def shared(tmp_path, request):
    site = getattr(request, "param", "fran")
    platform = {"raider": "aocc", "wheat": "intel-oneapi-compilers"}.get(site, "cce")
    mpi = "mpi-cray-mpich" if platform == "cce" else "mpi-openmpi"
    root = tmp_path.resolve() / "restricted"
    parent = root / "workspaces" / site / "initial-conversion-trials"
    ws = (parent / "seed-recovery" if site == "blueback" else parent) / (site + "-trial-002")
    cache = root / "cache/source"
    cache.mkdir(parents=True)
    (root / "releases" / site / ws.name).mkdir(parents=True)
    put(ws / "workspace-manifest.yaml", "synthetic")
    put(ws / "cse-build", """#!/bin/bash
readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"
# CSE merged Foundation v1
echo "$*" >> calls
[[ "$*" = "login status" || "$*" = "login verify" ]] || exit 9
[[ "$*" != "login verify" || -z "$FAIL_VERIFY" ]]
""")
    (ws / "cse-build").chmod(0o770)
    for compiler in ("gcc", platform):
        for lane in ("core", "common", "serial", mpi):
            name = compiler + "/" + lane
            for f in ("spack.lock", "spack.yaml"):
                put(ws / "environments" / name / f, "{}")
            BUILD["fetch_receipt"](ws, name, "begin", str(cache))
            put(ws / ".cse-source-fetch" / name / "fetch.log", "synthetic fetch")
            BUILD["fetch_receipt"](ws, name, "complete", str(cache))
    return ws


def run(ws, fail=""):
    return subprocess.run(["bash", "-c", CHECK.replace("</dev/tty", "")], input=str(ws) + "\n",
                          text=True, capture_output=True,
                          env=dict(PATH=os.environ["PATH"], WORKDIR=str(ws.parents[4]), FAIL_VERIFY=fail))


@pytest.mark.parametrize("shared", ["fran", "raider", "blueback", "wheat"], indirect=True)
def test_check_all_without_install(shared):
    result = run(shared)
    assert result.returncode == 0, result.stderr
    assert result.stdout.count("Receipt OK") == 8 and shared.name.split("-")[0].upper() + " ACCESS OK" in result.stdout
    assert (shared / "calls").read_text().splitlines() == ["login status", "login verify"]


@pytest.mark.parametrize("target", [
    ".cse-source-fetch/cce/mpi-cray-mpich/fetch.log",
    ".cse-source-fetch/gcc/serial/receipt.json",
    "environments/gcc/common/spack.lock",
    "environments/cce/core/spack.yaml",
])
def test_stale_evidence_stops(shared, target):
    (shared / target).write_text("changed")
    result = run(shared)
    assert result.returncode and "HOLD" in result.stderr and "FRAN ACCESS OK" not in result.stdout


def test_access_or_group_gate_stops(shared):
    assert run(shared, "yes").returncode
    (shared.parents[3] / "cache/source").rmdir()
    result = run(shared)
    assert result.returncode and "shared source cache" in result.stderr


def test_owner_and_builder_blocks_are_bash():
    for section in HANDOFF.split("```bash\n")[1:]:
        subprocess.run(["bash", "-n"], input=section.split("\n```")[0], text=True, check=True)


@pytest.mark.parametrize("site,platform", [("fran", "CCE"), ("blueback", "CCE"), ("raider", "AOCC"), ("wheat", "Intel")])
def test_email_is_self_contained_and_selects_the_verified_workspace(tmp_path, site, platform):
    ws = tmp_path / "Fran workspace $ with spaces"
    ws.mkdir()
    launcher = ws / "cse-build"
    put(launcher, '#!/bin/bash\necho "$*" >> calls\n')
    launcher.chmod(0o700)
    owner = HANDOFF.split("```bash\n", 1)[1].split("\n```", 1)[0]
    snippet = owner[owner.index("    printf -v email_ws"):owner.index("\nCSE_BUILDER_EMAIL\n")] + "\nCSE_BUILDER_EMAIL\n"
    subprocess.run(["bash", "-c", "umask 077\n" + snippet], cwd=ws, env=dict(os.environ, private=str(tmp_path), site=site, display=site.title(), platform=platform),
                   check=True)
    draft = tmp_path / (site + "-builder-email.txt")
    assert draft.stat().st_mode & 0o077 == 0
    email = draft.read_text()
    assert "github" not in email.lower() and "http" not in email and "--spack-mode" not in email
    assert "REQUESTED_SPACK_MODE=\"shared\"" in owner
    example = (PILOT / "FRAN-BUILDER.md").read_text().split("```text\n")[1].split("```")[0]
    source = snippet.split("<<CSE_BUILDER_EMAIL\n")[1].split("CSE_BUILDER_EMAIL\n")[0]
    assert site.title() + " Trial 002" in email and "GCC and " + platform in email
    source = source.replace("$display", "Fran").replace("$platform", "CCE")
    assert source.replace("$email_ws", '"<shared workspace path>"') == example
    blocks = [p for p in email.split("\n\n") if p.startswith(("cd --", "./cse-build"))]
    assert len(blocks) == 3
    for block in blocks:
        subprocess.run(["bash", "-c", block], cwd=tmp_path if block.startswith("cd --") else ws, check=True)
    assert (ws / "calls").read_text().splitlines() == [
        "login verify", "login status", "compute install --environment gcc/core",
        "compute install", "compute status"]


@pytest.mark.parametrize("missing,expected", [
    ("", "RECIPE_PATHS_OK"),
    ("builtin/repo.yaml", "REPO_YAML_MISSING"),
    ("builtin/packages", "PACKAGES_MISSING"),
    (".git", "GIT_METADATA_MISSING"),
    ("deny", "PARENT_TRAVERSAL"),
])
def test_recipe_check_reads_only_the_rendered_paths(tmp_path, missing, expected):
    block = (PILOT / "FRAN-BUILDER.md").read_text().split("## Fran recipe access check")[1]
    probe = block.split("```bash\n", 1)[1].split("\n```", 1)[0]
    ws = tmp_path / "restricted/workspaces/fran/initial-conversion-trials/fran-trial-002"
    checkout = tmp_path / "cse-spack" / "repo with spaces"
    repo = checkout / "builtin"
    put(ws / "cse-build", 'readonly CSE_BUILTIN_REPO_PATH="' + str(repo) + '"\n'
        'readonly CSE_BUILTIN_REPO_CHECKOUT="' + str(checkout) + '"\n'
        'touch should-not-run\n')
    put(repo / "repo.yaml", "repo: {}")
    (repo / "packages").mkdir()
    (checkout / ".git").mkdir()
    if missing == "deny":
        if os.geteuid() == 0:
            pytest.skip("superuser bypasses directory mode checks")
        checkout.chmod(0o600)
    elif missing:
        item = checkout / missing
        item.rmdir() if item.is_dir() else item.unlink()
    import json
    put(tmp_path / "recipe-selection.json", json.dumps(dict(path=str(repo), checkout=str(checkout),
                                                          selected_from="CSE cache", commit="test")))
    try:
        result = subprocess.run(["bash", "-c", probe], cwd=ws, text=True, capture_output=True,
                                env=dict(os.environ, FRAN_RUN=str(tmp_path), WORK_ROOT=str(tmp_path)))
    finally:
        checkout.chmod(0o700)
    assert result.returncode == (2 if missing else 0), result.stderr
    assert "SETUP_SOURCE CSE cache" in result.stdout and "RECORDED_PIN test" in result.stdout
    assert expected in result.stdout and "LOCATION CACHE_PATTERN" in result.stdout
    assert not (ws / "should-not-run").exists()


@pytest.mark.parametrize("mode", ["saved solve", "saved session", "bad proof", "wrong recipes"])
def test_owner_can_run_from_home_without_executing_launcher(tmp_path, mode):
    import hashlib
    import json
    import shlex

    probe = (PILOT / "FRAN-BUILDER.md").read_text().split("## Fran recipe access check")[1]
    probe = probe.split("```bash\n", 1)[1].split("\n```", 1)[0]
    home = tmp_path / "home"
    work = home / "STACK_TESTING"
    run = work / "fran-trial-002"
    root = tmp_path / "shared tools/initial-conversion-trials"
    ws = root / "restricted/workspaces/fran/initial-conversion-trials/fran-trial-002"
    checkout = tmp_path / "spack-packages"
    repo = checkout / "repos/spack_repo/builtin"
    put(home / "cse-build", "touch wrong-launcher")
    put(ws / "cse-build", 'readonly CSE_BUILTIN_REPO_PATH="' + str(repo) + '"\n'
        'readonly CSE_BUILTIN_REPO_CHECKOUT="' + str(checkout) + '"\n' + 'touch wrong-launcher\n')
    put(repo / "repo.yaml", "repo: {}")
    (repo / "packages").mkdir()
    (checkout / ".git").mkdir()
    recipes = run / "recipe-selection.json"
    put(recipes, json.dumps(dict(path=str(repo), checkout=str(checkout), selected_from="operator")))
    if mode == "saved session":
        put(work / "operator-sessions/fran/fran-trial-002/activate.sh",
            "export CSE_TRIAL_ROOT=" + shlex.quote(str(root)) + "\ntouch wrong-launcher\n")
    else:
        proof = root / "restricted/evidence/fran/fran-trial-002/solve.abc123/provenance.json"
        put(proof, json.dumps(dict(trial="fran-trial-002", stage="verified-locks",
                                   recipe=hashlib.sha256(recipes.read_bytes()).hexdigest())))
        put(run / "verified-locks.json", json.dumps(dict(provenance=str(proof),
            sha256=hashlib.sha256(proof.read_bytes()).hexdigest())))
        if mode == "bad proof":
            put(proof, "{}")
        if mode == "wrong recipes":
            put(recipes, "{}")
    result = subprocess.run(["bash", "-c", probe], cwd=home, text=True, capture_output=True,
                            env=dict(PATH=os.environ["PATH"], HOME=str(home)))
    assert not (home / "wrong-launcher").exists()
    if mode in ("bad proof", "wrong recipes"):
        assert result.returncode == 2 and "HOLD CHECK_" in result.stdout
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert "FRAN WORKSPACE " + mode in result.stdout and "RECIPE_PATHS_OK" in result.stdout


@pytest.mark.parametrize("location", ["tools/spack-packages-test", "restricted/recipes/spack-packages/test"])
def test_owner_recognizes_only_recorded_recipe_relocation(tmp_path, location):
    import hashlib
    import json
    ws = tmp_path / "restricted/workspaces/fran/initial-conversion-trials/fran-trial-002"
    checkout = tmp_path / location
    repo = checkout / "repos/spack_repo/builtin"
    put(repo / "repo.yaml", "repo: {}")
    (repo / "packages").mkdir()
    (checkout / ".git").mkdir()
    put(ws / "cse-build", f'readonly CSE_RECORDED_SHARED_SPACK_ROOT="{tmp_path}/tools/spack/1.2.2"\n'
        f'readonly CSE_BUILTIN_REPO_PATH="{repo}"\nreadonly CSE_BUILTIN_REPO_CHECKOUT="{checkout}"\n')
    put(ws / "configs/common/repos.yaml", "fixture")
    put(tmp_path / "recipe-selection.json", json.dumps(dict(path="/old/builtin", checkout="/old",
                                                          selected_from="CSE cache", commit="test")))
    block = (PILOT / "FRAN-BUILDER.md").read_text().split("## Fran recipe access check")[1]
    probe = block.split("```bash\n", 1)[1].split("\n```", 1)[0]

    def check():
        return subprocess.run(["bash", "-c", probe], cwd=ws, text=True, capture_output=True,
                              env=dict(os.environ, FRAN_RUN=str(tmp_path), WORK_ROOT=str(tmp_path)))

    assert check().returncode == 2
    entries = [dict(path=name, new=dict(sha256=hashlib.sha256((ws / name).read_bytes()).hexdigest()))
               for name in ("cse-build", "configs/common/repos.yaml")]
    put(ws / ".cse-control-refresh/one/record.json", json.dumps(dict(
        workspace=str(ws.resolve()), status="applied", path_policy="recipe-location", entries=entries)))
    result = check()
    assert result.returncode == 0 and "SHARED_RECIPE_RELOCATION" in result.stdout, result.stderr
    (ws / "configs/common/repos.yaml").write_text("drift")
    assert check().returncode == 2
