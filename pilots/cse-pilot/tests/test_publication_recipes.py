"""Exercise rendered publication controls without signing, installing or exposing modules."""
import grp
import os
import subprocess

import pytest
import yaml

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from test_toolchain_templates import SITE_VALUES_PATH, TEMPLATE_ROOT, render_text
from test_blueback_recipes import recipes, git, ORIGIN
from test_trial_contexts import API


@pytest.mark.parametrize("site", ["blueback", "raider", "fran", "wheat"])
def test_publish_reads_same_sealed_recipes_and_separates_destinations(site, recipes, tmp_path, monkeypatch):
    source, _, _, _ = recipes
    root = tmp_path.resolve()
    restricted = root / "restricted"
    restricted.mkdir()
    release = site + "-trial-002"
    ws = root / "published/workspaces" / site / "initial-conversion-trials" / release
    ws.mkdir(parents=True)
    install = root / "published/releases" / site / release
    mirror = restricted / "buildcache" / site / release
    pin = git(source, "rev-parse", "HEAD")
    dest = restricted / "recipes/spack-packages" / pin
    api = API["recipe_api"]()
    monkeypatch.setitem(api["publish"].__globals__, "PIN", pin)
    monkeypatch.setitem(api["publish"].__globals__, "ORIGIN", ORIGIN)
    api["store_parent"](dest, os.getegid(), True)
    api["publish"](source.resolve(), dest, os.getegid(), True)
    values = yaml.safe_load(SITE_VALUES_PATH.read_bytes())
    values["system"]["name"] = site
    values["release"] = release
    values["build"]["hardening"]["scope"] = "closure"
    values["workspace"]["role"] = "publish"
    values["permissions"].update(group=grp.getgrgid(os.getegid()).gr_name, read="world", write="group")
    values["paths"].update(install_tree=str(install / "spack/opt"), views_root=str(install / "views"),
                           modules_root=str(install / "modules"))
    values["buildcache"]["url"] = "file://" + str(mirror)
    values["package_repo"].update(git=ORIGIN, commit=pin, local_checkout=str(dest),
                                  local_path=str(dest / api["BUILTIN"]))
    config = yaml.safe_load(render_text("configs/common/repos.yaml.j2", values=values))
    assert list(config["repos"]) == ["cse_trials", "builtin"]
    assert config["repos"]["builtin"]["destination"] == str(dest)
    # Exercise the Composer whitespace policy and plain YAML strings as well as the test renderer.
    renderer = Environment(loader=FileSystemLoader(TEMPLATE_ROOT), undefined=StrictUndefined,
                           keep_trailing_newline=True, trim_blocks=True, lstrip_blocks=True)
    renderer.filters["yaml_scalar"] = lambda v: yaml.safe_dump(v, default_flow_style=True,
                                                              width=4096).splitlines()[0]
    renderer.filters["yaml_flow"] = renderer.filters["yaml_scalar"]
    text = renderer.get_template("cse-build.j2").render(values=values)
    script = ws / "cse-build"
    script.write_text(text)
    subprocess.run(["bash", "-n", str(script)], check=True)
    assert 'SPACK_GNUPGHOME="$SPACK_USER_STATE_ROOT/publication/$CSE_RECORDED_RELEASE/verify-gpg"' in text
    assert 'SPACK_GNUPGHOME="$SPACK_USER_STATE_ROOT/gpg"' not in text
    for action in ("install", "fetch", "concretize"):
        result = subprocess.run(["bash", str(script), "login", action], text=True, capture_output=True)
        assert result.returncode and "disabled for a publication workspace" in result.stderr

    def run(launcher=text, **overrides):
        env = dict(os.environ, CSE_WORKSPACE_ROOT=str(ws), GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_CONFIG_NOSYSTEM="1", GIT_TEST_ASSUME_DIFFERENT_OWNER="1",
                   CSE_RECORDED_GROUP=values["permissions"]["group"], CSE_INSTALL_TREE_ROOT=str(install / "spack/opt"),
                   CSE_VIEWS_ROOT=str(install / "views"), CSE_MODULES_ROOT=str(install / "modules"),
                   CSE_BUILDCACHE_ROOT=str(mirror))
        env.update(overrides)
        part = launcher[launcher.index("readonly CSE_BUILTIN_REPO_PATH="):
                        launcher.index('source "$SPACK_ROOT/share/spack/setup-env.sh"')]
        return subprocess.run(["bash", "-eu", "-c", 'fail(){ echo "$*" >&2; exit 2; }\n' + part],
                              text=True, capture_output=True, env=env)

    success = run()
    assert success.returncode == 0, success.stderr
    for key in ("CSE_WORKSPACE_ROOT", "CSE_INSTALL_TREE_ROOT", "CSE_MODULES_ROOT", "CSE_VIEWS_ROOT",
                "CSE_BUILDCACHE_ROOT"):
        assert run(**{key: str(restricted / "unapproved")}).returncode
    assert run(text.replace(str(dest), str(source))).returncode
    assert run(text.replace(str(dest), str(dest.parent / ("a" * 40)))).returncode
    assert not install.exists() and not mirror.exists()
