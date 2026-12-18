# Raider CMake 3.31.12 recovery

Use **Raider GCC Core check** after Spack stops on Raider. Leave Blueback and Fran alone. This is a proposed Trial 002 correction. No live qualification has been recorded.

## Raider GCC Core check

Use a clean Bash shell on the Raider login node that ran the failed build, with no active writers in this workspace. Copy the entire block from GitHub. Supply the same absolute workspace as in [the handoff](TRIAL-002-HANDOFF.md#4-start-or-continue-a-build). The check looks for the exact locked stage. If prompted, use the full `spack-build-out.txt` path from Spack's failure message. Keep logs local.

The first part reads only local files. `HOLD` identifies cases where this remedy would be speculative. A matching failure allows an isolated candidate and an impact preview. Type `apply` only after reviewing that preview. The block then uses CSE Build for the affected solves, verification and source intake. It **does not install**. After a disconnection, rerun this block. If the correction is already applied it checks the journal and skips completed solves.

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

ws = Path(ask("Absolute Raider Trial 002 workspace:"))
require(ws.is_absolute() and not ws.is_symlink() and
        ws.parts[-5:] == ("restricted", "workspaces", "raider", "initial-conversion-trials", "raider-trial-002")
        and (ws / "cse-build").is_file(), "check the Raider workspace")
os.chdir(str(ws))
require('readonly CSE_CLOSURE_BUILD_CONTEXTS="login compute"' in Path("cse-build").read_text(),
        "use the Trial 002 launcher")
lane = "gcc/core"
recipe = Path("package-repos/spack_repo/cse_trials/packages/cmake/package.py")
base = "c31c93eb044d1ad47d2dc6545ebe83c389c3405934ffcc2dadf9a75f73c610d0"
addition = '''
    def bootstrap_args(self):
        import os

        args = super().bootstrap_args()
        spec = self.spec
        if not (spec.satisfies("@=3.31.12 platform=linux build_type=Release")
                and spec.satisfies("%c=gcc") and spec.satisfies("%cxx=gcc")):
            return args
        for key in ("CFLAGS", "CXXFLAGS"):
            if "-D_FORTIFY_SOURCE=2" not in spec.compiler_flags.get(key.lower(), []):
                continue
            current = os.environ.get(key, "")
            if any(flag.startswith("-O") for flag in current.split()):
                continue
            args.insert(args.index("--"), key + "=" + (current + " -O1").strip())
        return args
'''.encode()
original = recipe.read_bytes()
applied = original.endswith(addition) and digest(original[:-len(addition)]) == base
require(applied or digest(original) == base, "different CMake overlay. Preserve it for review.")
expected = original if applied else original + addition
locks = {str(p.parent.relative_to("environments")): p for p in Path("environments").glob("*/*/spack.lock")}
require(len(locks) == 8 and lane in locks, "expected eight locks including gcc/core")
lock = load(locks[lane])
nodes = lock["concrete_specs"]
roots = {r["hash"] for r in lock["roots"] if r.get("group") == "core"}
matches = [h for h in roots if nodes[h]["name"] == "cmake" and str(nodes[h]["version"]) == "3.31.12"]
require(len(matches) == 1, "expected one CMake 3.31.12 Core root")
h = matches[0]
node = nodes[h]
params = node["parameters"]
require(not node.get("external") and params.get("build_type") == "Release", "unexpected CMake build type or external")
for lang in ("c", "cxx"):
    edges = [nodes[e["hash"]] for e in node["dependencies"]
             if lang in e.get("parameters", {}).get("virtuals", [])]
    require(len(edges) == 1 and edges[0]["name"] == "gcc", "unexpected compiler provider")
    flags = params.get(lang + "flags", [])
    require("-D_FORTIFY_SOURCE=2" in flags and "-fstack-protector-strong" in flags
            and not any(x.startswith("-O") for x in flags), "review the existing hardening and optimization flags")
    print("LOCK cmake@3.31.12", h[:7], lang, "gcc@" + str(edges[0]["version"]))

def failure_stage():
    name = "spack-stage-cmake-3.31.12-" + h
    config = Path("env/select-build-context.sh")
    raw = config.read_text() if config.is_file() else ""
    group = re.search(r"^CSE_LOGIN_STAGE_CANDIDATES=\((.*?)^\)", raw, re.M | re.S)
    paths = set()
    user = os.environ.get("USER", "")
    for template in shlex.split(group.group(1) if group else ""):
        value = string.Template(template).safe_substitute(
            USER=user, user=user, tempdir=os.getenv("TMPDIR") or "/tmp", WORKDIR=os.getenv("WORKDIR", "$WORKDIR"))
        if "$" in value or not value.startswith("/"):
            continue
        for root in (Path(value), Path(value) / user):
            stage = root / name
            if (stage / "spack-build-out.txt").is_file():
                paths.add(stage.resolve())
    if len(paths) == 1:
        return paths.pop()
    path = Path(ask("Absolute spack-build-out.txt path from this failure:"))
    require(path.is_absolute() and path.is_file() and path.name == "spack-build-out.txt"
            and path.parent.name == name, "use the exact CMake stage from the failed login host")
    return path.parent

def check_logs(stage):
    logs = sorted(stage.glob("spack-build-*-out.txt"))
    require(logs, "no phase logs in the failed stage. Preserve the combined log.")
    fatal = []
    for log in logs:
        warnings, promoted, other = [], [], []
        with log.open(errors="replace") as stream:
            for number, line in enumerate(stream, 1):
                line = re.sub(r"\x1b\[[0-9;]*m", "", line)
                fortify = "_FORTIFY_SOURCE" in line and "requires compiling with optimization" in line
                if fortify and ("error:" in line or "-Werror=cpp" in line):
                    promoted.append(number)
                elif fortify and "warning:" in line:
                    warnings.append(number)
                elif re.search(r"\b(?:fatal )?error:|CMake Error|undefined reference|Killed signal", line, re.I):
                    other.append(number)
        print(log.name, "fortify warnings", len(warnings), "fatal fortify lines", promoted[:3],
              "other error lines", other[:3])
        if promoted:
            fatal.append(log)
        require(not other or (promoted and promoted[0] < other[0]),
                "another error appears first. Inspect the indicated line locally.")
    require(fatal == [logs[-1]] and logs[-1].name.endswith("-bootstrap-out.txt"),
            "no confirmed fatal bootstrap diagnostic. A -Wcpp warning alone is insufficient. Check the first fatal line.")
    work = Path(os.environ.get("WORKDIR", ""))
    require(work.is_absolute() and work.is_dir(), "check your own WORKDIR before saving failure evidence")
    saved = Path(tempfile.mkdtemp(prefix="raider-cmake-33112-", dir=str(work)))
    evidence = {}
    print("Private failure evidence:", saved)
    for p in logs:
        sha = hashlib.sha256()
        with p.open("rb") as src, (saved / p.name).open("xb") as dst:
            for chunk in iter(lambda: src.read(1048576), b""):
                sha.update(chunk)
                dst.write(chunk)
        evidence[p.name] = sha.hexdigest()
    return evidence

if not applied:
    evidence = check_logs(failure_stage())
    print("Confirmed fatal bootstrap diagnostic. Preparing a candidate for review.")
    out = run("overlay", "prepare", "--package", "cmake", "--environment", lane)
    paths = [line.split(": ", 1)[1] for line in out.splitlines() if line.startswith("Prepared complete recipe: ")]
    require(len(paths) == 1, "no unique candidate path")
    candidate = Path(paths[0])
    require(candidate.resolve().parent.parent == Path(".cse-overlay-candidates").resolve()
            and candidate.name == "cmake" and (candidate / "package.py").read_bytes() == original,
            "unexpected candidate identity")
    compile(expected, "package.py", "exec")
    (candidate / "package.py").write_bytes(expected)
    report = {"phase_log_sha256": evidence, "cmake_hash": h, "before": base, "after": digest(expected),
              "lock_sha256": {n: digest(p.read_bytes()) for n, p in locks.items()}}
    (candidate.parent / "fortify-review.json").write_text(json.dumps(report, indent=2) + "\n")
    args = ["overlay", "apply", "--environment", lane, "--package", "cmake", "--from", str(candidate)]
    run(*args, "--dry-run")
    print(addition.decode())
    if ask("Apply this Raider overlay and resolve affected lanes? Type apply or Enter to leave it staged:") != "apply":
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
require(len(active) == 1, "review the CMake overlay journal")
record = active[0]
affected = set(record["affected"])
require(lane in affected and affected <= set(locks), "unexpected overlay impact")
for name in sorted(affected, key=lambda n: (n != lane, n.split("/")[0], n.split("/")[1] != "core", n)):
    current = digest(locks[name].read_bytes())
    if record.get("resolved", {}).get(name, {}).get("lock_sha256") == current:
        print("Already resolved", name)
        continue
    require(current == record["affected_lock_sha256"][name], "changed lock outside this recovery: " + name)
    run("concretize", "--environment", name, "--reconcretize")
run("verify")
run("fetch")
print("Review intake and any warnings before resuming gcc/core. No build was started.")
PY
```

## Resume Raider GCC Core

After verification and successful intake, review any VCS archive warnings under [section 2](TRIAL-002-HANDOFF.md#2-review-the-vcs-archive-warning). Run [section 4](TRIAL-002-HANDOFF.md#4-start-or-continue-a-build) with `login`, `resume`, `gcc/core`. Use `compute` instead only from an allocated compute node. The launcher refreshes restricted modules after successful resume. Use this sequence even if an intermediate overlay command printed a shorter retry suggestion.

## Scope and evidence

- The first report is Raider GCC Core, CMake 3.31.12. Phase and cause require confirmation from the failed stage. When the log shows only `[-Wcpp]`, retain the line numbers, inspect the first fatal error in the phase log and check `spack-src/Bootstrap.cmk/cmake_bootstrap.log` for failed compiler tests. A warning can still mean a hardening gap for that compilation.
- The candidate passes `-O1` only to CMake's C and C++ bootstrap arguments when fortification is requested and no optimization level is already present. Bootstrap exports these variables into its configure step. The normal Release settings still apply and a later optimization option can take precedence. The candidate does not suppress warnings or remove a hardening flag. It does not target CMake 4.4.2, an external or a non-GCC compiler.
- The recipe is shared within Raider. Package identity can change across versions and compiler surfaces even when the new branch does not run. The journal decides which locks need a solve. All eight fetch receipts are refreshed against the reviewed inputs. This can take several minutes. Previous installs and source caches stay in place. Changed hashes can require new builds. If interrupted after apply, keep the journal and rerun the block. For a failed solve, address the reported error before retrying. Use [overlay recovery](OVERLAY-RECOVERY.md) for rollback. Never restore a lock by itself.
- The check saves private phase logs in a unique directory under your own `WORKDIR` before preparing a candidate. The candidate's `fortify-review.json` retains digests, not a copy of the log. Check the retry's bootstrap and final compilation separately. Verify effective optimization, `_FORTIFY_SOURCE=2`, stack protection and both link flags. A successful install alone does not prove coverage.

## Trial 002 flag adjustment procedure

1. Record system, lane, package version and hash, actual compiler provider/version, phase, diagnostic and first fatal line. Keep raw logs local. Distinguish a feature probe from a compilation whose output ships.
2. Compare the locked flags, the actual compiler arguments after Spack wrapper expansion and the effective options. Check for later `-O0`, `-U_FORTIFY_SOURCE` or replacement definitions. Do not silence `-Wcpp` or turn off `-Werror` to declare success.
3. For missing lock intent, fix the versioned hardening input and its verifier. For a package's build mechanics, use a reviewed, version- and compiler-scoped candidate. For an incompatible security option, document the affected language, justification, compensating controls, approval and expiry before changing policy. Keep externals and prebuilt software separate.
4. Preview lock impact, preserve evidence, apply when idle, solve affected locks, verify shared hashes, refresh intake, then resume the failed lane. Capture the resulting package hash, retained hashes, warnings, test results and disposition.
5. Compare independent observations on GCC, AOCC, CCE and Intel by phase and language before promoting a recurring correction into [shared policy](hardening-policy.yaml). A shared glibc diagnostic can arise across different compiler families. Each combination still requires qualification.

Sources: [pinned Spack recipe](https://github.com/spack/spack-packages/blob/d4f7c711a6a42f1c4d551c8fd10fce9a11340a81/repos/spack_repo/builtin/packages/cmake/package.py), [CMake bootstrap](https://github.com/Kitware/CMake/blob/v3.31.12/bootstrap), [glibc feature checks](https://github.com/bminor/glibc/blob/master/include/features.h), [GCC optimization precedence](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html).
