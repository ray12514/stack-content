# Trial 002 CMake bootstrap update

## Update both CMake versions

Use this same block on **Raider, Fran, Blueback and Wheat**. It covers CMake **3.31.12** and **4.4.2** in the GCC and platform compiler environments. A failed build or saved log is optional. This replaces the earlier Raider-only check.

- **Build running** — Leave it running. Wait until all writers in that workspace have stopped before applying. A different system can keep building.
- **Existing Trial 002 workspace** — Use a clean Bash login as the workspace owner, with the same `WORKDIR` and workspace path as [section 4](TRIAL-002-HANDOFF.md#4-start-or-continue-a-build). Use the original login host where convenient to retain local failure logs. No Git pull, pip or Spack activation is needed. This block includes the exact reviewed recipe.
- **New workspace** — The updated shared template includes the correction. If your system runbook pins an older revision, complete its initial solve and [section 1](TRIAL-002-HANDOFF.md#1-enable-login-and-compute-builds) first, then run this block before installing. Keep original solve evidence unchanged.
- **Preview** — Review the workspace, proposed recipe and affected environments. Enter `apply` to proceed or press Enter to leave the candidate staged. This updates the workspace recipe, solves affected locks, checks permissions and refreshes stale source receipts. It does not start a package install. Rerun this same block after interruption to continue.

```bash
python3 -I -B - <<'PY'
import hashlib, json, os, re, shlex, string, subprocess, tempfile
from pathlib import Path

def ask(prompt):
    print(prompt + " ", end="", flush=True)
    with open("/dev/tty") as tty:
        return tty.readline().strip()

def require(ok, reason):
    if not ok:
        raise SystemExit("HOLD: " + reason)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def run(*args):
    print("Running cse-build login", *args[:2], flush=True)
    capture = args[:2] == ("overlay", "prepare")
    result = subprocess.run(["./cse-build", "login"] + list(args), universal_newlines=True,
                            stdout=subprocess.PIPE if capture else None)
    if capture:
        print(result.stdout, end="", flush=True)
    require(result.returncode == 0, "launcher stopped. Preserve its evidence and resolve the reported error.")
    return result.stdout

def load(path):
    return json.loads(path.read_text())

ws = Path(ask("Absolute Trial 002 workspace from section 4:"))
require(ws.is_absolute() and not ws.is_symlink() and (ws / "cse-build").is_file(), "check the workspace")
site = ws.name.split("-")[0]
require(site in ("raider", "fran", "blueback", "wheat"), "check the system and release")
suffix = ("restricted", "workspaces", site, "initial-conversion-trials")
if site == "blueback":
    suffix += ("seed-recovery",)
suffix += (site + "-trial-002",)
require(ws.parts[-len(suffix):] == suffix, "unexpected Trial 002 workspace")
cache = ws.parents[len(suffix)-2] / "cache/source"
os.chdir(str(ws))
launcher = Path("cse-build").read_text()
require('readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' in launcher and
        'source_fetch_receipt "$environment" check' in launcher, "check the section 1 launcher")
lane = "gcc/core"
recipe = Path("package-repos/spack_repo/cse_trials/packages/cmake/package.py")
base = "c31c93eb044d1ad47d2dc6545ebe83c389c3405934ffcc2dadf9a75f73c610d0"
previous = "2f4635a8e9aebd3356c04b97ba8f70bbf8a24b98caa1604adcbe7696af68778b"
target = "6eb5d65deffe355dd9b84496ce1c93a32d95f965269e2b326ef4b00838b1bc5e"
expected = b'''from spack_repo.builtin.packages.cmake.package import Cmake as BuiltinCmake

from spack.package import *


class Cmake(BuiltinCmake):
    """CMake recipe extension for the initial conversion trials."""

    version(
        "4.4.2",
        sha256="1db9e61e60b6e0874c86386340b910382f3c5e75b9fbfb44d122063129a2789d",
    )
    version(
        "3.31.12",
        sha256="5f3fd5a54dfa65602bdbed64f981a72673cc19f2d304cc2955cf0dfa0cfd8272",
        preferred=True,
    )

    def bootstrap_args(self):
        """Supply the optimization required by glibc for fortified Linux bootstraps."""
        import os
        import shlex

        args = super().bootstrap_args()
        if str(self.spec.version) not in ("3.31.12", "4.4.2") or not self.spec.satisfies("platform=linux"):
            return args
        for key in ("CFLAGS", "CXXFLAGS"):
            flags = self.spec.compiler_flags.get(key.lower(), [])
            if "-D_FORTIFY_SOURCE=2" not in flags:
                continue
            # CMake parses these assignments before "--". Retain any builtin
            # assignment (including compiler workarounds) or inherited settings.
            end = args.index("--")
            pos = next((i for i in reversed(range(end)) if args[i].startswith(key + "=")), end)
            value = os.environ.get(key, "") if pos == end else args[pos].split("=", 1)[1]
            if any(flag.startswith("-O") for flag in list(flags) + shlex.split(value)):
                continue
            assignment = key + "=" + (value + " -O1").strip()
            if pos == end:
                args.insert(end, assignment)
            else:
                args[pos] = assignment
        return args
'''
require(digest(expected) == target, "copy the full unmodified GitHub block")
original = recipe.read_bytes()
require(digest(original) in (base, previous, target) and not recipe.is_symlink()
        and {p.name for p in recipe.parent.iterdir()} == {"package.py"},
        "local CMake recipe or support files differ. Preserve for review.")
locks = {str(p.parent.relative_to("environments")): p for p in Path("environments").glob("*/*/spack.lock")}
surfaces = {n.split("/")[0] for n in locks}
platforms = {"raider": {"aocc"}, "blueback": {"cce"}, "fran": {"cce"},
             "wheat": {"intel-oneapi-compilers", "intel-oneapi-compilers-classic", "intel", "oneapi"}}
mpi = "mpi-cray-mpich" if site in ("blueback", "fran") else "mpi-openmpi"
require(len(surfaces) == 2 and "gcc" in surfaces and surfaces - {"gcc"} <= platforms[site]
        and set(locks) == {s + "/" + l for s in surfaces for l in ("core", "common", "serial", mpi)},
        "expected eight site-specific locks")
print("Workspace", ws, flush=True)

def cmake_roots():
    found = {}
    for surface in sorted(surfaces):
        lock = load(locks[surface + "/core"])
        versions = set()
        for root in lock["roots"]:
            h = root["hash"]
            node = lock["concrete_specs"][h]
            if node["name"] != "cmake":
                continue
            v = str(node["version"])
            require(not node.get("external") and node.get("namespace") == "cse_trials",
                    "review the CMake recipe namespace or external")
            for key in ("cflags", "cxxflags"):
                require({"-D_FORTIFY_SOURCE=2", "-fstack-protector-strong"} <= set(node["parameters"].get(key, [])),
                        "review " + surface + " cmake@" + v + " locked " + key)
            found[surface + "/cmake@" + v] = h
            versions.add(v)
            print("LOCK", surface, "cmake@" + v, h[:7])
        require(versions == {"3.31.12", "4.4.2"}, "check both Core CMake roots")
    return found

def preserve_logs(roots):
    work = Path(os.getenv("WORKDIR", ""))
    require(work.is_absolute() and work.is_dir(), "check your own WORKDIR")
    saved = Path(tempfile.mkdtemp(prefix=site + "-cmake-", dir=str(work)))
    print("Private evidence:", saved)
    config = Path("env/select-build-context.sh")
    raw = config.read_text() if config.is_file() else ""
    evidence = {}
    user = os.environ.get("USER", "")
    for group in re.findall(r"^CSE_(?:LOGIN|COMPUTE)_STAGE_CANDIDATES=\((.*?)^\)", raw, re.M | re.S):
        for template in shlex.split(group):
            value = string.Template(template).safe_substitute(
                USER=user, user=user, tempdir=os.getenv("TMPDIR") or "/tmp", WORKDIR=str(work))
            if "$" in value or not value.startswith("/"):
                continue
            for label, h in roots.items():
                name = "spack-stage-cmake-" + label.split("@")[1] + "-" + h
                for path in (Path(value) / name, Path(value) / user / name):
                    for log in path.glob("spack-build-*-out.txt"):
                        if log.is_symlink() or not log.is_file() or str(log) in evidence:
                            continue
                        dest = saved / (str(len(evidence)) + "-" + log.name)
                        sha = hashlib.sha256()
                        with log.open("rb") as src, dest.open("xb") as dst:
                            for chunk in iter(lambda: src.read(1048576), b""):
                                sha.update(chunk)
                                dst.write(chunk)
                        evidence[str(log)] = [dest.name, sha.hexdigest()]
    (saved / "logs.json").write_text(json.dumps(evidence, indent=2))
    print("Saved phase logs", len(evidence), "(optional)")
    return {v[0]: v[1] for v in evidence.values()}

roots = cmake_roots()
if original != expected:
    evidence = preserve_logs(roots)
    print("Preparing the shared Trial 002 CMake overlay for", site)
    out = run("overlay", "prepare", "--package", "cmake", "--environment", lane)
    paths = [line.split(": ", 1)[1] for line in out.splitlines() if line.startswith("Prepared complete recipe: ")]
    require(len(paths) == 1, "no unique candidate path")
    candidate = Path(paths[0])
    require(candidate.resolve().parent.parent == Path(".cse-overlay-candidates").resolve()
            and candidate.name == "cmake" and (candidate / "package.py").read_bytes() == original,
            "unexpected candidate identity")
    compile(expected, "package.py", "exec")
    (candidate / "package.py").write_bytes(expected)
    report = {"phase_log_sha256": evidence, "cmake_roots": roots, "before": digest(original), "after": target,
              "lock_sha256": {n: digest(p.read_bytes()) for n, p in locks.items()}}
    (candidate.parent / "fortify-review.json").write_text(json.dumps(report, indent=2) + "\n")
    args = ["overlay", "apply", "--environment", lane, "--package", "cmake", "--from", str(candidate)]
    run(*args, "--dry-run")
    print(expected.decode())
    if ask("Apply this shared CMake overlay and resolve affected lanes? Type apply or Enter to leave it staged:") != "apply":
        print("Preview only. No live recipe or lock changed.")
        raise SystemExit(0)
    require(recipe.read_bytes() == original and (candidate / "package.py").read_bytes() == expected
            and all(digest(p.read_bytes()) == report["lock_sha256"][n] for n, p in locks.items()),
            "candidate or workspace changed after preview")
    run(*args)
else:
    print("Candidate is already live. Checking its remaining solves.")
require(recipe.read_bytes() == expected, "unexpected recipe after apply")
records = [load(p) for p in Path(".cse-overlay").glob("*/record.json")]
active = [r for r in records if r["status"] == "applied" and r.get("target") == str(recipe.parent)
          and r.get("package_after", {}).get("package.py") == digest(expected)]
require(len(active) <= 1, "ambiguous CMake overlay journal")
if active:
    record = active[0]
    affected = set(record["affected"])
    require(lane in affected and affected <= set(locks), "unexpected overlay impact")
    for name in sorted(affected, key=lambda n: (n.split("/")[0] != "gcc", ("core", "common", "serial", mpi).index(n.split("/")[1]))):
        current = digest(locks[name].read_bytes())
        if record.get("resolved", {}).get(name, {}).get("lock_sha256") == current:
            print("Already resolved", name)
            continue
        require(current == record["affected_lock_sha256"][name], "changed lock outside this recovery: " + name)
        run("concretize", "--environment", name, "--reconcretize")
    before = load(Path(record["source"]).parent / "fortify-review.json")
    after = cmake_roots()
    require(before["after"] == target and all(before["cmake_roots"][key] != h for key, h in after.items()),
            "check CMake recipe selection and hashes before building")
    run("permissions")
else:
    require(original == expected, "missing overlay transaction")
    print("Shared CMake recipe already rendered. No overlay transaction needed.")
run("verify")

def file_sha(p):
    require(p.is_file() and not p.is_symlink(), "check file " + p.name)
    sha = hashlib.sha256()
    with p.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()

# Match workspace-build.py fetch_snapshot without requiring PyYAML on the login Python.
shared = {"workspace-manifest.yaml": file_sha(Path("workspace-manifest.yaml"))}
for folder in ("configs", "catalog", "package-repos"):
    for p in Path(folder).rglob("*"):
        require(not p.is_symlink(), "unexpected symlink in shared inputs")
        if not p.is_dir():
            shared[p.as_posix()] = file_sha(p)

def valid_receipt(name):
    folder = Path(".cse-source-fetch") / name
    path = folder / "receipt.json"
    if not path.is_file():
        return False
    require(not path.is_symlink(), "linked receipt")
    rec = load(path)
    inputs = dict(shared)
    for p in (locks[name], locks[name].with_name("spack.yaml")):
        inputs[p.as_posix()] = file_sha(p)
    snap = dict(environment=name, source_cache=str(cache.resolve()), inputs=inputs)
    if rec.get("snapshot") != snap or rec.get("status") == "pending":
        return False
    require(rec.get("schema_version") == 1 and rec.get("status") == "fetched"
            and rec.get("fetch_log_sha256") == file_sha(folder / "fetch.log"),
            "check existing source log integrity for " + name)
    return True

need = [name for name in sorted(locks) if not valid_receipt(name)]
if len(need) == 8:
    run("fetch")
else:
    for name in need:
        run("fetch", "--environment", name)
require(all(valid_receipt(n) for n in locks), "check source receipts. No install started.")
print("Verified eight locks and eight source receipts. Review intake before starting or resuming GCC Core.")
PY
```

## Start or resume GCC Core

After verification, review source warnings under [section 2](TRIAL-002-HANDOFF.md#2-review-the-vcs-archive-warning). In [section 4](TRIAL-002-HANDOFF.md#4-start-or-continue-a-build), select `login` or the allocated `compute` node, then `resume` and `gcc/core` for an interrupted lane. Choose `one` and `gcc/core` for a first install. Do not follow intermediate retry suggestions until the whole check passes.

## Scope and evidence

- Raider and Fran reported a GCC Core problem with the first CMake release. Blueback and Wheat are preventive deployments. CMake 4.4.2 and the other compiler families need independent qualification. A `[-Wcpp]` warning can accompany an unrelated fatal error. Preserve the first fatal diagnostic and check the bootstrap and final build separately.
- The shared Linux recipe adds `-O1` to CMake's bootstrap `CFLAGS` or `CXXFLAGS` when that language requests `-D_FORTIFY_SOURCE=2` and has no optimization option. It preserves compiler-specific arguments and normal Release settings. CMake exports flags during configuration. Later optimization settings can take precedence. An explicit `-O0` still requires review. No flags are removed or warnings silenced.
- CMake's own build is the scope. Consumers do not inherit this option. A shared recipe change can affect both surfaces and all eight locks. The journal selects the affected lanes. CSE Build retains previous locks and installs. Changed hashes can require new builds. The source cache stays in place. Review all remaining warnings before release.
- The block accepts the original CSE recipe and the previous Raider-only correction. It saves accessible local phase logs under your own `WORKDIR`. Missing logs do not block prevention. Preserve remote or node-local logs separately. Keep `.cse-overlay`, `.cse-overlay-candidates` and existing solve evidence. After changing locks, use this block for interrupted intake rather than replaying the initial handoff against the old solve receipt. See [overlay recovery](OVERLAY-RECOVERY.md) for rollback.

## Trial 002 flag adjustment procedure

1. Record system, lane, package version and hash, actual compiler provider/version, phase, diagnostic and first fatal line. Keep raw logs local. Distinguish a feature probe from a compilation whose output ships.
2. Compare the locked flags, the actual compiler arguments after Spack wrapper expansion and the effective options. Check for later `-O0`, `-U_FORTIFY_SOURCE` or replacement definitions. Do not silence `-Wcpp` or turn off `-Werror` to declare success.
3. For missing lock intent, fix the versioned hardening input and its verifier. For a package's build mechanics, use a reviewed, version- and compiler-scoped candidate. For an incompatible security option, document the affected language, justification, compensating controls, approval and expiry before changing policy. Keep externals and prebuilt software separate.
4. Preview lock impact, preserve evidence, apply when idle, solve affected locks, verify shared hashes, refresh intake, then resume the failed lane. Capture the resulting package hash, retained hashes, warnings, test results and disposition.
5. Compare independent observations on GCC, AOCC, CCE and Intel by phase and language before promoting a recurring correction into [shared policy](hardening-policy.yaml). A shared glibc diagnostic can arise across different compiler families. Each combination still requires qualification.

Sources: [pinned Spack recipe](https://github.com/spack/spack-packages/blob/d4f7c711a6a42f1c4d551c8fd10fce9a11340a81/repos/spack_repo/builtin/packages/cmake/package.py), [CMake 3.31.12 bootstrap](https://github.com/Kitware/CMake/blob/v3.31.12/bootstrap), [CMake 4.4.2 bootstrap](https://github.com/Kitware/CMake/blob/v4.4.2/bootstrap), [glibc feature checks](https://github.com/bminor/glibc/blob/master/include/features.h), [GCC optimization precedence](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html).
