# Omarchy on the Galaxy Tab S5e (SM-T720)

Mainline Linux, Arch Linux ARM and Omarchy Mobile for the Samsung
Galaxy Tab S5e Wi-Fi (`gts4lvwifi`, SM-T720 / SM-T720N, Snapdragon 670). The
LTE models (SM-T725) are a different board and are out of scope.

## Status, 2026-11-30

| Milestone | State |
| --- | --- |
| M0 to M3: audit, kernel, initramfs, recovery packer | passed, built and checked offline |
| M4, M5: recovery plan, first boot | passed: a Linux shell on the tablet, return to LineageOS verified |
| M6: Arch Linux ARM | passed: systemd, SSH over USB and `pacman`. The tablet now boots directly from the ext4 filesystem on `userdata` |
| M7: hardware | USB networking, battery, modem DSP, Wi-Fi, Bluetooth audio, touch, display, Freedreno/Turnip, protected speakers, sensors, autorotation, reboot and poweroff have passed hardware tests. The native installation paired and connected to the development PC over Bluetooth and passed a microSD write/readback with an SDHC card. Both cameras feed a 640×480 Wayland preview through libcamera. The regular Venus modules pass GStreamer H.264 encode/decode and paced FFmpeg hardware decode. Camera controls and recording, microphones and external headset playback remain open. Suspend is disabled pending resume support |
| M8: Omarchy Mobile | Omarchy 4.0.6 runs the 13-plugin mobile profile, Hyprland, Quickshell, squeekboard and hardware GL/Vulkan on DSI-1. The current native installation has an expanded 51 GiB filesystem and reached an active Wayland session after reboot with zero failed systemd units. The new 16 GiB candidate with 29 Mobile patches passed offline checks and awaits installation |
| M9: CI | a static workflow runs on every push; the kernel build stays manual |

The [completion report](docs/PORTING-ROADMAP.md#completion-report) lists the remaining release and
hardware work. The [handoff](PROGRESS.md) records the live tests, and the
[hardware matrix](docs/HARDWARE-MATRIX.md) gives the status of each subsystem. The display,
graphical session and protected four-speaker PipeWire sink start automatically. The automatic
amplifier ceiling is -12 dB.

Poweroff programs both PM660-family PON blocks for shutdown. The PMIC restores
its cable trigger after a complete power cycle, so the initramfs catches the
resulting CBL-only wake and stays in a display-off, USB-off charging state
instead of starting Omarchy. Removing the cable completes a physical shutdown;
the power key starts the normal system.

## How it boots

The tablet has one slot and eMMC. LineageOS stays in `boot`. Linux is in the
`recovery` partition as an Android boot image (header v1, `Image.gz` with the
DTB appended) together with Lineage's own `recovery_dtbo`, which the bootloader
insists on. The initramfs brings up USB networking (`172.16.42.1`), then either
maps a root image in Android's `userdata` with dm-linear (the reversible
bring-up mode), or mounts `userdata` directly as the native Arch root. The
native mode replaces Android/Lineage userdata but leaves `boot`, `system`,
`vendor`, `recovery`, calibration, modem and EFS partitions untouched. Going
back to LineageOS is `boot-android`, from the reversible mode only.

Do not point Omarchy's `tools/install-phone` at this tablet. That tool writes a
fastboot slot B.

Known: after a LineageOS boot, `recovery` may be rewritten by Android
(`PROGRESS.md`, last sections); write it after the last Android boot.

## Layout

| Path | What it is |
| --- | --- |
| `device/gts4lvwifi/device.conf`, `kernel.config` | board facts and the kernel config fragment |
| `device/gts4lvwifi/initramfs/` | `init`, `boot-android`, and the C tools of the initramfs |
| `device/gts4lvwifi/tools/` | `fiemap`, run on the tablet to map the root file |
| `device/gts4lvwifi/rootfs/` | overlay, package list and the in-container scripts of the root image |
| `packages/` | `PKGBUILD`s for the Qualcomm userspace Arch Linux ARM lacks |
| `scripts/` | build, flash, deploy and test scripts, listed below |
| `docs/` | audit, recovery runbook, hardware matrix, roadmap, plans, licences, console log |
| `sources.lock`, `rootfs.lock` | pinned git trees and the pinned Arch Linux ARM tarball |
| `PROGRESS.md` | the long account, with the handoff section at the top |

`src/` and `out/` are local and gitignored, as are the console photos.

## Scripts

| Script | Does | Touches the tablet |
| --- | --- | --- |
| `fetch-sources.sh`, `fetch-alarm-rootfs.sh` | fetch the pinned trees and the verified Arch Linux ARM tarball | no |
| `build-kernel.sh`, `build-initramfs.sh` | kernel and modules; initramfs and `out/recovery.img` | no |
| `pack-recovery.py`, `verify-recovery.py`, `verify-initramfs.sh` | packer and offline checks | no |
| `build-packages.sh`, `build-rootfs.sh` | packages and the root image, in aarch64 containers | no |
| `hw-matrix.py` | what the build has for every enabled device | no |
| `rootfs-to-tablet.sh`, `rootfs-to-tablet-shell.sh` | copy the root image into userdata through Android or the deliberately stopped initramfs, then record its extents | replaces one file in `/data` |
| `rootfs-to-tablet-native.sh` | copy a checked root image directly to GPT `userdata` from the recovery shell | replaces all data on `userdata`, including any existing native installation |
| `flash-recovery-adb.sh`, `flash-recovery-shell.sh` | write `recovery` from Android, or from the running tablet | writes `recovery` |
| `lineage-recovery-check.sh` | read-only: what is in `recovery` and what could rewrite it | no writes (adb root, read) |
| `sync-modules.sh`, `tablet-deploy.sh` | put modules, overlay and packages on the running Arch | writes `/usr`, `/etc` |
| `arch-smoke.sh`, `usb-http-proxy.py` | test systemd and `pacman` over the cable | installs one package |
| `venus-smoke.sh` | test H.264 encode and decode with the already loaded Venus driver | creates temporary synthetic video under `/run` |

## Build

The kernel is Linux 7.2.13 from [pulpoff/linux-gts4lv](https://github.com/pulpoff/linux-gts4lv)
at the commit in `sources.lock`, configured with `defconfig`, then
`arch/arm64/configs/sdm670.config`, then `device/gts4lvwifi/kernel.config`.

```sh
scripts/fetch-sources.sh
sudo apt-get install -y gcc-aarch64-linux-gnu bc bison flex libssl-dev
scripts/build-kernel.sh                  # Image.gz, DTB, modules
scripts/build-initramfs.sh               # also writes out/recovery.img
python3 tests/test-pack-recovery.py
scripts/verify-initramfs.sh && scripts/verify-recovery.py out/recovery.img
```

The root image and the packages need Docker with the aarch64 binfmt handler
(`docker.io`, `qemu-user-static`, `binfmt-support`):

```sh
scripts/fetch-alarm-rootfs.sh
scripts/build-packages.sh
scripts/build-rootfs.sh
scripts/build-omarchy-rootfs.sh
```

The Omarchy build verifies the pinned package versions, SHA-256 sums and pacman
signatures from `device/gts4lvwifi/rootfs/omarchy-packages.lock`, applies and checks
the mobile patch series, then runs both rootfs verifiers. The image deliberately
ships with `root` and `alarm` locked. SSH permits key authentication only.

### Venus smoke test

On the running tablet, load `venus_core` with `modprobe` after
`gts4lv-firmware.service` is active. Run `scripts/venus-smoke.sh` from the host
to check H.264 encode, decode and end-of-stream handling over USB SSH. Pass
`720p` or `1080p` to test those sizes at 30 fps, or omit the argument for `480p`.
The test compares all 60 decoded frames with a software reference. It uses
`-readrate 1 -fps_mode passthrough` for FFmpeg because unpaced reads can return
short output. See the [native deployment record](PROGRESS.md#regular-kernel-deployment).

The FFmpeg capture-startup patch passed 40 unpaced Venus trials on each of
FFmpeg 9.0.2 and 9.1. Run `scripts/build-packages.sh --with-ffmpeg` to build the
local `ffmpeg 2:9.1-2.1` package alongside the Qualcomm packages. The build pins
the Arch Linux ARM recipe and the FFmpeg source archive. The rootfs builder
picks up the result from `out/repo/aarch64/`.
See the [build and test record](PROGRESS.md#ffmpeg-capture-startup-2026-12-01).

Pass `seek-h264` or `seek-h265` to exercise GStreamer seeking on a synthetic 720p MP4.
The tablet uses PyGObject for the live pipeline and FFmpeg for the software reference.
These modes check forward and backward seeks, keyframe seeking and playback after
end-of-stream. [Decoder seeking results](PROGRESS.md#decoder-seeking)

Pass `resize-h264` or `resize-h265` to check a single stream switching from 480p to
1080p and back. The test verifies both the dimensions and the pixels of all 144 frames.
[Dynamic resolution test results](PROGRESS.md#dynamic-resolution-changes)

### Camera preview

Run one of these commands from a terminal in the tablet's Wayland session.

```sh
/usr/local/sbin/gts4lv-camera preview rear
/usr/local/sbin/gts4lv-camera preview front
```

The preview uses a 640×480 libcamera stream through PipeWire and rotates it
to follow the built-in display while the window is open. Press Ctrl+C in the
terminal to stop it. The device rootfs loads the system DMA heap, grants access
to the active seat and selects CPU colour conversion in WirePlumber. The
sensor colour bars were greyscale with the default EGL conversion and regained
their colours with the CPU path.
[Camera test results](PROGRESS.md#colour-conversion)

The preview releases the camera when DSI-1 powers off and reopens it after wake.
Capture while the display is off remains open. [Display power tests](PROGRESS.md#display-power-and-camera-capture)

## Native installation

The normal file-backed root is useful for bring-up because Android userdata
survives. Once that is no longer required, build a recovery that mounts the
same GPT `userdata` partition directly:

```sh
ROOTFS_VARIANT=omarchy GTS4LV_ROOT_MODE=native scripts/build-initramfs.sh
ROOTFS_VARIANT=omarchy GTS4LV_ROOT_MODE=native scripts/verify-initramfs.sh
scripts/flash-recovery-shell.sh --reboot
# wait for the recovery USB shell on 172.16.42.1:23
ROOTFS_VARIANT=omarchy scripts/rootfs-to-tablet-native.sh --reboot
```

`rootfs-to-tablet-native.sh` discovers the unique GPT partition named
`userdata`, checks its capacity, writes the image only there, and checks the
exact SHA-256 through the tablet before it reboots. On this tablet it is
`/dev/mmcblk0p57` (51.2 GiB); it never accepts a manually supplied block node.
The native recovery stays at the USB shell if the installed root has no
module index for the running kernel release.
The initial 16 GiB ext4 image can be expanded online once Arch is up with
`resize2fs /dev/mmcblk0p57`. The recovery shell stays available if a transfer
is interrupted, but the former Android/Lineage user data cannot be recovered.

Run `scripts/rootfs-to-tablet-native.sh --image PATH --check` with the tablet in
recovery to verify the model, native boot mode, kernel module release and target
capacity before writing. It also checks that `userdata` is unmounted. Use
`scripts/flash-recovery-shell.sh --check PATH` to check a recovery image and its
target partition before writing. The host tools use the Python transport if `nc`
is unavailable.

A local release directory can be checked before either partition is written.
Place `recovery.img`, `rootfs.img`, `rootfs.tar` and `packages.txt` together and
run `scripts/verify-native-release.py <directory>`. It checks the recovery's
native mode, the kernel release against the archive's modules, each module and
the depmod index in the ext4 image, the recovery's early modules against the rootfs,
and the existing rootfs verifiers. Pass `--kernel-modules`
with the built `lib/modules/<release>` directory to compare every module byte
for byte with the archive.

Set `KERNEL_OUT` and `RECOVERY_OUT` when building an initramfs from a separate
kernel build. Use the same `RECOVERY_OUT` with `scripts/verify-initramfs.sh`.
For a diagnostic recovery with a distinct kernel release, stage its modules
with `scripts/sync-modules.sh --stage --module-tree PATH` while Arch is running.

On a machine with less than 12 GB of RAM the kernel script uses `-j2`. GitHub
Actions has two workflows: `static` (shellcheck, yamllint, the C tools, the
packer tests, a guard against tracked photos, images and keys) and `kernel`
(started by hand, `Image.gz` and the DTB without modules).

## Safety

Flashing and rewriting a partition are for the owner's own tablet, with the
rollback copy in `out/` and the recovery steps in `docs/RECOVERY-RUNBOOK.md`.
The bootloader chain, calibration, `efs`, `persist` and the modem's firmware
are never written. Samsung firmware is read from the tablet's partitions at
boot and never copied into the image or this repository. Licences and where
each piece comes from: `docs/LICENSES.md`.
## Test-image password

For the local hardware-test workflow only, create the ignored file
`out/keys/alarm-test-password` with mode `600`, then build with:

```bash
GTS4LV_TEST_ALARM_PASSWORD_FILE="$PWD/out/keys/alarm-test-password" \
  scripts/build-omarchy-rootfs.sh
```

Verify that intentional test image with:

```bash
scripts/verify-rootfs.py --allow-test-alarm-password out/rootfs-omarchy/rootfs.tar
```

The file's single line becomes `alarm`'s graphical-unlock password. It is
intentionally never committed; without this explicit variable, both interactive
accounts remain locked and Omarchy's restricted sudo policy stays in effect.
