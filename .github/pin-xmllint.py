#!/usr/bin/env python3
"""Pin conda-forge libxml2 packages for all supported platforms.

Solves libxml2 (without ICU) on conda-forge across all 6 target platforms
using py-rattler, writes conda-packages.json with URLs and SHA-256 digests,
and updates version in pyproject.toml.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import re

from rattler import BuildString, GenericVirtualPackage, PackageName, RepoDataRecord, Version, solve

ROOT = pathlib.Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
MANIFEST = ROOT / "conda-packages.json"

PLATFORMS: list[tuple[str, list[tuple[str, str]]]] = [
    ("linux-64", [("__unix", "0"), ("__linux", "6.0"), ("__glibc", "2.17")]),
    ("linux-aarch64", [("__unix", "0"), ("__linux", "6.0"), ("__glibc", "2.17")]),
    ("osx-64", [("__unix", "0"), ("__osx", "11.0")]),
    ("osx-arm64", [("__unix", "0"), ("__osx", "11.0")]),
    ("win-64", [("__win", "10.0.20348")]),
    ("win-arm64", [("__win", "10.0.20348")]),
]


async def solve_platform(
    subdir: str,
    vpkgs_spec: list[tuple[str, str]],
    spec: str,
) -> list[RepoDataRecord]:
    vp = [GenericVirtualPackage(PackageName(n), Version(v), BuildString("0")) for n, v in vpkgs_spec]
    return await solve(
        sources=["conda-forge"],
        specs=[spec],
        constraints=["icu <0.0a0"],
        platforms=[subdir, "noarch"],
        virtual_packages=vp,
    )


def libxml2_version(records: list[RepoDataRecord]) -> Version:
    for rec in records:
        if rec.name.normalized == "libxml2":
            return rec.version
    raise RuntimeError("Solved records did not contain libxml2")


async def run(force: bool, requested_version: str | None) -> None:
    initial_spec = f"libxml2 =={requested_version}" if requested_version else "libxml2"
    solved: dict[str, list[RepoDataRecord]] = {}
    versions: dict[str, Version] = {}

    for subdir, vpkgs_spec in PLATFORMS:
        records = await solve_platform(subdir, vpkgs_spec, initial_spec)
        solved[subdir] = records
        versions[subdir] = libxml2_version(records)

    target = min(versions.values())
    if requested_version is None:
        for subdir, vpkgs_spec in PLATFORMS:
            if versions[subdir] != target:
                print(f"{subdir} resolved {versions[subdir]}, re-solving for common version {target}")
                records = await solve_platform(subdir, vpkgs_spec, f"libxml2 =={target}")
                solved[subdir] = records
                versions[subdir] = libxml2_version(records)

    pyproject = PYPROJECT.read_text(encoding="utf-8")
    new_pyproject, count = re.subn(
        r'^version = ".*"$', f'version = "{target}"', pyproject, count=1, flags=re.M
    )
    if count != 1:
        raise SystemExit("no version line in pyproject.toml")
    if not force and new_pyproject == pyproject and MANIFEST.exists():
        print(f"Already at libxml2 {target}")
        return

    manifest: dict[str, list[dict[str, str]]] = {}
    for subdir, _ in PLATFORMS:
        entries = []
        for rec in solved[subdir]:
            if rec.sha256 is None:
                raise RuntimeError(f"Missing sha256 for {rec.url}")
            entries.append({"url": str(rec.url), "sha256": rec.sha256.hex()})
        entries.sort(key=lambda e: e["url"])
        manifest[subdir] = entries

    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    PYPROJECT.write_text(new_pyproject, encoding="utf-8")
    print(f"Pinned libxml2 {target} across {len(PLATFORMS)} platforms")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="rewrite the pins even if libxml2 is unchanged")
    parser.add_argument("version", nargs="?", help="libxml2 version to pin (default: the latest on every platform)")
    args = parser.parse_args()
    asyncio.run(run(args.force, args.version))


if __name__ == "__main__":
    main()
