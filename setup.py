from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import platform
import secrets
import shutil
import sys
import tarfile
import urllib.request
import zipfile

from setuptools import Distribution, setup
from setuptools.command.build_py import build_py

ROOT = pathlib.Path(__file__).resolve().parent

PLATFORM_MAP = {
    ("linux", "x86_64"): "linux-64",
    ("linux", "aarch64"): "linux-aarch64",
    ("linux", "arm64"): "linux-aarch64",
    ("darwin", "x86_64"): "osx-64",
    ("darwin", "arm64"): "osx-arm64",
    ("darwin", "aarch64"): "osx-arm64",
    ("win32", "amd64"): "win-64",
    ("win32", "x86_64"): "win-64",
    ("win32", "arm64"): "win-arm64",
    ("win32", "aarch64"): "win-arm64",
}


def _target_subdir() -> str:
    if sys.platform == "linux" and platform.libc_ver()[0] != "glibc":
        raise RuntimeError(
            "xmllint-format-hook requires glibc on Linux (Alpine/musl is not supported)"
        )
    key = (sys.platform, platform.machine().lower())
    subdir = PLATFORM_MAP.get(key)
    if subdir is None:
        raise RuntimeError(
            f"Unsupported platform for xmllint-format-hook: sys_platform={sys.platform!r}, "
            f"machine={platform.machine()!r}"
        )
    return subdir


def _decompress_zstd(data: bytes) -> bytes:
    if sys.version_info >= (3, 14):
        from compression import zstd

        return zstd.decompress(data)
    import zstandard

    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
        return reader.read()


def _keep_member(rel_path: pathlib.PurePosixPath) -> bool:
    parts = rel_path.parts
    if sys.platform == "win32":
        return (
            len(parts) == 3
            and parts[:2] == ("Library", "bin")
            and (parts[2].lower() == "xmllint.exe" or parts[2].lower().endswith(".dll"))
        )
    if parts == ("bin", "xmllint"):
        return True
    return (
        len(parts) == 2
        and parts[0] == "lib"
        and not parts[1].endswith((".a", ".la"))
    )


def _download_verified(url: str, expected_sha256: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "xmllint-format-hook"})
    with urllib.request.urlopen(req) as resp:
        data = resp.read()
    got = hashlib.sha256(data).hexdigest()
    if not secrets.compare_digest(got, expected_sha256):
        raise RuntimeError(f"SHA-256 mismatch for {url}: got {got}, expected {expected_sha256}")
    return data


def _resolve_link_target(
    dest_root: pathlib.Path,
    src_rel: pathlib.PurePosixPath,
    linkname: str,
    is_symlink: bool,
    links: dict[pathlib.PurePosixPath, tuple[str, bool]],
) -> pathlib.Path:
    root_resolved = dest_root.resolve()
    current = src_rel
    seen: set[pathlib.PurePosixPath] = set()
    cur_link, cur_sym = linkname, is_symlink
    while True:
        if current in seen or len(seen) > 32:
            raise RuntimeError(f"Symlink loop while extracting {src_rel}")
        seen.add(current)
        if cur_sym:
            raw_target = pathlib.PurePosixPath(cur_link)
            if raw_target.is_absolute():
                raise RuntimeError(f"Unexpected absolute symlink in package: {src_rel} -> {cur_link}")
            target_norm = pathlib.PurePosixPath(
                os.path.normpath(str(current.parent / raw_target)).replace("\\", "/")
            )
        else:
            target_norm = pathlib.PurePosixPath(
                os.path.normpath(cur_link.removeprefix("./")).replace("\\", "/")
            )
        if target_norm.parts and target_norm.parts[0] == "..":
            raise RuntimeError(f"Link escapes prefix root: {src_rel} -> {cur_link}")
        candidate = dest_root.joinpath(*target_norm.parts)
        if candidate.is_file():
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root_resolved):
                raise RuntimeError(f"Link escapes prefix root: {src_rel} -> {cur_link}")
            return resolved
        if target_norm in links:
            current = target_norm
            cur_link, cur_sym = links[target_norm]
            continue
        raise RuntimeError(f"Missing target {target_norm} for link {src_rel} -> {cur_link}")


def _install_prefix(dest_root: pathlib.Path) -> None:
    subdir = _target_subdir()
    manifest = json.loads((ROOT / "conda-packages.json").read_text(encoding="utf-8"))
    entries = manifest[subdir]

    if dest_root.exists():
        shutil.rmtree(dest_root)
    dest_root.mkdir(parents=True, exist_ok=True)

    links: dict[pathlib.PurePosixPath, tuple[str, bool]] = {}
    for entry in entries:
        url = entry["url"]
        print(f"=> downloading {url}...")
        data = _download_verified(url, entry["sha256"])
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            pkg_members = [n for n in zf.namelist() if n.startswith("pkg-") and n.endswith(".tar.zst")]
            if len(pkg_members) != 1:
                raise RuntimeError(f"Expected 1 pkg-*.tar.zst in {url}, found {pkg_members}")
            tar_bytes = _decompress_zstd(zf.read(pkg_members[0]))

        with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tf:
            for member in tf.getmembers():
                rel = pathlib.PurePosixPath(member.name.removeprefix("./"))
                if not _keep_member(rel):
                    continue
                if member.issym() or member.islnk():
                    links[rel] = (member.linkname, member.issym())
                    continue
                if not member.isfile():
                    continue
                fobj = tf.extractfile(member)
                if fobj is None:
                    continue
                target = dest_root.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(fobj.read())
                if sys.platform != "win32":
                    target.chmod(0o755)

    # Wheels do not preserve Unix symlinks, so materialize links as regular files.
    for rel, (linkname, is_symlink) in sorted(links.items()):
        src = _resolve_link_target(dest_root, rel, linkname, is_symlink, links)
        dst = dest_root.joinpath(*rel.parts)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if sys.platform != "win32":
            dst.chmod(0o755)


class BinaryDistribution(Distribution):
    def has_ext_modules(self) -> bool:
        return True


class BuildPy(build_py):
    def run(self) -> None:
        super().run()
        _install_prefix(pathlib.Path(self.build_lib) / "xmllint_format" / "_prefix")


setup(distclass=BinaryDistribution, cmdclass={"build_py": BuildPy})
