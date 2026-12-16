"""Linux-only consumer probe. Run in a clean shell with one CSE compiler entry."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

SOURCE = """
#include <stdio.h>
#include <zlib.h>
#include <lzma.h>
#include <zstd.h>
int main(void) {
    printf("%s %s %s\\n", ZLIB_VERSION, LZMA_VERSION_STRING, ZSTD_VERSION_STRING);
    printf("%s %s %s\\n", zlibVersion(), lzma_version_string(), ZSTD_versionString());
    return 0;
}
"""


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def command(args, directory):
    proc = subprocess.run(args, cwd=directory, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(proc.stdout, end="")
    check(proc.returncode == 0, "failed command " + shlex.join(args))
    return proc.stdout


def probe():
    check(sys.platform.startswith("linux"), "Run on a Linux consumer node")
    check(not any(os.environ.get(k) for k in ("SPACK_ENV", "STACK_LANE", "CONDA_PREFIX", "VIRTUAL_ENV")),
          "Start clean with only one CSE entry")
    cc = shlex.split(os.environ["CSE_CC"])
    family = os.environ["CSE_COMPILER"]
    base = Path(os.environ["CMAKE_PREFIX_PATH"].split(":")[0])
    check(base.is_absolute() and base.parts[-2:] == (family, "foundation"), "Unexpected CMake prefix")
    print("Compiler", family, cc, "Foundation", base)
    for var, parts in {"CPATH": ["include"], "LIBRARY_PATH": ["lib64", "lib"],
                       "LD_LIBRARY_PATH": ["lib64", "lib"], "PATH": ["bin"], "MANPATH": ["share/man"],
                       "PKG_CONFIG_PATH": ["share/pkgconfig", "lib64/pkgconfig", "lib/pkgconfig"]}.items():
        check(os.environ[var].split(":")[:len(parts)] == [str(base / part) for part in parts],
              "Check initial search order in " + var)
    with tempfile.TemporaryDirectory(dir=os.environ["WORKDIR"]) as private:
        folder = Path(private)
        (folder / "consumer.c").write_text(SOURCE)
        headers = command(cc + ["-H", "-c", "consumer.c", "-o", "consumer.o"], private)
        linked = command(cc + ["consumer.o", "-Wl,-t", "-lz", "-llzma", "-lzstd", "-o", "consumer"], private)
        loaded = command(["ldd", "./consumer"], private)
        for header, lib in (("zlib.h", "libz"), ("lzma.h", "liblzma"), ("zstd.h", "libzstd")):
            matches = re.findall(r"(/[^\s()]+/" + re.escape(header) + r")(?=\s|$)", headers)
            check(matches and all(Path(h).samefile(base / "include" / header) for h in matches),
                  "Header resolution unproven for " + header)
            paths = [base / leaf / (lib + ".so") for leaf in ("lib64", "lib")]
            targets = [p.resolve(strict=True) for p in paths if p.is_file()]
            for trace, phase in ((linked, "link"), (loaded, "runtime")):
                found = re.findall(r"(/[^\s()]+/" + lib + r"\.so(?:\.\d+)*)(?=\s|$)", trace)
                check(found and all(Path(p).resolve(strict=True) in targets for p in found),
                      phase + " resolution unproven for " + lib)
        lines = command(["./consumer"], private).strip().splitlines()
        check(lines == ["1.3.1 5.4.6 1.5.6"] * 2, "Unexpected header/runtime versions")
    print("PASS Linux Foundation consumer", family)


if __name__ == "__main__":
    try:
        probe()
    except (KeyError, OSError, ValueError) as exc:
        sys.exit("HOLD — Foundation consumer | " + str(exc))
