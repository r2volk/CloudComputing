"""Wrap a prebuilt application ZIP for versioned App Service startup."""

import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile


STARTUP = """#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "${BASH_SOURCE[0]}")"
printf '%s  %s\\n' RELEASE_SHA256 release.zip | sha256sum -c
release_path=$(mktemp -d /tmp/inventario-release.XXXXXXXX)
python3 -m zipfile -e release.zip "$release_path"
cd "$release_path"
exec bash scripts/azure_start.sh
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.release.resolve() == args.output.resolve():
        parser.error("The source and output must be different files.")
    with ZipFile(args.release) as release:
        if release.testzip() is not None or "scripts/azure_start.sh" not in release.namelist():
            parser.error("The source ZIP must contain a valid Azure startup script.")
    with args.release.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(args.output, "w", ZIP_STORED) as wrapper:
        wrapper.writestr("scripts/azure_start.sh", STARTUP.replace("RELEASE_SHA256", digest))
        wrapper.write(args.release, "scripts/release.zip")
    with args.output.open("rb") as file:
        print(hashlib.file_digest(file, "sha256").hexdigest())


if __name__ == "__main__":
    main()
