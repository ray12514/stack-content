from __future__ import annotations

import ast
import copy
import grp
import json
import os
import pwd
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined


TEMPLATE_ROOT = Path(__file__).resolve().parents[1] / "templates"
ROSTER_PATH = Path(__file__).resolve().parents[1] / "roster.yaml"
BLUEPRINT_PATH = Path(__file__).resolve().parents[1] / "blueprint.yaml"
SITE_VALUES_PATH = Path(__file__).resolve().parents[1] / "site-values.example.yaml"


def render(template: str, **context: object) -> dict:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_ROOT),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )
    environment.filters["yaml_scalar"] = json.dumps
    environment.filters["yaml_flow"] = json.dumps
    return yaml.safe_load(environment.get_template(template).render(**context))


def render_text(template: str, **context: object) -> str:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATE_ROOT),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )
    environment.filters["yaml_scalar"] = json.dumps
    environment.filters["yaml_flow"] = json.dumps
    return environment.get_template(template).render(**context)


def values() -> dict:
    return {
        "system": {"name": "raider"},
        "release": "trial-001",
        "architecture": {"target": "x86_64_v3", "binary_target": "x86_64"},
        "build": {
            "contexts": {
                "login": {
                    "node_type": "login",
                    "stages": [
                        "/unusable/login-stage",
                        "${WORKDIR}/cse-spack-stage/raider/trial-001/login",
                    ],
                },
                "compute": {
                    "node_type": "cpu_compute",
                    "stages": [
                        "/unusable/compute-stage",
                        "${WORKDIR}/cse-spack-stage/raider/trial-001/compute",
                    ],
                },
            }
        },
        "catalog_scopes": {"common": "scopes/common", "platform": None},
        "paths": {
            "install_tree": "/shared/cse/spack/opt",
            "source_cache": "/shared/cse/cache/source",
            "misc_cache": "/shared/cse/cache/misc",
            "views_root": "/views",
            "modules_root": "/modules",
        },
        "buildcache": {
            "name": "cse-test",
            "url": "file:///shared/cse/buildcache",
        },
        "shared": {
            "compiler": {
                "name": "gcc",
                "version": "12.5.0",
                "public_name": "init-GCC",
                "source": "build",
                "modules": [],
                "commands": {
                    "c": "gcc",
                    "cxx": "g++",
                    "fortran": "gfortran",
                },
                "build_with": {
                    "name": "gcc",
                    "version": "12.2.1",
                    "modules": ["PrgEnv-gnu/8.7.0", "gcc-native/12.3"],
                },
            },
            "mpi": {
                "name": "openmpi",
                "version": "4.1.8",
                "source": "build",
                "modules": [],
                "spec": (
                    "openmpi@4.1.8 fabrics=ucx schedulers=slurm +pmi "
                    "^ucx@1.18.0+thread_multiple ^slurm@23.02.7"
                ),
                "provider_constraint": (
                    "openmpi@4.1.8 fabrics=ucx schedulers=slurm +pmi"
                ),
                "commands": {
                    "c": "mpicc",
                    "cxx": "mpicxx",
                    "fortran": "mpifort",
                },
            },
            "catalog_scopes": {"compiler": "scopes/compilers/gcc/12.2.1"},
        },
        "platform": {
            "compiler": {
                "name": "aocc",
                "version": "4.1.0",
                "public_name": "init-AOCC",
                "source": "external",
                "modules": ["amd/aocc/4.1.0"],
                "commands": {
                    "c": "clang",
                    "cxx": "clang++",
                    "fortran": "flang",
                },
            },
            "mpi": {
                "name": "openmpi",
                "version": "4.1.8",
                "source": "build",
                "modules": [],
                "spec": (
                    "openmpi@4.1.8 fabrics=ucx schedulers=slurm +pmi "
                    "^ucx@1.18.0+thread_multiple ^slurm@23.02.7"
                ),
                "provider_constraint": (
                    "openmpi@4.1.8 fabrics=ucx schedulers=slurm +pmi"
                ),
                "commands": {
                    "c": "mpicc",
                    "cxx": "mpicxx",
                    "fortran": "mpifort",
                },
            },
            "catalog_scopes": {
                "compiler": "scopes/compilers/aocc/4.1.0",
                "runtime_compiler": None,
            },
        },
    }


def write_shared_surface_controls(workspace: Path) -> Path:
    shared_root = workspace / "configs" / "surfaces" / "shared"
    shared_root.mkdir(parents=True)
    compiler_config = shared_root / "compiler.yaml"
    compiler_config.write_text(
        "packages:\n"
        "  c:\n    prefer: [gcc@12.5.0+binutils]\n"
        "  cxx:\n    prefer: [gcc@12.5.0+binutils]\n"
        "  fortran:\n    prefer: [gcc@12.5.0+binutils]\n"
        "  gcc:\n    buildable: true\n",
        encoding="utf-8",
    )
    (shared_root / "toolchains.yaml").write_text(
        "toolchains:\n"
        "  cse_shared:\n"
        "    - {spec: '%c=gcc@12.5.0+binutils', when: '%c'}\n"
        "    - {spec: '%cxx=gcc@12.5.0+binutils', when: '%cxx'}\n"
        "    - {spec: '%fortran=gcc@12.5.0+binutils', when: '%fortran'}\n"
        "    - {spec: '%mpi=openmpi@4.1.8', when: '%mpi'}\n",
        encoding="utf-8",
    )
    return compiler_config


def copy_trial_package_overlay(workspace: Path, package: str) -> Path:
    shutil.copytree(
        TEMPLATE_ROOT / "package-repos", workspace / "package-repos", dirs_exist_ok=True
    )
    shutil.copyfile(
        TEMPLATE_ROOT / "scripts" / "verify-overlay-inputs.py",
        workspace / "scripts" / "verify-overlay-inputs.py",
    )
    return workspace / "package-repos" / "spack_repo" / "cse_trials" / "packages" / package



class ToolchainTemplateTests(unittest.TestCase):
    def test_compiler_front_doors_expose_the_selected_surface(self) -> None:
        test_values = values()

        shared = render_text(
            "modulefiles/cse/{{ values.shared.compiler.public_name }}.j2",
            values=test_values,
        )
        platform = render_text(
            "modulefiles/cse/{{ values.platform.compiler.public_name }}.j2",
            values=test_values,
        )

        self.assertIn("module load cse/gcc/12.5.0", shared)
        self.assertIn("set foundation /views/gcc/foundation", shared)
        self.assertIn("set modulebase /modules/gcc", shared)
        self.assertIn('setenv STACK_INIT_MODULE "cse/init-GCC"', shared)
        self.assertIn('setenv CSE_COMPILER "gcc"', shared)
        self.assertIn('setenv CSE_COMPILER_VERSION "12.5.0"', shared)
        self.assertIn('setenv CSE_CC "gcc"', shared)
        self.assertIn('setenv CSE_CXX "g++"', shared)
        self.assertIn('setenv CSE_FC "gfortran"', shared)
        self.assertIn("conflict cse/init-AOCC", shared)
        self.assertIn("another CSE release is already active", shared)
        self.assertIn("another CSE compiler surface is already active", shared)

        self.assertIn("module load amd/aocc/4.1.0", platform)
        self.assertIn("set foundation /views/aocc/foundation", platform)
        self.assertIn("set modulebase /modules/aocc", platform)
        self.assertIn("prepend-path MODULEPATH $modulebase/core", platform)
        self.assertIn('setenv STACK_INIT_MODULE "cse/init-AOCC"', platform)
        self.assertIn('setenv CSE_COMPILER "aocc"', platform)
        self.assertIn('setenv CSE_COMPILER_VERSION "4.1.0"', platform)
        self.assertIn('setenv CSE_CC "clang"', platform)
        self.assertIn("conflict cse/init-GCC", platform)
        self.assertNotIn("/views/gcc/foundation", platform)
        self.assertNotIn("/modules/gcc/core", platform)

    def test_workspace_readme_records_builder_selected_module_entrances(self) -> None:
        test_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))
        test_values["shared"]["compiler"]["public_name"] = "init-GCC"
        test_values["platform"]["compiler"]["public_name"] = "init-AOCC"
        roster = yaml.safe_load(ROSTER_PATH.read_text(encoding="utf-8"))

        readme = render_text(
            "README.md.j2", values=test_values, data={"roster": roster}
        )

        self.assertIn("trial release owner selects", readme)
        self.assertIn("shared compiler front door: `cse/init-GCC`", readme)
        self.assertIn("platform compiler front door: `cse/init-AOCC`", readme)
        self.assertIn("module load cse/init-GCC", readme)
        self.assertIn("module load Serial", readme)
        self.assertIn("package builds establish the selected", readme)
        self.assertIn("workspace `MPI` selector exposes", readme)
        self.assertIn("`mpifort`, `mpif90`, and `mpif77`", readme)
        self.assertIn("Launcher selection remains a", readme)
        self.assertIn("separate live site fact", readme)

    def test_lane_modules_require_the_matching_front_door_and_set_identity(self) -> None:
        test_values = values()
        test_values["platform"]["mpi"].update(
            {
                "name": "cray-mpich",
                "version": "9.1.0",
                "source": "external",
                "modules": ["PrgEnv-aocc/8.7.0", "cray-mpich/9.1.0"],
                "commands": {
                    "c": "cc",
                    "cxx": "CC",
                    "fortran": "ftn",
                },
            }
        )

        serial = render_text(
            "modulefiles/{{ values.platform.compiler.name }}/lanes/Serial.j2",
            values=test_values,
        )
        mpi = render_text(
            "modulefiles/{{ values.platform.compiler.name }}/lanes/MPI.j2",
            values=test_values,
        )

        self.assertIn("prereq cse/init-AOCC", serial)
        self.assertIn('setenv STACK_LANE "Serial"', serial)
        self.assertIn('setenv STACK_LANE_ID "serial"', serial)
        self.assertIn('setenv STACK_VIEW "/views/aocc/serial-modules"', serial)

        self.assertIn("prereq cse/init-AOCC", mpi)
        self.assertIn("prereq PrgEnv-aocc/8.7.0", mpi)
        self.assertIn("prereq cray-mpich/9.1.0", mpi)
        self.assertNotIn("module load PrgEnv-aocc/8.7.0", mpi)
        self.assertNotIn("module load cray-mpich/9.1.0", mpi)
        self.assertIn('setenv STACK_LANE "MPI"', mpi)
        self.assertIn('setenv STACK_LANE_ID "mpi-cray-mpich"', mpi)
        self.assertIn('setenv CSE_LANE "MPI"', mpi)
        self.assertIn('setenv CSE_MPI_PROVIDER "cray-mpich"', mpi)
        self.assertIn('setenv CSE_MPI_VERSION "9.1.0"', mpi)
        self.assertIn('setenv CSE_MPICC "cc"', mpi)
        self.assertIn('setenv CSE_MPICXX "CC"', mpi)
        self.assertIn('setenv CSE_MPIFC "ftn"', mpi)
        self.assertIn(
            'setenv STACK_VIEW "/views/aocc/mpi-cray-mpich-modules"', mpi
        )

    def test_cse_gcc_cray_mpi_lane_exposes_workspace_validation_interface(
        self,
    ) -> None:
        test_values = values()
        prefix = "/opt/cray/pe/mpich/9.1.0/ofi/gnu/12.3"
        test_values["shared"]["mpi"] = {
            "name": "cray-mpich",
            "version": "9.1.0",
            "source": "external",
            "modules": ["cray-mpich/9.1.0"],
            "commands": {"c": "cc", "cxx": "CC", "fortran": "ftn"},
            "spec": "cray-mpich@9.1.0",
            "provider_constraint": "cray-mpich@9.1.0",
            "consumer": {
                "status": "multi-node-validation-required",
                "interface": "vendor-wrapper",
                "wrapper_provider": "cray-mpich-simple-wrapper",
                "prefix": prefix,
                "wrappers": {
                    "c": f"{prefix}/bin/mpicc",
                    "cxx": f"{prefix}/bin/mpicxx",
                    "fortran": f"{prefix}/bin/mpifort",
                    "fortran90": f"{prefix}/bin/mpif90",
                    "fortran77": f"{prefix}/bin/mpif77",
                },
                "runtime_environment": {
                    "prepend_path": {
                        "LD_LIBRARY_PATH": ["/opt/cray/libfabric/2.3.1/lib64"]
                    }
                },
            },
        }

        mpi = render_text(
            "modulefiles/{{ values.shared.compiler.name }}/lanes/MPI.j2",
            values=test_values,
        )

        self.assertIn(
            'setenv STACK_MPI_INTERFACE "cray-mpich-simple-wrapper"', mpi
        )
        self.assertIn(
            'setenv STACK_MPI_INTERFACE_STATUS "multi-node-validation-required"',
            mpi,
        )
        self.assertIn(f'setenv STACK_MPI_PREFIX "{prefix}"', mpi)
        expected_variables = {
            "MPICC": f"{prefix}/bin/mpicc",
            "MPICXX": f"{prefix}/bin/mpicxx",
            "MPIFC": f"{prefix}/bin/mpifort",
            "MPIF90": f"{prefix}/bin/mpif90",
            "MPIF77": f"{prefix}/bin/mpif77",
            "MPICH_CC": "gcc",
            "MPICH_CXX": "g++",
            "MPICH_FC": "gfortran",
            "MPICH_F90": "gfortran",
            "MPICH_F77": "gfortran",
            "CSE_MPICC": f"{prefix}/bin/mpicc",
            "CSE_MPICXX": f"{prefix}/bin/mpicxx",
            "CSE_MPIFC": f"{prefix}/bin/mpifort",
        }
        for variable, value in expected_variables.items():
            self.assertIn(f'setenv {variable} "{value}"', mpi)
        self.assertIn(f'prepend-path PATH "{prefix}/bin"', mpi)
        self.assertIn(
            'prepend-path LD_LIBRARY_PATH "/opt/cray/libfabric/2.3.1/lib64"',
            mpi,
        )
        self.assertNotIn("setenv CC", mpi)
        self.assertNotIn("module load PrgEnv-gnu", mpi)
        self.assertNotIn("module load cray-mpich/9.1.0", mpi)
        self.assertNotIn("error ", mpi)

    def test_presentation_publish_is_exact_and_withholds_candidate_mpi(self) -> None:
        test_values = values()
        prefix = "/opt/cray/pe/mpich/9.1.0/ofi/gnu/12.3"
        test_values["workspace"] = {"role": "build"}
        test_values["permissions"] = {
            "group": "cse",
            "read": "group",
            "write": "group",
        }
        test_values["build_jobs"] = 16
        test_values["spack"] = {
            "source": "https://github.com/spack/spack.git",
            "version": "1.2.2",
            "tag": "v1.2.2",
            "commit": "abc123",
            "default_mode": "shared",
            "shared_root": "/tools/spack/1.2.2",
            "initial_root": "/tools/spack/1.2.2",
        }
        test_values["shared"]["mpi"] = {
            "name": "cray-mpich",
            "version": "9.1.0",
            "source": "external",
            "modules": ["cray-mpich/9.1.0"],
            "spec": "cray-mpich@9.1.0",
            "provider_constraint": "cray-mpich@9.1.0",
            "consumer": {
                "status": "multi-node-validation-required",
                "interface": "vendor-wrapper",
                "wrapper_provider": "cray-mpich-simple-wrapper",
                "prefix": prefix,
                "wrappers": {
                    "c": f"{prefix}/bin/mpicc",
                    "cxx": f"{prefix}/bin/mpicxx",
                    "fortran": f"{prefix}/bin/mpifort",
                    "fortran90": f"{prefix}/bin/mpif90",
                    "fortran77": f"{prefix}/bin/mpif77",
                },
                "runtime_environment": {"prepend_path": {}},
            },
        }

        launcher = render_text("cse-build.j2", values=test_values)
        syntax = subprocess.run(
            ["bash", "-n"],
            input=launcher,
            check=False,
            text=True,
            capture_output=True,
        )

        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        self.assertIn("publish-modules", launcher)
        self.assertNotIn("--include-unvalidated-mpi", launcher)
        self.assertIn('"cse/init-GCC"', launcher)
        self.assertIn('"gcc/lanes/Serial"', launcher)
        self.assertNotIn('"modulefiles/gcc/lanes/MPI"', launcher)
        self.assertIn(
            "withheld gcc/lanes/MPI: native multi-node validation is required",
            launcher,
        )
        self.assertIn(
            "presentation/mpi-consumer-candidates.yaml",
            launcher,
        )
        publish_calls = set(
            re.findall(
                r'publish_module_file \\\n\s+"([^"]+)" \\\n\s+"([^"]+)"',
                launcher,
            )
        )
        self.assertEqual(
            publish_calls,
            {
                ("modulefiles/cse/init-GCC", "cse/init-GCC"),
                ("modulefiles/gcc/lanes/Serial", "gcc/lanes/Serial"),
                ("modulefiles/cse/init-AOCC", "cse/init-AOCC"),
                ("modulefiles/aocc/lanes/Serial", "aocc/lanes/Serial"),
                ("modulefiles/aocc/lanes/MPI", "aocc/lanes/MPI"),
            },
        )

    def test_candidate_report_is_machine_readable_and_separate_from_spack(
        self,
    ) -> None:
        test_values = values()
        prefix = "/opt/cray/pe/mpich/9.1.0/ofi/gnu/12.3"
        test_values["shared"]["mpi"] = {
            "name": "cray-mpich",
            "version": "9.1.0",
            "source": "external",
            "modules": ["cray-mpich/9.1.0"],
            "spec": "cray-mpich@9.1.0",
            "provider_constraint": "cray-mpich@9.1.0",
            "consumer": {
                "status": "multi-node-validation-required",
                "interface": "vendor-wrapper",
                "wrapper_provider": "cray-mpich-simple-wrapper",
                "prefix": prefix,
                "wrappers": {
                    "c": f"{prefix}/bin/mpicc",
                    "cxx": f"{prefix}/bin/mpicxx",
                    "fortran": f"{prefix}/bin/mpifort",
                    "fortran90": f"{prefix}/bin/mpif90",
                    "fortran77": f"{prefix}/bin/mpif77",
                },
                "runtime_environment": {
                    "prepend_path": {
                        "LD_LIBRARY_PATH": ["/opt/cray/libfabric/2.3.1/lib64"]
                    }
                },
            },
        }

        report = render(
            "presentation/mpi-consumer-candidates.yaml.j2",
            values=test_values,
        )

        shared = report["surfaces"]["shared"]
        self.assertEqual(shared["compiler"]["front_door"], "cse/init-GCC")
        self.assertEqual(
            shared["consumer_candidate"]["presentation"],
            "workspace-validation-only",
        )
        self.assertEqual(shared["consumer_candidate"]["prefix"], prefix)
        self.assertEqual(
            shared["consumer_candidate"]["wrappers"]["c"],
            f"{prefix}/bin/mpicc",
        )
        self.assertIsNone(
            report["surfaces"]["platform"]["consumer_candidate"]
        )

    def test_publish_entrances_separately_preserves_existing_backing_and_legacy_files(self) -> None:
        test_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace, modules, views = root / "workspace", root / "modules", root / "views"
            test_values["paths"]["modules_root"] = str(modules)
            test_values["paths"]["views_root"] = str(views)
            for surface_name in ("shared", "platform"):
                surface = test_values[surface_name]
                compiler = surface["compiler"]["name"]
                public = surface["compiler"]["public_name"]
                mpi = "mpi-" + surface["mpi"]["name"]
                for relative in ("cse/" + public, compiler + "/lanes/Serial", compiler + "/lanes/MPI"):
                    source = workspace / "modulefiles" / relative
                    source.parent.mkdir(parents=True, exist_ok=True)
                    source.write_text("#%Module1.0\n# refreshed " + relative + "\n")
                (views / compiler / "foundation").mkdir(parents=True)
                for lane in ("core", "common", "serial", mpi):
                    (modules / compiler / lane).mkdir(parents=True)
                for provider, relative in (
                    (surface["compiler"], "compiler/cse/" + compiler),
                    (surface["mpi"], mpi + "-provider/cse/" + surface["mpi"]["name"]),
                ):
                    if provider["source"] == "build":
                        target = modules / compiler / relative / provider["version"]
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text("#%Module1.0\n# installed provider\n")
            legacy = modules / "cse" / test_values["shared"]["compiler"]["public_name"]
            legacy.parent.mkdir(parents=True)
            legacy.write_text("#%Module1.0\n# retained old entrance\n")
            package = modules / test_values["shared"]["compiler"]["name"] / "serial/accepted/1.0"
            package.parent.mkdir(parents=True)
            package.write_text("#%Module1.0\n# retained package\n")
            retained = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (legacy, package)}
            (workspace / "scripts").mkdir()
            for name in ("workspace-output-tracker.py", "workspace_output_tracker.py"):
                shutil.copyfile(TEMPLATE_ROOT / "scripts" / name, workspace / "scripts" / name)
            launcher = render_text("cse-build.j2", values=test_values)
            publisher = launcher.split("publish_module_file() {", 1)[1].split("\n# Full validation belongs to finite work.", 1)[0]
            result = subprocess.run(
                ["bash", "-c", "set -e\nfail() { printf '%s\\n' \"$*\" >&2; exit 1; }\n"
                 "note() { printf '%s\\n' \"$*\"; }\nverify_locks() { :; }\n"
                 'CSE_ENVIRONMENTS=(gcc/core aocc/core)\ncheck_foundation_view() { echo "foundation $*"; }\n'
                 "cse_start_output_tracking() { :; }\n"
                 "publish_module_file() {" + publisher + "\npublish_presentation_modules\n"],
                env=dict(os.environ, CSE_WORKSPACE_ROOT=str(workspace), CSE_MODULES_ROOT=str(modules)),
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            for surface_name in ("shared", "platform"):
                surface = test_values[surface_name]
                relative = "cse/" + surface["compiler"]["public_name"]
                self.assertEqual((modules / "entrances" / relative).read_bytes(),
                                 (workspace / "modulefiles" / relative).read_bytes())
                self.assertTrue((modules / surface["compiler"]["name"] / "lanes/Serial").is_file())
            self.assertEqual(retained, {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in retained})
            self.assertIn("foundation gcc/core publish", result.stdout)
            self.assertIn("foundation aocc/core publish", result.stdout)
            self.assertIn('module use "' + str(modules / "entrances") + '"', result.stdout)

    def test_build_sourced_mpi_selectors_are_ready_for_presentation(self) -> None:
        site_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))

        launcher = render_text("cse-build.j2", values=site_values)

        self.assertIn('"modulefiles/gcc/lanes/MPI"', launcher)
        self.assertIn('"gcc/lanes/MPI"', launcher)
        self.assertIn('"modulefiles/aocc/lanes/MPI"', launcher)
        self.assertIn('"aocc/lanes/MPI"', launcher)
        self.assertNotIn("native multi-node validation is required", launcher)
        publish_calls = set(
            re.findall(
                r'publish_module_file \\\n\s+"([^"]+)" \\\n\s+"([^"]+)"',
                launcher,
            )
        )
        self.assertEqual(
            publish_calls,
            {
                ("modulefiles/cse/GCC", "cse/GCC"),
                ("modulefiles/gcc/lanes/Serial", "gcc/lanes/Serial"),
                ("modulefiles/cse/AOCC", "cse/AOCC"),
                ("modulefiles/aocc/lanes/Serial", "aocc/lanes/Serial"),
                ("modulefiles/gcc/lanes/MPI", "gcc/lanes/MPI"),
                ("modulefiles/aocc/lanes/MPI", "aocc/lanes/MPI"),
            },
        )

    def test_consumer_metadata_cannot_change_any_spack_environment_input(
        self,
    ) -> None:
        before = values()
        before["shared"]["mpi"].update(
            {
                "name": "cray-mpich",
                "version": "9.1.0",
                "source": "external",
                "modules": ["cray-mpich/9.1.0"],
                "spec": "cray-mpich@9.1.0",
                "provider_constraint": "cray-mpich@9.1.0",
            }
        )
        before["shared"]["catalog_scopes"]["mpi"] = (
            "scopes/mpi/cray-mpich/9.1.0/gcc-12.3"
        )
        after = copy.deepcopy(before)
        after["shared"]["mpi"]["consumer"] = {
            "status": "multi-node-validation-required",
            "interface": "vendor-wrapper",
            "wrapper_provider": "cray-mpich-simple-wrapper",
            "prefix": "/opt/cray/pe/mpich/9.1.0/ofi/gnu/12.3",
            "wrappers": {},
            "runtime_environment": {"prepend_path": {}},
        }
        roster = {
            "specs": {
                "foundation": ["zlib@1.3.1"],
                "build_tools": ["cmake@3.31.12"],
                "mpi": ["hdf5@2.1.0+mpi"],
            }
        }

        def mpi_environment(test_values: dict) -> str:
            return render_text(
                "environments/{{ values.shared.compiler.name }}/mpi-{{ values.shared.mpi.name }}/spack.yaml.j2",
                values=test_values,
                data={"roster": roster},
            )

        self.assertEqual(mpi_environment(before), mpi_environment(after))

    def test_generated_cache_permission_shell_is_syntax_valid(self) -> None:
        site_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))
        for template in (
            "cse-build.j2",
            "env/share-generated-permissions.sh.j2",
            "env/workspace-shell.rc.j2",
        ):
            with self.subTest(template=template):
                result = subprocess.run(
                    ["bash", "-n"],
                    input=render_text(template, values=site_values),
                    check=False,
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_blueprint_declares_shared_workspace_access_contract(self) -> None:
        blueprint = yaml.safe_load(BLUEPRINT_PATH.read_text(encoding="utf-8"))
        self.assertTrue(blueprint["apply_workspace_permissions"])
        self.assertIn("configs/common/config.yaml", blueprint["control_files"])
        self.assertIn(
            "env/share-generated-permissions.sh", blueprint["control_files"]
        )
        self.assertEqual(
            blueprint["control_trees"], ["modulefiles", "presentation"]
        )
        self.assertIn("paths.misc_cache", blueprint["required_values"])
        for surface in ("shared", "platform"):
            for provider in ("compiler", "mpi"):
                for language in ("c", "cxx", "fortran"):
                    self.assertIn(
                        f"{surface}.{provider}.commands.{language}",
                        blueprint["required_values"],
                    )
        self.assertEqual(
            blueprint["allowed_values"]["permissions.read"],
            ["group", "world"],
        )
        self.assertEqual(
            blueprint["allowed_values"]["permissions.write"],
            ["user", "group"],
        )
        handoff = (TEMPLATE_ROOT / "BUILDER-HANDOFF.md.j2").read_text(
            encoding="utf-8"
        )
        self.assertIn("default `tcsh` login", handoff)
        self.assertIn("`catalog/profile.yaml`", handoff)

    def test_shared_permission_contract_names_every_handoff_surface(self) -> None:
        site_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))
        helper = render_text(
            "env/share-generated-permissions.sh.j2", values=site_values
        )
        launcher = render_text("cse-build.j2", values=site_values)

        for shared_surface in (
            "CSE_BUILD_WORKSPACE",
            "CSE_INSTALL_TREE_ROOT",
            "SPACK_MISC_CACHE_PATH",
            "CSE_SHARED_SOURCE_CACHE_ROOT",
            "CSE_VIEWS_ROOT",
            "CSE_MODULES_ROOT",
            "CSE_BUILDCACHE_ROOT",
        ):
            with self.subTest(shared_surface=shared_surface):
                self.assertIn(shared_surface, helper)
                self.assertIn(shared_surface, launcher)

        roster = yaml.safe_load(ROSTER_PATH.read_text(encoding="utf-8"))
        packages = render(
            "configs/common/packages.yaml.j2",
            values=site_values,
            data={"roster": roster},
        )
        self.assertEqual(
            packages["packages"]["all"]["permissions"],
            {"read": "group", "write": "group", "group": "cse"},
        )

    def test_publication_workspace_keeps_cse_group_write_and_world_read(self) -> None:
        publication_values = yaml.safe_load(
            SITE_VALUES_PATH.read_text(encoding="utf-8")
        )
        publication_values["workspace"]["role"] = "publish"
        publication_values["permissions"] = {
            "group": "cse",
            "read": "world",
            "write": "group",
        }

        launcher = render_text("cse-build.j2", values=publication_values)
        shell_rc = render_text("env/workspace-shell.rc.j2", values=publication_values)
        build_env = render_text("env/setup-build-env.sh.j2", values=publication_values)
        roster = yaml.safe_load(ROSTER_PATH.read_text(encoding="utf-8"))
        packages = render(
            "configs/common/packages.yaml.j2",
            values=publication_values,
            data={"roster": roster},
        )

        self.assertNotIn("cse_normalize_shared_generated_content", launcher)
        self.assertNotIn("cse_normalize_shared_generated_content", shell_rc)
        self.assertIn("umask 0002", build_env)
        self.assertNotIn("umask 0007", build_env)
        self.assertEqual(
            packages["packages"]["all"]["permissions"],
            {"read": "world", "write": "group", "group": "cse"},
        )

    @unittest.skipUnless(shutil.which("tcsh"), "tcsh is not installed")
    def test_cse_build_runs_directly_from_tcsh(self) -> None:
        rendered = render_text(
            "cse-build.j2",
            values=yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8")),
        )
        with tempfile.TemporaryDirectory() as temporary:
            launcher = Path(temporary) / "cse-build"
            launcher.write_text(rendered, encoding="utf-8")
            launcher.chmod(0o770)
            result = subprocess.run(
                [
                    shutil.which("tcsh") or "tcsh",
                    "-f",
                    "-c",
                    f"{shlex.quote(str(launcher))} login --help",
                ],
                check=False,
                text=True,
                capture_output=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: ./cse-build", result.stdout)

    @unittest.skipUnless(shutil.which("tcsh"), "tcsh is not installed")
    def test_cse_build_iteration_skips_cache_repair_and_batches_share_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            workspace = root / "workspace"
            spack_root = root / "shared-spack"
            builder_home = root / "builder-home"
            workdir = root / "work"
            misc_cache = root / "shared-misc"
            source_cache = root / "shared-source"
            views_root = root / "shared-views"
            modules_root = root / "shared-modules"
            buildcache_root = root / "shared-buildcache"
            install_tree = root / "shared-install"
            builder_user = pwd.getpwuid(os.getuid()).pw_name
            workspace.mkdir()
            builder_home.mkdir()
            workdir.mkdir()

            (spack_root / "bin").mkdir(parents=True)
            (spack_root / "share" / "spack").mkdir(parents=True)
            fake_spack = spack_root / "bin" / "spack"
            fake_spack.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "if [ -n \"${CSE_TEST_TRACE:-}\" ]; then printf '%s\\n' \"$*\" >>\"$CSE_TEST_TRACE\"; fi\n"
                "if [ -n \"${SPACK_MISC_CACHE_PATH:-}\" ]; then\n"
                "  mkdir -p \"$SPACK_MISC_CACHE_PATH/concretization\"\n"
                "  chmod 0700 \"$SPACK_MISC_CACHE_PATH/concretization\"\n"
                "  printf '{}\\n' >\"$SPACK_MISC_CACHE_PATH/concretization/new.json\"\n"
                "  chmod 0600 \"$SPACK_MISC_CACHE_PATH/concretization/new.json\"\n"
                "fi\n"
                "if [ \"${1:-}\" = --version ]; then\n"
                "  printf '1.2.2\\n'\n"
                "elif [ \"${1:-}\" = python ]; then\n"
                "  exit \"${CSE_TEST_PYTHON_STATUS:-0}\"\n"
                "elif [ \"${1:-}\" = config ]; then\n"
                "  exit 0\n"
                "elif [ \"${1:-}\" = -e ] && [ \"${3:-}\" = config ]; then\n"
                "  printf 'workspace include active %s/configs/common\\n' \"$CSE_BUILD_WORKSPACE\"\n"
                "else\n"
                "  exit 0\n"
                "fi\n",
                encoding="utf-8",
            )
            fake_spack.chmod(0o755)
            (spack_root / "share" / "spack" / "setup-env.sh").write_text(
                'export PATH="$SPACK_ROOT/bin:$PATH"\n',
                encoding="utf-8",
            )
            subprocess.run(
                ["git", "init", "-q", str(spack_root)],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(spack_root), "config", "user.name", "Test Builder"],
                check=True,
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(spack_root),
                    "config",
                    "user.email",
                    "test@example.invalid",
                ],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(spack_root), "add", "."],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(spack_root), "commit", "-qm", "fixture"],
                check=True,
            )
            commit = subprocess.run(
                ["git", "-C", str(spack_root), "rev-parse", "HEAD"],
                check=True,
                text=True,
                capture_output=True,
            ).stdout.strip()
            subprocess.run(
                ["git", "-C", str(spack_root), "tag", "v1.2.2"],
                check=True,
            )
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(spack_root),
                    "remote",
                    "add",
                    "origin",
                    "https://example.invalid/spack.git",
                ],
                check=True,
            )

            test_values = {
                **values(),
                "paths": {
                    **values()["paths"],
                    "install_tree": str(install_tree),
                    "source_cache": str(source_cache),
                    "misc_cache": str(misc_cache),
                    "views_root": str(views_root),
                    "modules_root": str(modules_root),
                },
                "buildcache": {
                    "name": "cse-test",
                    "url": buildcache_root.as_uri(),
                },
                "build_jobs": 16,
                "system": {"name": "raider"},
                "release": "trial-001",
                "workspace": {"role": "build"},
                "permissions": {
                    "group": grp.getgrgid(os.getgid()).gr_name,
                    "read": "group",
                    "write": "group",
                },
                "spack": {
                    "source": "https://example.invalid/spack.git",
                    "version": "1.2.2",
                    "tag": "v1.2.2",
                    "commit": commit,
                    "default_mode": "shared",
                    "shared_root": str(spack_root),
                    "initial_root": str(spack_root),
                },
            }
            launcher = workspace / "cse-build"
            launcher.write_text(
                render_text("cse-build.j2", values=test_values),
                encoding="utf-8",
            )
            launcher.chmod(0o770)
            (workspace / "workspace-manifest.yaml").write_text(
                "schema_version: 1\n",
                encoding="utf-8",
            )
            (workspace / "configs" / "common").mkdir(parents=True)
            (workspace / "configs" / "common" / "config.yaml").write_text(
                "config:\n  misc_cache: ${SPACK_MISC_CACHE_PATH}\n",
                encoding="utf-8",
            )
            (workspace / "scripts").mkdir()
            (workspace / "scripts" / "verify-lockfiles.py").write_text(
                "# fake verifier\n",
                encoding="utf-8",
            )
            for helper in ('workspace-build.py', 'workspace-overlay.py', 'overlay-recovery.py', 'workspace-permissions.py', 'workspace-output-tracker.py', 'workspace_output_tracker.py', 'verify-workspace-inputs.py'):
                shutil.copyfile(TEMPLATE_ROOT / 'scripts' / helper, workspace / 'scripts' / helper)
            copy_trial_package_overlay(workspace, "cce")
            cache_key = subprocess.check_output(
                [sys.executable, str(workspace / "scripts" / "verify-overlay-inputs.py"), "--cache-key"],
                text=True,
            ).strip()
            provider_cache = misc_cache / (builder_user + "-overlay-" + cache_key) / "providers"
            provider_cache.mkdir(parents=True)
            provider_cache.chmod(0o700)
            provider_index = provider_cache / "providers.json"
            provider_index.write_text("{}\n", encoding="utf-8")
            provider_index.chmod(0o600)
            env_dir = workspace / "env"
            env_dir.mkdir()
            (env_dir / "share-generated-permissions.sh").write_text(
                render_text(
                    "env/share-generated-permissions.sh.j2", values=test_values
                ),
                encoding="utf-8",
            )
            (env_dir / "select-build-context.sh").write_text(
                render_text("env/select-build-context.sh.j2", values=test_values),
                encoding="utf-8",
            )
            (env_dir / "prepare-module-state.sh").write_text(
                "cse_prepare_module_state() { :; }\n",
                encoding="utf-8",
            )
            (env_dir / "setup-build-env.sh").write_text(
                render_text("env/setup-build-env.sh.j2", values=test_values),
                encoding="utf-8",
            )

            generated_artifacts = []
            for generated_root in (
                workspace / "reports",
                source_cache,
                views_root,
                modules_root,
                buildcache_root,
            ):
                generated_root.mkdir(parents=True)
                generated_file = generated_root / "generated.json"
                generated_file.write_text("{}\n", encoding="utf-8")
                generated_file.chmod(0o600)
                # Reproduce the reported recursive chmod 660: directories lose
                # search permission even for their owner.
                generated_root.chmod(0o660)
                generated_artifacts.append((generated_root, generated_file))
            generated_executable = workspace / "reports" / "generated.sh"
            generated_executable.parent.chmod(0o700)
            generated_executable.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            generated_executable.chmod(0o700)
            generated_executable.parent.chmod(0o660)

            for path in sorted(spack_root.rglob("*"), reverse=True):
                path.chmod(0o550 if path.is_dir() or os.access(path, os.X_OK) else 0o440)
            spack_root.chmod(0o550)

            # The entire launcher plus prepared RC must enter/exit without
            # traversing generated descendants or spawning all-scope checks.
            (env_dir / "workspace-shell.rc").write_text(
                render_text("env/workspace-shell.rc.j2", values=test_values))
            trace = root / "spack-calls"
            shell_result = subprocess.run(
                ["bash", str(workspace / "cse-build"), "login", "shell", "--spack-mode", "shared"],
                input="exit\n", text=True, capture_output=True,
                env={"HOME": str(builder_home), "USER": builder_user, "WORKDIR": str(workdir),
                     "PATH": os.environ["PATH"], "CSE_TEST_TRACE": str(trace), "HISTFILE": "/dev/null"},
            )
            self.assertEqual(shell_result.returncode, 0, shell_result.stderr)
            self.assertEqual(trace.read_text().splitlines(), ["--version"])
            self.assertEqual(stat.S_IMODE((source_cache / "generated.json").stat().st_mode), 0o600)

            result = subprocess.run(
                [
                    shutil.which("tcsh") or "tcsh",
                    "-f",
                    "-c",
                    f"cd {shlex.quote(str(workspace))} && "
                    "./cse-build login status --spack-mode shared",
                ],
                check=False,
                text=True,
                capture_output=True,
                env={
                    "HOME": str(builder_home),
                    "USER": builder_user,
                    "WORKDIR": str(workdir),
                    "PATH": os.environ["PATH"],
                },
            )
            home_entries = list(builder_home.iterdir())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(stat.S_IMODE((source_cache / "generated.json").stat().st_mode), 0o600,
                             "status recursively repaired generated outputs")
            iteration_env = {
                "HOME": str(builder_home), "USER": builder_user, "WORKDIR": str(workdir),
                "PATH": os.environ["PATH"],
            }
            live_recipe = workspace / "package-repos/spack_repo/cse_trials/packages/cce/package.py"
            live_recipe.chmod(0o600)
            preview = subprocess.run(
                ["bash", str(launcher), "login", "overlay", "reconcile", "--package", "cce", "--dry-run"],
                text=True, capture_output=True, env=iteration_env,
            )
            self.assertEqual(preview.returncode, 0, preview.stderr)
            self.assertEqual(stat.S_IMODE(live_recipe.stat().st_mode), 0o600,
                             "dry-run repaired live recipe permissions")
            for action in (
                ["concretize", "--environment", test_values["platform"]["compiler"]["name"] + "/serial", "--reconcretize"],
                ["overlay", "status"],
                ["overlay", "reconcile", "--package", "hdf5"],
            ):
                with self.subTest(action=action):
                    iteration = subprocess.run(
                        ["bash", str(launcher), "login", *action],
                        text=True, capture_output=True, env=iteration_env,
                    )
                    self.assertEqual(iteration.returncode, 0, iteration.stderr)
                    self.assertEqual(stat.S_IMODE((source_cache / "generated.json").stat().st_mode), 0o600,
                                     "iteration recursively repaired generated outputs")
            failed_reconcile = subprocess.run(
                ["bash", str(launcher), "login", "overlay", "reconcile", "--package", "hdf5"],
                text=True, capture_output=True, env={**iteration_env, "CSE_TEST_PYTHON_STATUS": "7"},
            )
            self.assertEqual(failed_reconcile.returncode, 7, failed_reconcile.stderr)
            self.assertEqual(stat.S_IMODE(live_recipe.stat().st_mode), 0o600,
                             "an action with no recorded writes repaired old recipe permissions")
            self.assertEqual(stat.S_IMODE((source_cache / "generated.json").stat().st_mode), 0o600)
            for surface in (test_values["shared"], test_values["platform"]):
                for lane in ("core", "common", "serial", "mpi-" + surface["mpi"]["name"]):
                    environment = workspace / "environments" / surface["compiler"]["name"] / lane
                    environment.mkdir(parents=True, exist_ok=True)
                    (environment / "spack.lock").write_text("{}")
            release_check = subprocess.run(
                ["bash", str(launcher), "login", "verify"],
                text=True, capture_output=True, env=iteration_env,
            )
            self.assertNotEqual(release_check.returncode, 0)
            self.assertIn("restricted group contract", release_check.stderr)
            self.assertEqual(stat.S_IMODE((source_cache / "generated.json").stat().st_mode), 0o600)
            fetched = subprocess.run(
                ["bash", str(launcher), "login", "fetch"],
                text=True, capture_output=True, env=iteration_env,
            )
            self.assertEqual(fetched.returncode, 0, fetched.stderr)
            self.assertEqual(stat.S_IMODE((source_cache / "generated.json").stat().st_mode), 0o600,
                             "batch completion repaired an unrecorded old cache output")
            handoff = subprocess.run(
                ["bash", str(launcher), "login", "permissions"],
                text=True, capture_output=True, env=iteration_env,
            )
            self.assertEqual(handoff.returncode, 0, handoff.stderr)
            concretization_cache = provider_cache.parent / "concretization"
            concretization_index = concretization_cache / "new.json"
            provider_cache_mode = stat.S_IMODE(provider_cache.stat().st_mode)
            provider_index_mode = stat.S_IMODE(provider_index.stat().st_mode)
            concretization_cache_mode = stat.S_IMODE(
                concretization_cache.stat().st_mode
            )
            concretization_index_mode = stat.S_IMODE(
                concretization_index.stat().st_mode
            )
            generated_modes = [
                (
                    stat.S_IMODE(directory.stat().st_mode),
                    stat.S_IMODE(generated_file.stat().st_mode),
                )
                for directory, generated_file in generated_artifacts
            ]
            generated_executable_mode = stat.S_IMODE(
                generated_executable.stat().st_mode
            )

        # macOS may preserve or clear setgid depending on execution permissions.
        # Both cases must retain the complete owner/group traversal permissions.
        expected_directory_modes = {0o770, 0o2770} if sys.platform == "darwin" else {0o2770}
        self.assertIn("Node context: login (login)", result.stdout)
        self.assertIn("Concrete locks: 0/8", result.stdout)
        self.assertEqual(home_entries, [])
        self.assertIn(provider_cache_mode, expected_directory_modes)
        self.assertEqual(provider_index_mode, 0o660)
        self.assertIn(concretization_cache_mode, expected_directory_modes)
        self.assertEqual(concretization_index_mode, 0o660)
        for directory_mode, file_mode in generated_modes:
            self.assertIn(directory_mode, expected_directory_modes)
            self.assertEqual(file_mode, 0o660)
        self.assertEqual(generated_executable_mode, 0o770)

    def test_gcc_groups_bind_the_managed_producer_with_a_conditional_toolchain(
        self,
    ) -> None:
        test_values = values()
        roster = {
            "specs": {
                "foundation": ["zlib@1.3.1"],
                "core": ["cmake@3.31.12"],
                "core_independent": ["miniforge3@26.9.4-1"],
                "build_tools": ["cmake@3.31.12"],
            }
        }

        core = render(
            "environments/{{ values.shared.compiler.name }}/core/spack.yaml.j2",
            values=test_values,
            data={"roster": roster},
        )
        payload = render(
            "_partials/payload-spack.yaml.j2",
            values=test_values,
            data={"roster": roster},
            surface_key="shared",
            surface=test_values["shared"],
            environment_kind="serial",
            environment_name="serial",
            payload_specs=["hdf5@2.1.0~mpi"],
            payload_constraint="target=x86_64_v3 %gcc@12.5.0",
        )

        for rendered in (core, payload):
            groups = {
                entry["group"]: entry for entry in rendered["spack"]["specs"]
            }
            compiler_spec = groups["compiler"]["specs"][0]
            self.assertIn("+binutils", compiler_spec)

        core_groups = {
            entry["group"]: entry for entry in core["spack"]["specs"]
        }
        for group in ("foundation", "core"):
            compiler_constraint = core_groups[group]["specs"][0]["matrix"][1][0]
            self.assertEqual(
                compiler_constraint, "target=x86_64_v3 %cse_shared"
            )
            self.assertIn("compiler", core_groups[group]["needs"])

        payload_groups = {
            entry["group"]: entry for entry in payload["spack"]["specs"]
        }
        for group in ("foundation", "build-tools"):
            compiler_constraint = payload_groups[group]["specs"][0]["matrix"][1][0]
            self.assertEqual(
                compiler_constraint, "target=x86_64_v3 %cse_shared"
            )
            self.assertIn("compiler", payload_groups[group]["needs"])
        self.assertEqual(
            payload_groups["payload"]["specs"][0]["matrix"][1],
            ["%cse_shared"],
        )
        self.assertIn("compiler", payload_groups["payload"]["needs"])

    def test_shared_toolchain_binds_languages_and_mpi_conditionally(self) -> None:
        rendered = render(
            "configs/surfaces/shared/toolchains.yaml.j2", values=values()
        )

        self.assertEqual(
            rendered["toolchains"]["cse_shared"],
            [
                {"spec": "%c=gcc@12.5.0+binutils", "when": "%c"},
                {"spec": "%cxx=gcc@12.5.0+binutils", "when": "%cxx"},
                {
                    "spec": "%fortran=gcc@12.5.0+binutils",
                    "when": "%fortran",
                },
                {"spec": "%mpi=openmpi@4.1.8", "when": "%mpi"},
            ],
        )

    def test_shared_toolchain_binds_an_external_cray_mpi_surface(self) -> None:
        test_values = values()
        test_values["shared"]["mpi"].update(
            {
                "name": "cray-mpich",
                "version": "9.0.1",
                "source": "external",
                "modules": ["cray-mpich/9.0.1"],
                "spec": "cray-mpich@9.0.1",
                "provider_constraint": "cray-mpich@9.0.1",
            }
        )
        test_values["shared"]["catalog_scopes"]["mpi"] = (
            "scopes/mpi/cray-mpich/9.0.1/gcc/12.5.0"
        )

        toolchain = render(
            "configs/surfaces/shared/toolchains.yaml.j2", values=test_values
        )
        payload = render(
            "_partials/payload-spack.yaml.j2",
            values=test_values,
            data={
                "roster": {
                    "specs": {
                        "foundation": ["zlib@1.3.1"],
                        "build_tools": ["cmake@3.31.12"],
                    }
                }
            },
            surface_key="shared",
            surface=test_values["shared"],
            environment_kind="mpi",
            environment_name="mpi-cray-mpich",
            payload_specs=["hdf5@2.1.0+mpi"],
        )

        self.assertIn(
            {"spec": "%mpi=cray-mpich@9.0.1", "when": "%mpi"},
            toolchain["toolchains"]["cse_shared"],
        )
        groups = {entry["group"]: entry for entry in payload["spack"]["specs"]}
        self.assertNotIn("mpi", groups)
        self.assertEqual(
            groups["payload"]["specs"][0]["matrix"][1], ["%cse_shared"]
        )
        self.assertIn(
            "../../../catalog/scopes/mpi/cray-mpich/9.0.1/gcc/12.5.0",
            payload["spack"]["include:"],
        )

    def test_only_shared_surface_resolves_new_locks_without_reusing_old_dags(
        self,
    ) -> None:
        test_values = values()
        common = render("configs/common/concretizer.yaml.j2", values=test_values)
        shared = render(
            "environments/{{ values.shared.compiler.name }}/core/spack.yaml.j2",
            values=test_values,
            data={
                "roster": {
                    "specs": {
                        "foundation": ["zlib@1.3.1"],
                        "core": ["cmake@3.31.12"],
                        "core_independent": [],
                    }
                }
            },
        )
        platform = render(
            "_partials/payload-spack.yaml.j2",
            values=test_values,
            data={
                "roster": {
                    "specs": {
                        "foundation": ["zlib@1.3.1"],
                        "build_tools": ["cmake@3.31.12"],
                    }
                }
            },
            surface_key="platform",
            surface=test_values["platform"],
            environment_kind="serial",
            environment_name="serial",
            payload_specs=["hdf5@2.1.0~mpi"],
        )

        self.assertEqual(common["concretizer"], {"unify": False, "reuse": True})
        self.assertEqual(
            shared["spack"]["concretizer"], {"unify": False, "reuse": False}
        )
        self.assertNotIn("concretizer", platform["spack"])

    def test_common_package_policy_uses_system_glibc_for_iconv(self) -> None:
        rendered = render(
            "configs/common/packages.yaml.j2",
            values={
                "architecture": {
                    "target": "x86_64_v3",
                    "binary_target": "x86_64",
                },
                "permissions": {
                    "read": "group",
                    "write": "group",
                    "group": "cse",
                },
            },
            data={"roster": {"cmake": {"build_default": "3.31.12"}}},
        )

        self.assertEqual(rendered["packages"]["iconv"]["require"], ["glibc"])

    def test_mutable_spack_misc_cache_uses_the_prepared_shared_path(self) -> None:
        rendered = render(
            "configs/common/config.yaml.j2",
            values={
                "paths": {
                    "install_tree": "/shared/cse/spack/opt",
                    "source_cache": "/shared/cse/cache/source",
                    "misc_cache": "/shared/cse/cache/misc",
                },
                "build_jobs": 16,
            },
        )

        self.assertEqual(
            rendered["config"]["source_cache"],
            "/shared/cse/cache/source",
        )
        self.assertEqual(
            rendered["config"]["misc_cache"],
            "${SPACK_MISC_CACHE_PATH}",
        )
        site_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))
        setup = render_text("env/setup-build-env.sh.j2", values=site_values)
        self.assertIn(
            "CSE_SHARED_MISC_CACHE_ROOT="
            '"/shared/cse/initial-conversion-trials/restricted/cache/misc"',
            setup,
        )

    def test_common_package_policy_enables_standard_boost_libraries(self) -> None:
        rendered = render(
            "configs/common/packages.yaml.j2",
            values={
                "architecture": {
                    "target": "x86_64_v3",
                    "binary_target": "x86_64",
                },
                "permissions": {
                    "read": "group",
                    "write": "group",
                    "group": "cse",
                },
            },
            data={"roster": {"cmake": {"build_default": "3.31.12"}}},
        )

        requirement = rendered["packages"]["boost"]["require"]
        self.assertEqual(len(requirement), 2)
        for library in ("filesystem", "iostreams", "program_options", "system"):
            self.assertIn(f"+{library}", requirement[0])
        self.assertEqual(
            requirement[1],
            {"spec": "^python@3.12.13", "when": "+mpi"},
        )
        self.assertEqual(
            rendered["packages"]["xcb-proto"]["require"],
            ["^python@3.12.13"],
        )
        self.assertEqual(rendered["packages"]["python"]["require"], ["+ssl"])
        for virtual in ("blas", "lapack"):
            self.assertEqual(
                rendered["packages"][virtual]["require"],
                ["netlib-lapack@3.12.1"],
            )

    def test_roster_binds_implicit_python_and_dakota_producers(self) -> None:
        roster = yaml.safe_load(ROSTER_PATH.read_text(encoding="utf-8"))

        self.assertIn("ninja ^python@3.12.13", roster["specs"]["core"])
        for spec in roster["specs"]["mpi"]:
            if spec.startswith("boost@"):
                self.assertIn("+mpi", spec)
        for spec in roster["specs"]["mpi"]:
            if not spec.startswith("dakota@"):
                continue
            self.assertIn("+python", spec)
            self.assertIn("^python@3.12.13", spec)
            self.assertIn("^netlib-lapack@3.12.1", spec)
            self.assertIn("^boost@1.90.0+mpi", spec)

        self.assertEqual(
            len([spec for spec in roster["specs"]["mpi"] if spec.startswith("dakota@")]),
            2,
        )

    def test_package_names_and_provider_loads_use_the_cse_namespace(self) -> None:
        test_values = values()
        roster = yaml.safe_load(ROSTER_PATH.read_text(encoding="utf-8"))
        for surface in ("shared", "platform"):
            compiler = "{{ values." + surface + ".compiler.name }}"
            mpi = "mpi-{{ values." + surface + ".mpi.name }}"
            for kind in ("core", "common", "serial", mpi):
                with self.subTest(surface=surface, kind=kind):
                    modules = render(
                        "configs/environments/" + compiler + "/" + kind + "/modules.yaml.j2",
                        values=test_values,
                        data={"roster": roster},
                    )["modules"]
                    for name, settings in modules.items():
                        if name == "prefix_inspections":
                            continue
                        projections = settings["tcl"]["projections"]
                        self.assertTrue(all(p.startswith("cse/") for p in projections.values()))
                    self.assertEqual(
                        modules["default"]["tcl"]["all"]["conflict"], ["cse/{name}"]
                    )
                    if kind != "core":
                        self.assertEqual(
                            modules["default"]["tcl"]["projections"]["netcdf-cxx4"],
                            "cse/{name}/{version}-netcdf{^netcdf-c.version}-hdf5{^hdf5.version}",
                        )

        entrance = render_text(
            "modulefiles/cse/{{ values.shared.compiler.public_name }}.j2", values=test_values
        )
        mpi_lane = render_text(
            "modulefiles/{{ values.shared.compiler.name }}/lanes/MPI.j2", values=test_values
        )
        self.assertIn("module load cse/gcc/12.5.0", entrance)
        self.assertIn("module load cse/openmpi/4.1.8", mpi_lane)
        self.assertNotIn("module load gcc/12.5.0", entrance)
        self.assertNotIn("module load openmpi/4.1.8", mpi_lane)
        launcher_values = yaml.safe_load(SITE_VALUES_PATH.read_text(encoding="utf-8"))
        launcher_values["paths"]["modules_root"] = "/modules"
        launcher = render_text("cse-build.j2", values=launcher_values)
        self.assertIn("/modules/gcc/compiler/cse/gcc/12.5.0", launcher)
        self.assertIn("/modules/gcc/mpi-openmpi-provider/cse/openmpi/4.1.8", launcher)

    def test_module_sets_select_only_their_intended_roots(self) -> None:
        test_values = values()
        test_values["paths"]["modules_root"] = "/modules"
        roster = {
            "specs": {
                "core": ["pkgconf", "python@3.12.13"],
                "core_independent": ["miniforge3@26.9.4-1"],
            }
        }

        shared = render(
            "configs/environments/{{ values.shared.compiler.name }}/core/modules.yaml.j2",
            values=test_values,
            data={"roster": roster},
        )["modules"]

        self.assertEqual(shared["compiler_producer"]["tcl"]["exclude"], ["@:"])
        self.assertEqual(
            shared["compiler_producer"]["tcl"]["include"],
            ["gcc@12.5.0+binutils"],
        )
        self.assertEqual(shared["default"]["tcl"]["exclude"], ["@:"])
        self.assertIn(
            "pkgconf %gcc@12.5.0+binutils",
            shared["default"]["tcl"]["include"],
        )
        self.assertIn(
            "python@3.12.13 %gcc@12.5.0+binutils",
            shared["default"]["tcl"]["include"],
        )
        self.assertEqual(shared["default"]["tcl"]["all"]["autoload"], "direct")
        self.assertEqual(
            shared["default"]["tcl"]["all"]["conflict"], ["cse/{name}"]
        )

        test_values["platform"]["compiler"].update(
            {
                "name": "intel-oneapi-compilers",
                "version": "2024.2.1",
                "modules": ["oneapi/2024.2.1"],
            }
        )
        platform = render(
            "configs/environments/{{ values.platform.compiler.name }}/core/modules.yaml.j2",
            values=test_values,
            data={"roster": roster},
        )["modules"]

        self.assertIn(
            "pkgconf %oneapi@2024.2.1", platform["default"]["tcl"]["include"]
        )

    def test_lock_verifier_keeps_python_36_compatible_annotations(self) -> None:
        script = render_text(
            "scripts/verify-lockfiles.py.j2",
            values=values(),
            data={
                "roster": {
                    "cmake": {
                        "build_default": "3.31.12",
                        "current": "4.4.2",
                    }
                }
            },
        )
        tree = ast.parse(script)

        future_annotations = [
            node
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.module == "__future__"
            and any(alias.name == "annotations" for alias in node.names)
        ]
        builtin_generics = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id in {"dict", "list", "set", "tuple"}
        ]

        self.assertEqual(future_annotations, [])
        self.assertEqual(builtin_generics, [])
        compile(script, "verify-lockfiles.py", "exec")

    def test_lock_verifier_reads_v6_and_grouped_v7_without_changing_roots(self) -> None:
        script = render_text(
            "scripts/verify-lockfiles.py.j2", values=values(),
            data={"roster": {"cmake": {"build_default": "3.31.12", "current": "4.4.2"}}},
        )
        namespace = {"__file__": "/workspace/scripts/verify-lockfiles.py", "__name__": "verifier_test"}
        exec(compile(script, "verify-lockfiles.py", "exec"), namespace)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "spack.lock"
            for version in (6, 7):
                with self.subTest(version=version):
                    root = {"hash": "a" * 32, "spec": "tiny"}
                    if version == 7:
                        root["group"] = "foundation"
                    document = {"_meta": {"lockfile-version": version}, "roots": [root],
                                "concrete_specs": {"a" * 32: {"name": "tiny"}}}
                    path.write_text(json.dumps(document))
                    before = path.read_bytes()
                    loaded, nodes = namespace["load_lock"](path)
                    self.assertEqual(loaded, document)
                    self.assertEqual(nodes, document["concrete_specs"])
                    self.assertEqual(path.read_bytes(), before)
            path.write_text(json.dumps({"_meta": {"lockfile-version": 999}}))
            with self.assertRaisesRegex(ValueError, "got 999"):
                namespace["load_lock"](path)

    def test_lock_verifier_rejects_downstream_use_of_a_different_gcc_hash(self) -> None:
        script = render_text(
            "scripts/verify-lockfiles.py.j2",
            values=values(),
            data={
                "roster": {
                    "cmake": {
                        "build_default": "3.31.12",
                        "current": "4.4.2",
                    }
                }
            },
        )
        namespace = {
            "__file__": "/workspace/scripts/verify-lockfiles.py",
            "__name__": "verifier_test",
        }
        exec(compile(script, "verify-lockfiles.py", "exec"), namespace)
        errors = []

        namespace["verify_shared_gcc_provider_hashes"](
            {"gcc-plus-binutils-hash"},
            {("gcc", "gcc", "12.5.0"): {"gcc-without-binutils-hash"}},
            errors,
        )

        self.assertEqual(len(errors), 1)
        self.assertIn("do not match the +binutils producer hash", errors[0])

    def test_workspace_gate_rejects_incomplete_package_overlays(self) -> None:
        script = render_text(
            "scripts/verify-lockfiles.py.j2",
            values=values(),
            data={
                "roster": {
                    "cmake": {
                        "build_default": "3.31.12",
                        "current": "4.4.2",
                    }
                }
            },
        )
        dakota_source = (
            TEMPLATE_ROOT
            / "package-repos"
            / "spack_repo"
            / "cse_trials"
            / "packages"
            / "dakota"
        )
        current_patch = (dakota_source / "boost-system-header-only.patch").read_text(
            encoding="utf-8"
        )
        incomplete_patch = current_patch.split(
            "diff --git a/src/surrogates/unit/CMakeLists.txt", 1
        )[0]
        hdf5_source = (
            TEMPLATE_ROOT
            / "package-repos"
            / "spack_repo"
            / "cse_trials"
            / "packages"
            / "hdf5"
        )
        current_hdf5_patch = (
            hdf5_source / "parallel-fortran-module-dir.patch"
        ).read_text(encoding="utf-8")
        incomplete_hdf5_patch = current_hdf5_patch.replace(
            ";${MPI_Fortran_MODULE_DIR}", ""
        )

        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary) / "workspace"
            script_path = workspace / "scripts" / "verify-lockfiles.py"
            script_path.parent.mkdir(parents=True)
            overlay = copy_trial_package_overlay(workspace, "dakota")
            hdf5_overlay = copy_trial_package_overlay(workspace, "hdf5")
            write_shared_surface_controls(workspace)
            script_path.write_text(script, encoding="utf-8")
            producer = "gcc@12.5.0+binutils languages='c,c++,fortran'"
            downstream_constraint = "target=x86_64_v3 %cse_shared"
            for lane in ("core", "common", "serial", "mpi-openmpi"):
                environment = workspace / "environments" / "gcc" / lane
                environment.mkdir(parents=True)
                (environment / "spack.yaml").write_text(
                    "spack:\n  include::\n"
                    "    - ../../../configs/surfaces/shared/toolchains.yaml\n"
                    "  concretizer:\n    unify: false\n    reuse: false\n"
                    "  specs:\n    - group: compiler\n"
                    f"      specs:\n        - {producer}\n"
                    "    - group: foundation\n      needs: [compiler]\n"
                    "      specs:\n        - matrix:\n"
                    "            - [$foundation]\n"
                    f"            - [{downstream_constraint}]\n",
                    encoding="utf-8",
                )

            current = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            (overlay / "boost-system-header-only.patch").write_text(
                incomplete_patch, encoding="utf-8"
            )
            stale = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            (overlay / "boost-system-header-only.patch").write_text(
                current_patch, encoding="utf-8"
            )
            (hdf5_overlay / "parallel-fortran-module-dir.patch").write_text(
                incomplete_hdf5_patch, encoding="utf-8"
            )
            stale_hdf5 = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )

        self.assertEqual(current.returncode, 0, current.stderr)
        self.assertIn("Workspace input verification passed", current.stdout)
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("overlay input changed: spack_repo/cse_trials/packages/dakota/", stale.stderr)
        self.assertNotEqual(stale_hdf5.returncode, 0)
        self.assertIn("overlay input changed: spack_repo/cse_trials/packages/hdf5/", stale_hdf5.stderr)

    def test_workspace_gate_rejects_a_stale_gcc_producer_spec(self) -> None:
        script = render_text(
            "scripts/verify-lockfiles.py.j2",
            values=values(),
            data={
                "roster": {
                    "cmake": {
                        "build_default": "3.31.12",
                        "current": "4.4.2",
                    }
                }
            },
        )
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary) / "workspace"
            script_path = workspace / "scripts" / "verify-lockfiles.py"
            script_path.parent.mkdir(parents=True)
            copy_trial_package_overlay(workspace, "dakota")
            copy_trial_package_overlay(workspace, "hdf5")
            write_shared_surface_controls(workspace)
            script_path.write_text(script, encoding="utf-8")

            producer = "gcc@12.5.0+binutils languages='c,c++,fortran'"
            downstream_constraint = "target=x86_64_v3 %cse_shared"
            for lane in ("core", "common", "serial", "mpi-openmpi"):
                environment = workspace / "environments" / "gcc" / lane
                environment.mkdir(parents=True)
                (environment / "spack.yaml").write_text(
                    "spack:\n  include::\n"
                    "    - ../../../configs/surfaces/shared/toolchains.yaml\n"
                    "  concretizer:\n    unify: false\n    reuse: false\n"
                    "  specs:\n    - group: compiler\n"
                    f"      specs:\n        - {producer}\n"
                    "    - group: foundation\n      needs: [compiler]\n"
                    "      specs:\n        - matrix:\n"
                    "            - [$foundation]\n"
                    f"            - [{downstream_constraint}]\n",
                    encoding="utf-8",
                )

            current = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            stale_path = workspace / "environments" / "gcc" / "common" / "spack.yaml"
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    producer, producer.replace("+binutils", "")
                ),
                encoding="utf-8",
            )
            stale = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )

        self.assertEqual(current.returncode, 0, current.stderr)
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("does not enable +binutils", stale.stderr)

    def test_workspace_gate_rejects_a_second_gcc_downstream_constraint(self) -> None:
        script = render_text(
            "scripts/verify-lockfiles.py.j2",
            values=values(),
            data={
                "roster": {
                    "cmake": {
                        "build_default": "3.31.12",
                        "current": "4.4.2",
                    }
                }
            },
        )
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary) / "workspace"
            script_path = workspace / "scripts" / "verify-lockfiles.py"
            script_path.parent.mkdir(parents=True)
            copy_trial_package_overlay(workspace, "dakota")
            copy_trial_package_overlay(workspace, "hdf5")
            shared_config = write_shared_surface_controls(workspace)
            script_path.write_text(script, encoding="utf-8")

            producer = "gcc@12.5.0+binutils languages='c,c++,fortran'"
            downstream_constraint = "target=x86_64_v3 %cse_shared"
            for lane in ("core", "common", "serial", "mpi-openmpi"):
                environment = workspace / "environments" / "gcc" / lane
                environment.mkdir(parents=True)
                (environment / "spack.yaml").write_text(
                    "spack:\n  include::\n"
                    "    - ../../../configs/surfaces/shared/toolchains.yaml\n"
                    "  concretizer:\n    unify: false\n    reuse: false\n"
                    "  specs:\n    - group: compiler\n"
                    f"      specs:\n        - {producer}\n"
                    "    - group: foundation\n      needs: [compiler]\n"
                    "      specs:\n        - matrix:\n"
                    "            - [$foundation]\n"
                    f"            - [{downstream_constraint}]\n",
                    encoding="utf-8",
                )

            current = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )

            stale_path = workspace / "environments" / "gcc" / "common" / "spack.yaml"
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    "    reuse: false", "    reuse: true"
                ),
                encoding="utf-8",
            )
            stale_reuse = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    "    reuse: true", "    reuse: false"
                ),
                encoding="utf-8",
            )
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    downstream_constraint,
                    "target=x86_64_v3 %gcc@12.5.0+binutils",
                ),
                encoding="utf-8",
            )
            stale_constraint = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )

            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    "target=x86_64_v3 %gcc@12.5.0+binutils",
                    downstream_constraint,
                ),
                encoding="utf-8",
            )
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    downstream_constraint,
                    "target=x86_64_v3",
                ),
                encoding="utf-8",
            )
            missing_selector = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    "target=x86_64_v3",
                    downstream_constraint,
                ),
                encoding="utf-8",
            )
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    "      needs: [compiler]\n", ""
                ),
                encoding="utf-8",
            )
            missing_needs = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            stale_path.write_text(
                stale_path.read_text(encoding="utf-8").replace(
                    "    - group: foundation\n      specs:\n",
                    "    - group: foundation\n      needs: [compiler]\n"
                    "      specs:\n",
                ),
                encoding="utf-8",
            )
            shared_config.write_text(
                shared_config.read_text(encoding="utf-8").replace(
                    "gcc@12.5.0+binutils", "gcc@12.5.0"
                ),
                encoding="utf-8",
            )
            stale_preferences = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )
            shared_config.write_text(
                shared_config.read_text(encoding="utf-8").replace(
                    "gcc@12.5.0", "gcc@12.5.0+binutils"
                ),
                encoding="utf-8",
            )
            toolchain_config = shared_config.with_name("toolchains.yaml")
            toolchain_config.write_text(
                toolchain_config.read_text(encoding="utf-8").replace(
                    "%c=gcc@12.5.0+binutils", "%c=gcc@11.5.0+binutils"
                ),
                encoding="utf-8",
            )
            stale_toolchain = subprocess.run(
                [sys.executable, str(script_path), "--workspace-only"],
                check=False,
                text=True,
                capture_output=True,
            )

        self.assertEqual(current.returncode, 0, current.stderr)
        self.assertNotEqual(stale_reuse.returncode, 0)
        self.assertIn("must disable concrete-spec reuse", stale_reuse.stderr)
        self.assertNotEqual(stale_constraint.returncode, 0)
        self.assertIn("repeats the managed GCC producer", stale_constraint.stderr)
        self.assertNotEqual(missing_selector.returncode, 0)
        self.assertIn(
            "does not select the managed GCC surface", missing_selector.stderr
        )
        self.assertNotEqual(missing_needs.returncode, 0)
        self.assertIn(
            "does not order and expose the managed GCC producer",
            missing_needs.stderr,
        )
        self.assertNotEqual(stale_preferences.returncode, 0)
        self.assertIn("language-provider policy", stale_preferences.stderr)
        self.assertNotEqual(stale_toolchain.returncode, 0)
        self.assertIn("shared GCC toolchain must conditionally bind", stale_toolchain.stderr)

    def test_cse_build_checks_workspace_inputs_before_actions(self) -> None:
        template = (TEMPLATE_ROOT / "cse-build.j2").read_text(encoding="utf-8")

        self.assertIn("verify_workspace_inputs()", template)
        self.assertLess(
            template.index("verify_workspace_inputs\n"),
            template.index("verify_scopes\n"),
        )

    def test_cse_build_prepares_modules_before_activating_spack(self) -> None:
        template = (TEMPLATE_ROOT / "cse-build.j2").read_text(encoding="utf-8")
        prepare = template.index("cse_prepare_module_state")
        activate = template.index('source "$SPACK_ROOT/share/spack/setup-env.sh"')

        self.assertLess(prepare, activate)

    def test_cse_build_can_select_one_compiler_surface_for_install(self) -> None:
        script = render_text(
            "cse-build.j2",
            values={
                **values(),
                "system": {"name": "raider"},
                "release": "trial-001",
                "workspace": {"role": "build"},
                "permissions": {
                    "group": "cse",
                    "read": "group",
                    "write": "group",
                },
                "spack": {
                    "source": "https://github.com/spack/spack.git",
                    "version": "1.2.2",
                    "tag": "v1.2.2",
                    "commit": "a" * 40,
                    "default_mode": "shared",
                    "shared_root": "/tools/spack/1.2.2",
                    "initial_root": "/tools/spack/1.2.2",
                },
            },
        )

        self.assertIn("--surface all|shared|platform", script)
        self.assertIn(
            'shared) CSE_ACTION_ENVIRONMENTS=("${CSE_SHARED_ENVIRONMENTS[@]}")',
            script,
        )
        self.assertIn(
            'platform) CSE_ACTION_ENVIRONMENTS=("${CSE_PLATFORM_ENVIRONMENTS[@]}")',
            script,
        )
        self.assertIn(
            'for environment in "${CSE_ACTION_ENVIRONMENTS[@]}"; do',
            script,
        )
        self.assertIn(
            'SPACK_USER_CACHE_PATH="$SPACK_USER_STATE_ROOT/cache/'
            '$CSE_NODE_CONTEXT/$REQUESTED_SURFACE"',
            script,
        )
        self.assertIn(
            'SPACK_BOOTSTRAP_ROOT="$SPACK_USER_STATE_ROOT/bootstrap"',
            script,
        )
        self.assertIn(
            'SPACK_MISC_CACHE_PATH="$CSE_SHARED_MISC_CACHE_ROOT/$USER-overlay-$CSE_OVERLAY_CACHE_KEY"',
            script,
        )
        self.assertIn(
            "could not prepare shared generated roots",
            script,
        )

    def test_bootstrap_root_is_shared_across_node_contexts(self) -> None:
        rendered = render(
            "configs/common/bootstrap.yaml.j2",
            values=values(),
        )

        self.assertEqual(
            rendered,
            {"bootstrap": {"root": "${SPACK_BOOTSTRAP_ROOT}"}},
        )

    def test_cse_build_selects_login_or_compute_context(self) -> None:
        script = render_text(
            "cse-build.j2",
            values={
                **values(),
                "system": {"name": "raider"},
                "release": "trial-001",
                "workspace": {"role": "build"},
                "permissions": {
                    "group": "cse",
                    "read": "group",
                    "write": "group",
                },
                "spack": {
                    "source": "https://github.com/spack/spack.git",
                    "version": "1.2.2",
                    "tag": "v1.2.2",
                    "commit": "a" * 40,
                    "default_mode": "shared",
                    "shared_root": "/tools/spack/1.2.2",
                    "initial_root": "/tools/spack/1.2.2",
                },
            },
        )

        self.assertIn("[login|compute]", script)
        self.assertIn('source "$CSE_WORKSPACE_ROOT/env/select-build-context.sh"', script)
        self.assertIn('cse_select_build_context "$CSE_NODE_CONTEXT"', script)
        self.assertIn(
            'CSE_TMUX_SESSION="cse-$CSE_RECORDED_SYSTEM-'
            '$CSE_RECORDED_RELEASE-$CSE_NODE_CONTEXT"',
            script,
        )

    def test_context_selector_uses_distinct_workdir_fallbacks(self) -> None:
        selector = render_text(
            "env/select-build-context.sh.j2",
            values=values(),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            selector_path = Path(temp_dir) / "select-build-context.sh"
            selector_path.write_text(selector, encoding="utf-8")
            harness = r"""
set -euo pipefail
export USER=tester
export WORKDIR="$1/work"
mkdir -p "$WORKDIR"
source "$2"
cse_select_build_context login
printf 'login=%s|%s\n' "$CSE_BUILD_NODE_TYPE" "$CSE_BUILD_STAGE"
cse_select_build_context compute
printf 'compute=%s|%s\n' "$CSE_BUILD_NODE_TYPE" "$CSE_BUILD_STAGE"
"""
            result = subprocess.run(
                ["bash", "-c", harness, "bash", temp_dir, str(selector_path)],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("login=login|", lines[0])
        self.assertTrue(lines[0].endswith("/raider/trial-001/login"))
        self.assertIn("compute=cpu_compute|", lines[1])
        self.assertTrue(lines[1].endswith("/raider/trial-001/compute"))

    def test_preloaded_external_module_is_removed_before_spack_runs(self) -> None:
        script = render_text(
            "env/prepare-module-state.sh.j2",
            values=values(),
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            script_path = Path(temp_dir) / "prepare-module-state.sh"
            script_path.write_text(script, encoding="utf-8")
            harness = r"""
set -euo pipefail
export LOADEDMODULES='amd/aocc/4.1.0:site/base'
module() {
  [ "$1" = unload ] || return 2
  [ "$2" = amd/aocc/4.1.0 ] || return 3
  LOADEDMODULES="${LOADEDMODULES#amd/aocc/4.1.0:}"
  export LOADEDMODULES
}
source "$1"
cse_prepare_module_state
printf '%s\n' "$LOADEDMODULES"
"""
            result = subprocess.run(
                ["bash", "-c", harness, "bash", str(script_path)],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[-1], "site/base")

    def test_conflicting_cray_programming_environment_is_removed(self) -> None:
        test_values = values()
        test_values["platform"]["compiler"]["modules"] = [
            "PrgEnv-aocc/8.7.0",
            "aocc/4.1.0",
        ]
        script = render_text(
            "env/prepare-module-state.sh.j2",
            values=test_values,
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            script_path = Path(temp_dir) / "prepare-module-state.sh"
            script_path.write_text(script, encoding="utf-8")
            harness = r"""
set -euo pipefail
export LOADEDMODULES='PrgEnv-cray/8.7.0:cce/21.0.0:site/base'
export PE_ENV=CRAY
module() {
  [ "$1" = unload ] || return 2
  [ "$2" = PrgEnv-cray/8.7.0 ] || return 3
  LOADEDMODULES="${LOADEDMODULES#PrgEnv-cray/8.7.0:}"
  export LOADEDMODULES
}
source "$1"
cse_prepare_module_state
printf 'modules=%s\n' "$LOADEDMODULES"
printf 'pe=%s\n' "${PE_ENV-<unset>}"
"""
            result = subprocess.run(
                ["bash", "-c", harness, "bash", str(script_path)],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("modules=cce/21.0.0:site/base", result.stdout)
        self.assertIn("pe=<unset>", result.stdout)

    def test_language_provider_policy_is_surface_specific(self) -> None:
        test_values = values()
        cases = {
            "configs/surfaces/shared/compiler.yaml.j2": (
                "prefer",
                ["gcc@12.5.0+binutils"],
            ),
            "configs/surfaces/platform/compiler.yaml.j2": (
                "prefer",
                ["aocc@4.1.0"],
            ),
        }

        for template, (policy_key, expected) in cases.items():
            with self.subTest(template=template):
                rendered = render(template, values=test_values)
                packages = rendered["packages"]
                for language in ("c", "cxx", "fortran"):
                    self.assertEqual(packages[language][policy_key], expected)

        shared = render(
            "configs/surfaces/shared/compiler.yaml.j2", values=test_values
        )["packages"]["gcc"]
        self.assertTrue(shared["buildable"])
        self.assertNotIn("require", shared)

    def test_oneapi_core_includes_registered_gcc_runtime_provider(self) -> None:
        test_values = values()
        test_values["platform"]["compiler"].update(
            {
                "name": "oneapi",
                "version": "2024.1",
                "modules": ["intel/2024.2.1/compiler/latest"],
            }
        )
        test_values["platform"]["catalog_scopes"].update(
            {
                "compiler": "scopes/compilers/oneapi/2024.1",
                "runtime_compiler": "scopes/compilers/gcc/12.2.1",
            }
        )
        rendered = render(
            "environments/{{ values.platform.compiler.name }}/core/spack.yaml.j2",
            values=test_values,
            data={
                "roster": {
                    "specs": {
                        "foundation": ["zlib@1.3.1"],
                        "core": ["cmake@3.31.12"],
                        "core_independent": [],
                    }
                }
            },
        )

        self.assertIn(
            "../../../catalog/scopes/compilers/gcc/12.2.1",
            rendered["spack"]["include:"],
        )

        payload = render(
            "_partials/payload-spack.yaml.j2",
            values=test_values,
            data={
                "roster": {
                    "specs": {
                        "foundation": ["zlib@1.3.1"],
                        "build_tools": ["cmake@3.31.12"],
                    }
                }
            },
            surface_key="platform",
            surface=test_values["platform"],
            environment_kind="serial",
            environment_name="serial",
            payload_specs=["hdf5@2.1.0~mpi"],
            payload_constraint="target=x86_64_v3 %oneapi@2024.1",
        )
        self.assertIn(
            "../../../catalog/scopes/compilers/gcc/12.2.1",
            payload["spack"]["include:"],
        )
        groups = {entry["group"]: entry for entry in payload["spack"]["specs"]}
        for group in ("foundation", "build-tools"):
            compiler_constraint = groups[group]["specs"][0]["matrix"][1][0]
            self.assertEqual(
                compiler_constraint, "target=x86_64_v3 %oneapi@2024.1"
            )

    def test_mpi_boundary_does_not_propagate_lane_constraints_to_externals(self) -> None:
        test_values = values()
        rendered = render(
            "_partials/payload-spack.yaml.j2",
            values=test_values,
            data={
                "roster": {
                    "specs": {
                        "foundation": ["zlib@1.3.1"],
                        "build_tools": ["cmake@3.31.12"],
                    }
                }
            },
            surface_key="shared",
            surface=test_values["shared"],
            environment_kind="mpi",
            environment_name="mpi-openmpi",
            payload_specs=["hdf5@2.1.0+mpi"],
            payload_constraint=(
                "target=x86_64_v3 %gcc@12.5.0 ^openmpi@4.1.8"
            ),
        )

        groups = {entry["group"]: entry for entry in rendered["spack"]["specs"]}
        for group in ("foundation", "build-tools"):
            matrix = groups[group]["specs"][0]["matrix"]
            self.assertEqual(len(matrix), 2, f"{group} lost its compiler binding")

        payload_matrix = groups["payload"]["specs"][0]["matrix"]
        self.assertEqual(payload_matrix[1], ["%cse_shared"])

        mpi_spec = groups["mpi"]["specs"][0]
        self.assertNotIn("target=", mpi_spec)
        self.assertIn("%cse_shared", mpi_spec)
        self.assertNotIn("%gcc@", mpi_spec)

    def test_mpi_provider_requirement_does_not_constrain_external_architecture(self) -> None:
        test_values = values()
        for surface in ("shared", "platform"):
            with self.subTest(surface=surface):
                rendered = render(
                    f"configs/surfaces/{surface}/packages.yaml.j2",
                    values=test_values,
                )
                requirement = rendered["packages"]["mpi"]["require"]
                self.assertEqual(
                    requirement,
                    [test_values[surface]["mpi"]["provider_constraint"]],
                )
                self.assertNotIn("target=", requirement[0])
                self.assertNotIn("%", requirement[0])


if __name__ == "__main__":
    unittest.main()
