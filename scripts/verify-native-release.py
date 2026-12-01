#!/usr/bin/env python3
"""Verify a native recovery and its matching Omarchy rootfs artifacts offline."""

import argparse
import gzip
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib


SCRIPTS = Path(__file__).resolve().parent
ARM64_BANNER = re.compile(rb"\x00Linux version ([A-Za-z0-9._+\-]+) ")
MODULE_NAME = re.compile(r"[A-Za-z0-9._+/\-]+\.ko")
EARLY_MODULE = re.compile(r"(?:\./)?lib/modules/([A-Za-z0-9._+\-]+\.ko)")
ROOT_MODULES = "usr/lib/modules/"


def run_verifier(name, *paths):
    subprocess.run([sys.executable, "-I", SCRIPTS / name, *paths], check=True)


def read_member(ramdisk, *paths):
    return subprocess.check_output(
        ["cpio", "--extract", "--to-stdout", "--quiet", *paths], input=ramdisk,
    )


def native_recovery(recovery):
    run_verifier("verify-recovery.py", recovery)
    image = recovery.read_bytes()
    kernel_size, ramdisk_size, page = struct.unpack_from("<8xI4xI16xI", image)
    ramdisk_offset = page + ((kernel_size + page - 1) // page) * page
    ramdisk = gzip.decompress(image[ramdisk_offset:ramdisk_offset + ramdisk_size])
    mode = read_member(ramdisk, "etc/gts4lv-root-mode", "./etc/gts4lv-root-mode")
    if mode != b"native\n":
        raise ValueError("recovery initramfs does not select native userdata")

    kernel = zlib.decompress(image[page:page + kernel_size], wbits=31)
    releases = set(ARM64_BANNER.findall(kernel))
    if len(releases) != 1:
        raise ValueError("expected one Linux release in the recovery kernel banner")
    return releases.pop().decode("ascii"), ramdisk


def check_early_modules(ramdisk, rootfs_modules):
    listing = subprocess.check_output(["cpio", "--list", "--quiet"], input=ramdisk)
    rootfs_names = {}
    for path, digest in rootfs_modules.items():
        rootfs_names.setdefault(PurePosixPath(path).name, set()).add(digest)
    checked = set()
    for path in listing.decode("ascii").splitlines():
        match = EARLY_MODULE.fullmatch(path)
        if not match:
            continue
        name = match[1]
        digest = sha256(read_member(ramdisk, path)).hexdigest()
        if name in checked or rootfs_names.get(name) != {digest}:
            raise ValueError(f"recovery initramfs module differs from the rootfs: /{path}")
        checked.add(name)
    if not checked:
        raise ValueError("recovery initramfs has no early modules")
    print(f"ok  {len(checked)} matching recovery initramfs modules", flush=True)


def module_digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def compare_image_modules(image, prefix, digests):
    # One debugfs process reads the image and dumps into numbered scratch files.
    paths = tuple(digests)
    commands = "".join(f"dump /{prefix}{path} {i}\n" for i, path in enumerate(paths))
    with tempfile.TemporaryDirectory(prefix="gts4lv-release-") as work:
        subprocess.run(["debugfs", "-f", "/dev/stdin", image.resolve()], cwd=work,
                       input=commands, text=True, capture_output=True, check=True)
        for i, path in enumerate(paths):
            file = Path(work) / str(i)
            if not file.is_file() or module_digest(file) != digests[path]:
                raise ValueError(f"ext4 payload differs from the archive: /{prefix}{path}")


def valid_module_path(name):
    path = PurePosixPath(name)
    return (MODULE_NAME.fullmatch(name) is not None and not path.is_absolute()
            and ".." not in path.parts and path.as_posix() == name)


def archive_members(rootfs, module_prefix, vermagic, expected):
    manifest_path = f"{module_prefix}modules.dep"
    checked = {}
    modules_dep = b""
    for member in rootfs:
        path = member.name.removeprefix("./")
        if path == manifest_path:
            if not member.isfile() or modules_dep:
                raise ValueError(f"invalid depmod index: /{path}")
            modules_dep = rootfs.extractfile(member).read()
        if not path.startswith(ROOT_MODULES) or not path.endswith(".ko"):
            continue
        module = path.removeprefix(module_prefix)
        if module == path or module in checked or not member.isfile() or not valid_module_path(module):
            raise ValueError(f"unexpected module in rootfs: /{path}")
        payload = rootfs.extractfile(member).read()
        if vermagic not in payload:
            raise ValueError(f"module vermagic differs from recovery: /{path}")
        digest = sha256(payload).hexdigest()
        if expected is not None and expected.get(module) != digest:
            raise ValueError(f"module differs from the build: /{path}")
        checked[module] = digest
    return checked, modules_dep


def check_rootfs_modules(archive, image, release, module_tree):
    module_prefix = f"{ROOT_MODULES}{release}/"
    if module_tree and module_tree.name != release:
        raise ValueError(f"module tree is named {module_tree.name}, recovery requires {release}")
    expected = None
    if module_tree:
        expected = {path.relative_to(module_tree).as_posix(): module_digest(path)
                    for path in module_tree.rglob("*.ko")}
        if not expected:
            raise ValueError(f"no modules in {module_tree}")

    vermagic = b"\x00vermagic=" + release.encode("ascii") + b" "
    with tarfile.open(archive, "r|*") as rootfs:
        checked, modules_dep = archive_members(rootfs, module_prefix, vermagic, expected)

    if not checked or not modules_dep:
        raise ValueError(f"rootfs has no modules or depmod index for {release}")
    if expected is not None and checked.keys() != expected.keys():
        raise ValueError(f"rootfs is missing {len(expected.keys() - checked.keys())} modules from the build")
    compare_image_modules(image, module_prefix, {**checked, "modules.dep": sha256(modules_dep).hexdigest()})
    print(f"ok  {len(checked)} matching archive and ext4 modules for {release}", flush=True)
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path,
                        help="directory with recovery.img, rootfs.img, rootfs.tar and packages.txt")
    parser.add_argument("--kernel-modules", type=Path,
                        help="lib/modules/RELEASE directory to compare byte for byte with the archive")
    args = parser.parse_args()
    root = args.directory
    archive = root / "rootfs.tar"
    image = root / "rootfs.img"
    try:
        release, ramdisk = native_recovery(root / "recovery.img")
        modules = check_rootfs_modules(archive, image, release, args.kernel_modules)
        check_early_modules(ramdisk, modules)
        run_verifier("verify-rootfs.py", archive)
        run_verifier("verify-omarchy-rootfs.py", archive, root / "packages.txt")
        subprocess.run(["e2fsck", "-fn", image], check=True)
    except (OSError, ValueError, struct.error, tarfile.TarError, zlib.error, subprocess.CalledProcessError) as error:
        sys.exit(f"verify-native-release: {error}")


if __name__ == "__main__":
    main()
