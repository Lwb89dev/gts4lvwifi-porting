#!/usr/bin/env python3
"""Exercise the archive and ext4 module comparison with a small fixture."""

import importlib.util
from hashlib import sha256
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("verify_native_release", ROOT / "scripts/verify-native-release.py")
VERIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)
RELEASE = "7.2.13-gts4lvwifi-test"
MODULE = "kernel/sample.ko"


class NativeImageTests(unittest.TestCase):
    def test_early_recovery_module_matches_the_rootfs(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "lib/modules/sample.ko"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"recovery module")
            archive = subprocess.check_output(
                ["cpio", "--create", "--format=newc", "--quiet"],
                cwd=work, input=b"./lib/modules/sample.ko\n",
            )
            VERIFY.check_early_modules(archive, {MODULE: sha256(path.read_bytes()).hexdigest()})
            with self.assertRaisesRegex(ValueError, "initramfs module differs.*sample.ko"):
                VERIFY.check_early_modules(archive, {MODULE: sha256(b"other module").hexdigest()})

    def test_module_content_even_when_the_depmod_index_matches(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)
            tree = path / "tree"
            modules = tree / "usr/lib/modules" / RELEASE
            module = modules / MODULE
            module.parent.mkdir(parents=True)
            module.write_bytes(b"\x7fELF\0vermagic=" + RELEASE.encode() + b" SMP\0")
            (modules / "modules.dep").write_text(f"{MODULE}:\n")

            archive = path / "rootfs.tar"
            with tarfile.open(archive, "w") as rootfs:
                rootfs.add(tree / "usr", arcname="usr")
            image = path / "rootfs.img"
            self.make_ext4(tree, image)
            VERIFY.check_rootfs_modules(archive, image, RELEASE, modules)

            module.write_bytes(b"different module content")
            damaged = path / "damaged.img"
            self.make_ext4(tree, damaged)
            with self.assertRaisesRegex(ValueError, "ext4 payload differs.*sample.ko"):
                VERIFY.check_rootfs_modules(archive, damaged, RELEASE, None)

    @staticmethod
    def make_ext4(tree, image):
        with image.open("wb") as stream:
            stream.truncate(16 * 1024 * 1024)
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext4", "-d", tree, image], check=True)


if __name__ == "__main__":
    unittest.main()
