from spack_repo.builtin.packages.cmake.package import Cmake as BuiltinCmake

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
