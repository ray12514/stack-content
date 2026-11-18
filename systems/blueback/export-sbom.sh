#!/usr/bin/env bash

set -euo pipefail

fail() {
  printf 'Blueback SBOM: %s\n' "$*" >&2
  exit 2
}

[[ ${CSE_SYSTEM_NAME:-} == blueback && ${CSE_NODE_CONTEXT:-} == login &&
   -n ${CSE_BUILD_WORKSPACE:-} && $CSE_BUILD_WORKSPACE -ef ${BUILD_WORKSPACE:-} ]] ||
  fail "enter the selected Blueback trial with ./cse-build login shell"

environment=${1:-}
hash=${2:-}
[[ $environment =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+$ ]] ||
  fail "select one environment in compiler/lane form, such as gcc/core"
[[ -z $hash || $hash =~ ^[a-z2-7]{32}$ ]] || fail "supply the full Spack package hash"
env_dir="$CSE_BUILD_WORKSPACE/environments/$environment"
[[ -r "$env_dir/spack.yaml" && -r "$env_dir/spack.lock" ]] ||
  fail "no readable Spack manifest and lock for $environment in $CSE_BUILD_WORKSPACE"

printf 'Collecting SBOMs for %s\n' "$environment"
spack --version
umask 077

if [[ -n $hash ]]; then
  prefix=$(spack -e "$env_dir" location -i "/$hash")
  sbom="$prefix/.spack/sbom/spdx-2.3.json"
  [[ -r "$sbom" ]] || fail "no readable SPDX JSON at $sbom"
  output=$(mktemp -d "$HOME/blueback-sbom.XXXXXX")
  cp "$sbom" "$output/$hash.spdx.json"
  printf 'Download %s\n' "$output/$hash.spdx.json"
  exit 0
fi

export SBOM_EXPORT_DIR
SBOM_EXPORT_DIR=$(mktemp -d "$HOME/blueback-${environment//\//-}-sbom.XXXXXX")
printf 'Collection log: %s/collection.log\n' "$SBOM_EXPORT_DIR"
spack -e "$env_dir" python -c 'exec("""
import os
from pathlib import Path
from shutil import copyfile

from spack.environment import active_environment

output = Path(os.environ["SBOM_EXPORT_DIR"])
copied = 0
for spec in active_environment().all_specs():
    key = f"{spec.name}-{spec.dag_hash()}"
    if spec.external:
        status = "EXTERNAL"
    elif not spec.installed:
        status = "NOT-INSTALLED"
    else:
        source = Path(str(spec.prefix)) / ".spack/sbom/spdx-2.3.json"
        status = "MISSING-SBOM"
        if source.is_file():
            copyfile(source, output / f"{key}.spdx.json")
            copied += 1
            status = "COPIED"
    print(status, key)

print(f"Copied {copied} SPDX documents.")
if not copied:
    raise SystemExit(1)
""")' | tee "$SBOM_EXPORT_DIR/collection.log"
archive="$SBOM_EXPORT_DIR.tar.gz"
tar -czf "$archive" -C "$SBOM_EXPORT_DIR" .
sha256sum "$archive"
printf 'Download %s\n' "$archive"
