from __future__ import annotations

import hashlib
import io
import json
import pathlib
import platform
import posixpath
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
    if got != expected_sha256:
        raise RuntimeError(f"SHA-256 mismatch for {url}: got {got}, expected {expected_sha256}")
    return data


def _install_prefix(dest_root: pathlib.Path) -> None:
    subdir = _target_subdir()
    manifest = json.loads((ROOT / "conda-packages.json").read_text(encoding="utf-8"))
    entries = manifest[subdir]

    if dest_root.exists():
        shutil.rmtree(dest_root)
    dest_root.mkdir(parents=True, exist_ok=True)

    symlinks: dict[pathlib.PurePosixPath, pathlib.PurePosixPath] = {}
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
                if member.issym():
                    target = pathlib.PurePosixPath(posixpath.normpath(rel.parent / member.linkname))
                    if target.is_absolute() or target.parts[:1] == ("..",):
                        raise RuntimeError(f"Symlink escapes the prefix: {rel} -> {member.linkname}")
                    symlinks[rel] = target
                    continue
                fobj = tf.extractfile(member)  # a hard link reads its target, always earlier in this archive
                if fobj is None:  # directories and other members without data
                    continue
                target = dest_root.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(fobj.read())
                if sys.platform != "win32":
                    target.chmod(0o755)

    # Wheels cannot hold symlinks, so copy each target, which may be in another package (libgomp.so.1)
    for rel, target in symlinks.items():
        seen = {rel}
        while target in symlinks:  # a chain, like libfoo.so -> libfoo.so.1 -> libfoo.so.1.0
            if target in seen:
                raise RuntimeError(f"Symlink loop at {rel}")
            seen.add(target)
            target = symlinks[target]
        shutil.copy2(dest_root.joinpath(*target.parts), dest_root.joinpath(*rel.parts))


class BinaryDistribution(Distribution):
    def has_ext_modules(self) -> bool:
        return True


class BuildPy(build_py):
    def run(self) -> None:
        super().run()
        _install_prefix(pathlib.Path(self.build_lib) / "xmllint_format" / "_prefix")


setup(distclass=BinaryDistribution, cmdclass={"build_py": BuildPy})
