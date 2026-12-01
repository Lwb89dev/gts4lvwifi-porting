# gts4lvwifi port progress

Updated 2026-12-01, branch `feat/gts4lvwifi-mainline-bringup`.
This is the single narrative of the work performed on the SM-T720. Line-by-line measurements are in
`device/gts4lvwifi/NOTES.md`; the rollback runbook is in `docs/RECOVERY-RUNBOOK.md`.

### Owner rules

- **The tablet is disposable, within limits.** `recovery`, `userdata` and files below `/data` (the
  rootfs) may be written and the tablet may be rebooted without asking every time. **Never** touch the
  bootloader, calibration, `efs`, `persist` or modem firmware: this PC cannot recover them. Verify the
  device identity before every write (`adb -s <tablet-serial>` when another phone may be connected),
  and keep rollback copies in `out/`.
- **One subsystem at a time**, one variable per attempt, and document what was written.
- **Do not operate independently outside the project** inside `/home`, `/etc`, `/root` or `/usr`
  (for example the owner's home directory): explicit permission is required each time. Destructive
  `rm -rf`-style commands against those paths always require a fresh yes. This also applies to diagnostics.
- **The repository is not covered by the hardware permission:** no push, history rewrite, photos or
  serials may be published without a request. Console photos (`photo_*.jpg` at the root) stay local and
  ignored by Git; transcribe their text into `docs/CONSOLE-LOG.txt` with date and time. Wi-Fi credentials
  and keys never belong in the repository.
- **Never in the repository:** Wi-Fi passwords, the home-network name, Bluetooth addresses (tablet or
  phone) and gadget MACs. Before every commit run a scan for `psk`, `passw` and MAC-like strings.
- **Code:** no more than three indentation levels (early returns and smaller functions). Do not copy
  code from pulpoff (licence is undeclared; see `docs/LICENSES.md`); consult it only for ordering and parameters.
- Do not read the host PC's system journal.
- The owner speaks Italian and is not a measuring instrument: do not ask for frequencies or technical
  terms. For sound ask only whether it is audible and from where; for the display ask what is visible.

### Working on the tablet

- Over USB the tablet is `172.16.42.1`; the PC address is assigned by the tablet's DHCP server:
  `ssh -F /dev/null -i out/keys/gts4lv_ed25519 -o IdentitiesOnly=yes root@172.16.42.1`.
  The key is under ignored `out/`. If Arch does not answer, the initramfs shell is on telnet port 23.
  Use `boot-android` only from the file-backed setup.
- The clock starts in 1977 because the PMIC RTC is not writable. With Wi-Fi,
  `systemd-timesyncd` sets it from NTP in roughly ten seconds. Without Wi-Fi, set it from the PC before
  running `pacman`; traffic can go through `scripts/usb-http-proxy.py`.
- Wi-Fi credentials are only on the live tablet in `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf`
  (mode 600, hashed). A new image needs the file recreated with `wpa_passphrase`; it is never committed.
  The unit is started by udev when `wlan0` appears, not enabled manually.
- `scripts/run-with-log.sh <dir> '<command>' [seconds]` runs a tablet command while streaming `dmesg -w`
  to the PC. Use it for attempts that could reset the tablet.
- Kernel workflow: `scripts/build-kernel.sh` applies the patches in `device/gts4lvwifi/kernel/`, then
  `scripts/build-initramfs.sh` packages recovery; use `scripts/verify-recovery.py` and
  `scripts/flash-recovery-shell.sh --reboot` from a live tablet. Before rebooting into a new release,
  stage modules with `scripts/sync-modules.sh --stage`.
- Rootfs workflow: `scripts/build-rootfs.sh` (Docker plus qemu-user) and `scripts/verify-rootfs.py`;
  `scripts/rootfs-to-tablet.sh` copies it into `/data` from Lineage. The guarded
  `scripts/rootfs-to-tablet-shell.sh` path performs the same replacement from the deliberately stopped
  initramfs, avoiding an Android boot; it requires an explicit run because the old image may be removed
  before the 12 GiB transfer.
- Tablet helpers under `device/gts4lvwifi/rootfs/overlay/usr/local/sbin/` include
  `gts4lv-firmware`, `gts4lv-modem`, `gts4lv-dsp`, `gts4lv-tone`, `gts4lv-audio`,
  `gts4lv-display` and `boot-android`.

### Subsystem status at the handoff

| Subsystem | State | Evidence |
|---|---|---|
| Arch boot, USB, SSH and networking | Working | Many boots and recovery tests |
| Wi-Fi (WCN3990) | **Working**: 5 GHz association, DHCP, HTTPS, about 60 Mbit/s, reconnect and automatic reconnect after reboot | Measured; held for five hours |
| Bluetooth | The native installation paired with the development PC and reconnected on request after a tablet reboot. Phone audio through the tablet speakers was verified on the older file-backed image | Both BlueZ instances reported paired, bonded and connected after the PC reconnected |
| Modem DSP | Stable and started by a unit | Measured |
| Battery/charging (SM5705) | Working | Measured |
| Touch (FTS1BA90A) | Custom interrupt-driven driver with persistent DSI-1 `transform=3`. Touch worked after display wake. Edge coverage remains open | Owner, `touch-summary.py`, Hyprland capture |
| Display (`msm` plus panel) | **Working** with SMPTE bars, brightness, refresh, VT8 text and Power-key display off/on in Hyprland | Owner |
| GPU | **Working**: Freedreno FD615, OpenGL 4.6/ES 3.2, Turnip Vulkan 1.3, no software fallback | `scripts/gpu-smoke.sh` |
| Speaker audio | **Working** with protection DSP and PipeWire; all four speakers produce sound; the automatic path starts before SDDM with a -12 dB hardware ceiling and 0 analog gain | Owner, PipeWire and I2C registers |
| Internal codec and microphone capture | **Blocked**: both capture and playback through the internal codec crash the ADSP with an AHB bus hang in `0x62ec00xx` (`0x62ec001c`/`0x62ec0028`) even when `INT3` bit-clock and `LPAIF_DIG_CLK` return 0; Q6AFE core clock (`0x100f3`) and `0x100f4` votes are rejected | Eight crashes and four clock probes measured. Bluetooth and USB headsets use separate paths |
| ADSP | Starts and stops cleanly when handled by name | Measured |
| SSC sensors | Working after synchronized testing: light, magnetometer, compass, accelerometer and autorotation; `libssc 0.4.4-1.1` survived ADSP crash/stop without SIGSEGV; no proximity sensor | `ssccli`, D-Bus and live rotation tests |
| Suspend/resume | **Power-key and RTC wake verified** with the ADSP stopped and `cpu-sleep-0-0` disabled (WFI-only). The power-key trial exposed amplifier timeouts after resume. Systemd sleep remains disabled (`CanSuspend = no`) | `pm_test=platform`, four RTC cycles and one power-key cycle |
| microSD | Card insertion, desktop automount, read/write and mount after reboot verified | A 14.9 GiB SDHC card on `mmc1` negotiated SDR104. An 8 MiB write and direct readback had matching SHA-256 |
| Bluetooth audio | PC-to-tablet A2DP playback worked through the tablet speakers on `native2`. Tablet-to-headset and native phone playback remain open | Owner and PipeWire |
| USB host | Forced host mode registered the xHCI root hubs. The attached flash drive did not enumerate | USB role switch and kernel log |
| Cameras and video codec | Both cameras feed upright 640×480 Wayland previews and record H.264 through GStreamer. OBS recorded the front camera at 720p. Venus passed unpaced FFmpeg hardware decode with the patched package | Owner, GStreamer, OBS and FFmpeg frame hashes |
| Poweroff/reboot | Working: reboot returns normally; secure PS_HOLD performs a real shutdown, and a cable-triggered cold boot is intercepted in display-off/USB-off charging mode instead of restarting Omarchy | PMIC reason registers and live poweroff tests |
| M8 Omarchy | The exact audio-inclusive image passed a clean reinstall, hands-off boot and reboot with systemd running, zero failed units and the mobile graphical/audio stack active | Offline verifiers and live tablet |
| M9 packages/CI | Partial: build and verification scripts exist; final release workflow remains | Repository |

### Lessons that matter

- **Never play audio without reading the volume.** Amplifier scale: 817 = 0 dB, 497 = -40 dB,
  337 = -60 dB, 0.125 dB per step. `gts4lv-tone` limits playback to -12 dB (or -24 dB without DSP).
- **Do not leave the ADSP running across a reset.** The Samsung bootloader can loop until Power + Volume
  Down. `gts4lv-adsp-stop.service` stops it during shutdown; after a crash wait for `running` before stopping.
- **Wi-Fi needs Samsung board data.** `board-2.bin` from linux-firmware resets the SoC; Samsung's
  `bdwlan.bin` works and is protected with pacman's `NoExtract`.
- **Touch polling is unsafe.** Timed queue reads with the controller scanning reset the tablet in three
  of four trials; the interrupt path is stable.
- `msm` does not unload cleanly with `rmmod`; reboot returns to simpledrm.
- Remoteproc numbers and I2C bus numbers change between boots. Scripts must resolve by name or address.
- A wrongly enabled `wpa_supplicant@wlan0` delayed SSH by 90 seconds; udev now starts it after `wlan0` appears.
- WirePlumber must start the card in Pro Audio and present a stereo FL/FR sink; its logind seat check is
  disabled for the mobile session.

### Current practical state

The 12 GiB M8 rootfs built for the earlier file-backed deployment contains the patch-compatible,
cryptographically pinned Omarchy 4.0.6-1, Omarchy Mobile shell 0.2.100, mobile Hyprland 0.57 and
Mesa/Turnip ALARM 26.2.6. A live session uses DSI-1 at 2560×1600, mobile scale 3, with MSM/FD615,
Quickshell and squeekboard.

The display service runs before SDDM. SDDM is enabled and automatically starts the `alarm` Wayland
session; the clean hands-off reboot reached systemd `running` with zero failed units. The Omarchy lock
timeout is 600 seconds and Stay Awake remains available as a quick setting.

The ALARM account predates the Omamobile packages, so upstream firstboot had never created its mobile
profile marker. The image now removes that marker precondition from the idempotent user setup unit and
runs a device finalizer after it. The live account has all 13 Omamobile plugins, phone window rules,
squeekboard, the unsupported-suspend toggle and the ten-minute lock timeout.

Suspend is not exposed: the only s2idle attempt powered the tablet down without a working resume, so
systemd rejects suspend, hibernate and their hybrid variants. Poweroff is separate and now works. The
Qualcomm PON driver programs both PMICs for `SHUTDOWN`, Samsung firmware deasserts PS_HOLD through SCM,
and fresh reason registers prove the real shutdown. A full PMIC cycle restores CBLPWR and an attached
cable starts a new cold boot despite the runtime trigger mask. A rootfs marker lets initramfs recognize
that case and remain in display-off/USB-off charging mode instead of starting Omarchy; removing VBUS
completes shutdown and Power continues the normal boot.

Release builds lock the account passwords and use key-only SSH. Set any graphical unlock password
locally on the tablet.

At the start of testing on 2026-11-30 the SM-T720 was already running Omarchy with the GPT `userdata` partition
(`/dev/mmcblk0p57`) mounted directly as ext4 at `/`. The expanded filesystem reported 51 GiB with
41 GiB available. The installed recovery matched the verified local `out/recovery.img` over all
17,408,000 image bytes (SHA-256 `3a91b1e90c8b01cb16dd9e7e19d84abe483358dfda56e7bd77edaffd5526ab18`).
A controlled reboot into recovery changed the boot ID, returned to the same native root, cleared the
boot-attempt marker and reached systemd `running` with zero failed units. SDDM opened an active
Wayland session on seat0. Hyprland, Quickshell, squeekboard, PipeWire, WirePlumber, NetworkManager,
Bluetooth and speaker initialization were running. This session read recovery and rebooted the native system.

### Next blocks, in order

1. Validate camera colour and exposure with a reference scene. Find a rear-camera OBS mode
   that yields usable frames and isolate the CAMSS resource tied to DSI-1. The tested
   `MASTER_CAMNOC_HF0_UNCOMP` and `gcc_camera_axi_clk` votes were insufficient with the display off.
2. Verify tablet-to-headset Bluetooth playback and phone audio on the native installation. Internal codec
   capture remains blocked by the `0x62ec00xx` AHB hang.
3. Restore the TDM speaker path after `s2idle`, then validate a `systemd-sleep` ADSP stop/start
   hook and measure battery drain before enabling WFI-only sleep.
4. Verify touch along the edges and bring up automatic USB host role and OTG VBUS.
5. Build and verify the final release artifacts from a clean checkout at the release commit, then
   install and run the full post-install check on the tablet.

The [completion report](docs/PORTING-ROADMAP.md#completion-report) gives the acceptance checks for
the first release and records the remaining hardware work.

The following historical sections record the evidence that led here.

## Objective and constraints

Port Omarchy (Arch Linux ARM, Hyprland and a mainline kernel) to the Samsung Galaxy Tab S5e Wi-Fi,
SM-T720/SM-T720N, codename `gts4lvwifi`, Snapdragon 670, Adreno 615, 4 GB RAM, single-slot eMMC and
2560×1600 AMOLED. LTE SM-T725 is a different board and out of scope.

The first success was a USB shell; display, GPU and touch followed. Linux uses pulpoff's
`linux-gts4lv` pinned at `36f309c07087`; Derek Ross's Tensor/Pixel kernel is not used. The Samsung 4.9
Lineage kernel is reference only. `tools/install-phone` is forbidden because this tablet has no A/B slots.

The original file-backed deployment wrote `recovery` and files below Android's encrypted `/data`.
The later native installation replaced the contents of `userdata` with the Arch ext4 filesystem.

## Build machine and measured tablet

The host is an HP OMEN 16 running Pop!_OS 24.04. The distro cross compiler is
`aarch64-linux-gnu-gcc` 13.3.0 with binutils 2.42, `bc`, `bison`, `flex` and `libssl-dev`. `shellcheck`,
system `dtc` and `dt-validate` were initially absent, so `dtbs_check` was not run. The kernel `dtc`
confirmed `compatible = "samsung,gts4lvwifi", "qcom,sdm670"`.

Measured Android state on 2026-11-04:

| Fact | Value |
|---|---|
| Model | SM-T720, `ro.product.device=gts4lvwifi`, `gts4lvwifixx` |
| System | LineageOS `22.2-20260909-NIGHTLY-gts4lvwifi`, Android 15, userdebug |
| Android kernel | `4.9.337-ga30605a54f3b` |
| SoC | Qualcomm SDM670 |
| RAM | `MemTotal` 3735364 kB |
| Bootloader | `T720XXS2DUH1`, unlocked, `verifiedbootstate=orange`, `flash.locked=0` |
| Slot | Empty `ro.boot.slot_suffix` |
| `/data` | ext4, `fileencryption=ice`, about 49 GB with about 29 GB free |
| eMMC | `soc/7c4000.sdhci`; the SD fstab node is `8804000.sdhci` |

| Partition | Node | Bytes |
|---|---|---:|
| boot | mmcblk0p48 | 67108864 |
| recovery | mmcblk0p49 | 72744960 |
| dtbo | mmcblk0p47 | 8388608 |
| vbmeta | mmcblk0p23 | — |
| misc | mmcblk0p34 | — |
| system | mmcblk0p50 | 4932501504 |
| vendor | mmcblk0p51 | 939524096 |
| product | mmcblk0p52 | 629145600 |
| cache | mmcblk0p53 | 419430400 |
| userdata | mmcblk0p57 | 54951656960 |

`recovery` is not 64 MiB: 67,108,864 is `boot`. PIT calls recovery `RECOVERY`, id 49, 142080 512-byte
blocks. The tablet shell's arithmetic is 32-bit and overflows for `system` and `userdata`.

The safe recovery backup procedure writes with `dd` on the Android device to `/data/local/tmp`, pulls it,
then compares the reread; `adb exec-out dd` returned a 4,171-byte page and is not safe for this partition.

### Android boot header and DTBO

Lineage `boot` and `recovery` use header v1, page 4096, kernel offset `0x8000`, ramdisk offset
`0x02000000`, tags offset `0x01e00000`, no second stage and name `SRPSA14B001`. Live recovery `os_version`
is `0x1e0001a8` (Android 15.0.0, August 2026 patch). `boot` has no recovery DTBO; Lineage recovery has a
1,305,887-byte overlay at offset 29,597,696, identical to the first 1,305,887 bytes of `dtbo`.

The checked-in `device/gts4lvwifi/lineage-recovery-dtbo.img` has SHA-256
`bca502bdea00d1e629fb3b04f8a0734d0e4bb47b5ff220e6539f7abc33efe3f4`. The packer rejects wrong page,
header, DTBO or size. The command line is
`console=tty0 fw_devlink.sync_state=timeout clk_ignore_unused pd_ignore_unused panic=10`.

### Offline artifacts

The pinned source trees are:

| Tree | Commit | Role |
|---|---|---|
| pulpoff/linux-gts4lv | `36f309c0708764886b6528b9ef0603bb73cc4731` | Kernel and board DTS |
| Lineage `android_device_samsung_gts4lvwifi` | `b54236c99ffb18aab2387833274cca7009c6c17c` | Wi-Fi product, `lineage-22.2` |
| Lineage common device | `d1b339be7abea07f62fef2bee3b7a2006694df67` | Partitions, header, fstab |
| Lineage `android_kernel_samsung_sdm670` | `a30605a54f3b92627d868f169c72ef9c6ef82123` | Reference DTS/defconfig |
| derekross/omarchy-mobile | `e7ad2759cb73f4b6449234c94dbaf2428ac33cb9` | Userspace reference |

The PHY recovery image used `Image.gz` 13,458,503 bytes, DTB 101,142 bytes and combined image 13,559,645
bytes. The later I2C-GPIO image used `Image.gz` 13,463,509 bytes, combined image 13,564,651 bytes,
initramfs 1,861,094 bytes and recovery SHA-256 `63028e49dcf8c2f414223f961ac0d6f8b1e488bef28aa11544da336fca61e18e`.
The later qcom-pon image used initramfs 2,129,613 bytes and recovery SHA-256
`4908aecf34eaec7a5f3374f8b3f6e91d4125b101ecd425c5d52a97dc4930d4a5`.

Offline `tests/test-pack-recovery.py`, `scripts/verify-initramfs.sh` and `scripts/verify-recovery.py`
passed for these images.

## Initial boot history

The first GCC 15 image produced a black screen and no USB. The distro-GCC simpledrm image also lacked
USB. Built-in ramoops produced a terminal and then a power-off; the Samsung bootloader erased the RAM
buffer on a hard reset. The cause of the USB deferral was then identified: `dwc3` was built in but
`CONFIG_PHY_QCOM_QUSB2=m` was not in the initramfs. Adding it brought up the gadget, but the MUIC did not
switch because `CONFIG_I2C_GPIO` was disabled.

Enabling `CONFIG_I2C_GPIO=y` created `i2c-charger`; `muic-usb` wrote `MANSW1=0x24` at address `0x25`.
The first successful shell showed product `gts4lvwifi first light`, USB NCM/RNDIS/ACM, `usb0 172.16.42.1`,
8 CPUs, 3.6 GB RAM, eMMC partitions, simpledrm and no Android partition mounted. Recovery was reread and
matched byte-for-byte. `boot-android` returned to Lineage with `sys.boot_completed=1` and
`ro.boot.boot_recovery=0`, closing M5.

The permanent initramfs then loaded `qcom-pon` and included `rebootmode` and `boot-android`. This removed
the previous warm-reset ambiguity and made the Android return path independent of temporary files.

## M6: Arch Linux ARM rootfs

The rootfs is an ext4 image in `/data/lost+found/gts4lv/rootfs.img`, mapped through the custom `dmlinear`
path after the initramfs verifies extents. It uses Docker plus qemu-user, removes the Arch kernel and
unused firmware, adds `linux-firmware-qcom`, locks root and alarm passwords in the base image, installs
key-only SSH, configures USB DHCP and includes the matching kernel modules.

The first attempt failed because `switch_root` was not executed as PID 1; adding `exec` fixed it. The
kernel initially lacked Landlock, so pacman failed; `CONFIG_SECURITY_LANDLOCK=y` fixed pacman. The M6
acceptance test passed: systemd running, zero failed units, SSH over USB, package installation with keyring
and integrity checks, and a verified return to Lineage.

Storage options were compared: microSD, a file in `userdata` through dm-linear, repartitioning and a RAM
rootfs. RAM was recommended for the first experiment, but the working path became the verified file in
`userdata`; the partition itself was not reformatted.

## M7 hardware history

### Modem and Wi-Fi

The first modem tests reset the tablet only when `ath10k_snoc` used generic `board-2.bin`. Running the
modem without ath10k stayed stable for 167 seconds. With Samsung's `bdwlan.bin` as `board.bin`, ath10k
reported board API 1, firmware ready and `wlan0`; the tablet remained stable for 172 seconds. The image
therefore excludes `board-2.bin` with pacman's `NoExtract` and starts the modem through a guarded unit.

The final live test associated on 5 GHz in about 12 seconds, obtained DHCP, had DNS and HTTPS, pinged at
about 27 ms and downloaded at about 60 Mbit/s. Disconnect/reconnect worked, NTP set the clock and a reboot
restored SSH at 7 seconds and Wi-Fi at about 20–25 seconds. The modem and Wi-Fi survived 5.3 hours of uptime.

### Bluetooth and video

`hci_uart` loads the Qualcomm firmware and brings up `hci0`. BlueZ saw nearby devices and the owner's phone
was paired and trusted. After PipeWire and WirePlumber were corrected, phone music played through the tablet
speakers. Reconnection after tablet reboot, source/headphone mode and HFP remain untested.

`venus_core` loads `venus_dec` and `venus_enc` after `venus.mdt` is exposed from the tablet's own firmware
partition. On the current image this logs `non legacy binding` but creates no encoder/decoder node, so video
decode is not usable yet. CAMSS registers the `s5k4ha` front and `s5k3m5` rear sensors with a complete media
graph. Once the raw media formats and CSI routes are configured, each sensor captures one frame to `/dev/null`;
the original unconfigured attempt returned `-EPIPE`. Preview/conversion and a camera application remain open.

### Touch

The FTS1BA90A answers Samsung's ID command (`53 54 39 36`) at I2C address `0x49`. The custom GPL-2.0
driver resets the controller, waits for ready, validates the ID, decodes events and reports native axes
0..1599 by 0..2559 through multitouch slots. The device-tree interrupt is GPIO 123, active low.

Polling queue reads reset the tablet in three of four trials. The interrupt path survived five minutes and
the owner's test produced 628 decoded events: 22 presses, 584 moves, 22 releases, up to three fingers,
no stuck slots and no error events. Later evdev testing produced 19,153 events, 173 contacts and four-finger
operation. Hyprland received the complete stream after the persistent `transform=3` calibration.

### Display and GPU

The panel driver needs `handover=1`; after MSM loads, one DPMS off/on cycle reinitialises the panel. The
owner confirmed complete SMPTE bars rotated 90 degrees, no seam between DSI halves, brightness values
160/100/40/255/160 without artifacts and roughly 63 Hz with frames (29 Hz at rest). `modetest -v` itself
flickers by design. Text fbcon on `msmdrmfb`, compositor off/on and tearing remain open.

After `gts4lv-display start`, render node `renderD128` reports Freedreno FD615, OpenGL 4.6/ES 3.2 and
Turnip Adreno 615 Vulkan 1.3. Hyprland, Quickshell and squeekboard run through this hardware path; no
llvmpipe fallback was observed.

### Audio

The ADSP starts in 0.4 seconds and exposes APR services and FastRPC. Loading `pinctrl_sdm670_lpass_lpi`
creates the S5e card with speaker, headphone and microphone backends. The four CS35L41 amplifiers load
Samsung's protection firmware and tuning when linked under `cirrus/` and `DSP1 Preload Switch` is enabled.

The first tone incident exposed an unsafe volume command; all later helpers set and reread the volume before
playing. The LPI driver must be unloaded after the ADSP stops because its registers reset with the ADSP.
With the protection DSP in the path, three tones at -24, -18 and -12 dB worked after an initial silence;
the owner heard two. All four speakers were independently confirmed to produce sound, but exact FL/FR/RL/RR
physical mapping is not fully established.

Every attempt to use the internal digital codec, including microphone capture and playback through `hw:0,1`,
caused an ADSP fatal error: `ABT_dal.c:269:ABTimeout: AHB Bus hang`, address near `0x62…`. Replacing the
fixed codec clock with the real internal codec clock made the firmware reject the command and removed the
card, so that patch was reverted. Microphones and headphones remain blocked pending a safe codec solution.

### Battery and firmware

The SM5705 reports charging, 96%, 4.27–4.29 V, +336…+468 mA, 28.5 °C and 7.04 Ah design capacity. The
tablet charges under Linux. `gts4lv-firmware` mounts modem, APNHLOS and vendor read-only and exposes the
required `mba.mbn`, `modem.mdt`, `adsp.mdt`, `venus.mdt` and `a615_zap.mdt` paths without copying firmware.

## M8 Omarchy Mobile

The first 12 GiB image installed 930 packages: Omarchy 4.5.0-3, Omarchy Mobile shell 0.2.100, mobile
Hyprland 0.57, Mesa/Turnip ALARM, Quickshell and squeekboard. The resolver exposed an ABI mismatch:
Omarchy stable carries Aquamarine ABI 14 while current mobile Hyprland needs ABI 15, so Aquamarine,
hyprtoolkit, hyprland-guiutils and the Hyprland portal are pinned to Arch `extra` together with Mesa.
Keyring checksums and fingerprints are in `device/gts4lvwifi/rootfs/omarchy-repos.lock`.

The display service is ordered before SDDM. SDDM remains disabled at boot by design. A manual session
showed DSI-1 2560×1600 at scale 3.2 with MSM/FD615, Quickshell, squeekboard and working touch.

The SSC stack initially appeared frozen because motion was not synchronised with capture. During synchronised
tests 263 accelerometer samples changed (X 6.364..7.185, Y -1.006..-0.239, Z 6.636..7.496 m/s²), the direct
gyroscope changed on all axes and D-Bus emitted `normal`, `right-up`, `normal`. The Samsung matrix
`x=-y, y=-x, z=-z` is supplied through udev; the read-only registry and `persist` were restored after tests.

Generic Omarchy autorotation used the wrong direction for the native-landscape panel. The device-specific
service maps `normal=0`, `left-up=3`, `bottom-up=2`, `right-up=1`, and keeps touch at `(monitor + 3) mod 4`.
The owner confirmed that image and touch are correct in every live rotation. `omamobile-autorotate.service`
is enabled and active for `alarm`.

### Final rebuild, reinstall and automatic graphical boot

The first image could not be reproduced unchanged after Omarchy 4.5 was republished: Omarchy Mobile
0.1.32's 27 patches no longer applied to it. The build now pins signed Omarchy 4.0.6-1 and settings
4.0.6-1 by exact URL and SHA-256 in `omarchy-packages.lock`, checks the installed versions and protects
them with `IgnorePkg`. A clean build installed 983 packages and all 27 patches applied without conflict;
both rootfs verifiers passed.

The final 2026-11-07 rebuild produced a 12 GiB image
(`2d18c316de543f6dd39bd208852afd5e2e94918dd04e2bd4314a939e9ad093f3`), which was copied to the
SM-T720 and verified there. FIEMAP produced 5,314 extents covering the full
12,884,901,888 bytes. The resulting recovery image
(`0e7d18044942b3859422c24f6111d3232ad2b5344086550daa9be0b721881214`) was written only to
`recovery` and read back exactly before the final boot.

The immediately preceding image completed a hands-off boot and normal reboot. Systemd reported
`running`, no units failed, SDDM was enabled and active, and `alarm` had an active Wayland session on
seat0 with the graphical and autorotation user units active. The CPU stability fix, sensor stack and IIO
proxy were active; the touchscreen reappeared as event3. The audio changes were then deployed live and
survived a normal reboot: the speaker service finished before SDDM, loaded protection on all four
CS35L41 amplifiers and exposed `Tab S5e speakers` automatically through PipeWire at a -12 dB hardware
ceiling. The debug console was disabled and inactive. Effective sshd policy was key-only: root
`prohibit-password`, password authentication off and keyboard-interactive authentication off.

The audio-inclusive artifacts above were subsequently rebuilt, copied and read back exactly. A later
clean recovery write proved that the apparent first bootloop was not a rootfs regression. The exact
rootfs reached systemd `running` with zero failed units; SDDM, Hyprland, Quickshell, Omamobile, touch,
sensors, autorotation, PipeWire and all four protected speakers were active. Wi-Fi credentials remain
private and are not part of the image.

A clean build from the contents published as `8568ef5` then produced the installed rootfs image
SHA-256 `02817fe573919a3252c48b57308817882af00fcc834483dccfc1f7bce81d1336`, rootfs tar
`88ba87f1e5c0fbb9ae4fa03b8749a18558871fa9be57f7c7f64eb7d9ef5492d8` and package list
`8ab98a56f9fb593eeb0df476814d913cf1df4cbf9ce1ee404793f57a55a880f4`. It contains 983 packages,
passed `e2fsck` and both rootfs verifiers, was mapped with 6,062 exact fiemap extents, and booted to
systemd `running` with zero failed units.

### Mobile profile, suspend policy and real poweroff (2026-11-07)

The installed packages were already Omamobile, but `alarm` still used the desktop Omarchy shell profile:
the vendor setup service only ran when a firstboot marker already existed, while this image seeds the
pre-existing ALARM user directly. A systemd user drop-in now lets the idempotent setup run before every
graphical session. Its first successful run enabled the 13 mobile plugins, phone rules and squeekboard;
the device finalizer preserves the 600-second lock timeout and the suspend-off menu toggle.

The suspend report was reproduced as a failed s2idle resume, not a working shutdown path. Systemd sleep
policy now returns `CanSuspend = no` and rejects suspend, hibernate, hybrid sleep and suspend-then-hibernate.
After the clean reinstall and reboot, an explicit `systemctl suspend` returned failure without changing
the boot ID or system state.

The original poweroff reached `systemd-poweroff`, but the primary PMIC retained its hard-reset type.
The PON reboot notifier now selects shutdown for `SYS_POWER_OFF` and uses Qualcomm's 500-microsecond
programming delay. Samsung's SDM670 firmware requires the secure SCM PS_HOLD deassert call; the direct
MMIO fallback alone ended in a watchdog restart. With SCM, fresh registers recorded PS_HOLD shutdown
(`POFF_REASON=0x02`) followed by CBL power-on (`PON_REASON=0x40`). The runtime USB_CHG/CBLPWR mask is
lost across that full PMIC cycle, so initramfs now handles an intentional cable-only cold boot as an
off/charge state: display and USB stay off, removing the cable finishes poweroff, and Power starts Arch.
The final recovery (`2301de23fb46eaabd49a1b6641d3388e0074b13a3079ec7c5769a349190d2e76`)
was written only to `recovery` and read back exactly. With USB attached, poweroff removed the gadget and
kept it absent for the 35-second observation. Initramfs later logged the cable-only wake, registered
`pm8941_pwrkey` as `/dev/input/event1`, accepted one Power press and switched to Arch. The new boot reached
systemd `running` with zero failed units and no display-manager restart; the marker was gone, all 13 mobile
plugins, touch `event3`, accelerometer, light sensor, protected speaker sink and saved 30 percent software
volume were present. The owner then confirmed that image rotation and calibrated touch still followed
the tablet correctly.

## Rollback

If a boot does not return a shell and Lineage is needed:

1. Power off with Power + Volume Down; avoid a hard power cut if ramoops must be preserved.
2. Enter Download Mode with Volume Up + Volume Down while inserting USB, then confirm with Volume Up.
3. Verify `04e8:685d` and product `SDM710`.
4. Use Heimdall 2.0.2 to write only `out/lineage-recovery-before-mainline.img` to `RECOVERY`.
5. To enter the custom recovery from power-off, use Volume Up + Power; do not use `adb reboot recovery`.

The full command sequence, stop conditions and risks are in `docs/RECOVERY-RUNBOOK.md`.

## Git and publication

The bring-up branch is `feat/gts4lvwifi-mainline-bringup`. The local branch and its remote-tracking
ref were at `62f7bceef818f37cc5ad721554b6507ca888b244` at the start of the 2026-11-30 session.

## Venus on the native installation (2026-11-30)

After `gts4lv-firmware` exposed the tablet's own `venus.mdt` under the firmware search path,
`modprobe venus_core` bound `aa00000.video-codec` and registered both V4L2 codec devices.
The encoder was `/dev/video12` and the decoder was `/dev/video13` on this boot. Both were accessible
to the active Wayland user. The earlier probe's device listing was limited to the first ten entries.

GStreamer `v4l2h264dec` returned all 60 frames of a synthetic 640×480 H.264 stream. The raw pixels
matched FFmpeg's software decode byte for byte, but GStreamer timed out after issuing decoder STOP.
FFmpeg's `h264_v4l2m2m` decoder returned three frames from the same stream and gave a zero exit status.
GStreamer `v4l2h264enc` produced a stream with 56 decodable frames from 60 inputs. The boot ID stayed the
same and the kernel log recorded no Venus fault. The measurements used synthetic video in `/run`.

`scripts/venus-smoke.sh` checks the GStreamer decoder's pixels, clean exit, and encoder frame count over
USB SSH. An [upstream proposal for SDM845](https://lore-kernel.gnuweeb.org/lkml/20261122-b4-venus-eos-seek-v1-1-2e38912c7cf9@enser.io/)
uses a DMA-mapped empty input buffer to signal end-of-stream. The local experiment applies that approach
to the HFI v4 paths, where this kernel sends address zero. The three modules compiled with the live
kernel's configuration and matching vermagic using the workspace's GCC 15.3 toolchain. The original
kernel was built with GCC 13.3. The experiment is under `out/native-check/venus-backport/`, with an
apply-checked `hfi-v4-end-of-stream.patch` and three compiled modules. The live run of the smoke test
reproduced the timeout and short encode with the installed driver.

For the live comparison, the three experimental modules were loaded from `/run` after a fresh boot.
The first loading attempt stopped when udev loaded the installed encoder and decoder as soon as the
core registered them. The tablet took about two minutes to return over USB after the following
reboot. On the next attempt, pausing udev's execution queue during the three `insmod` calls ensured
that all three modules came from the same build. A transient systemd timer provided a controlled
reboot if the USB link dropped while userspace was still running.

The experimental modules passed `scripts/venus-smoke.sh` twice. GStreamer decoded all 60 H.264
frames, produced output byte-identical to software decoding and exited cleanly. The encoder produced
60 decodable frames and also exited cleanly. FFmpeg's `h264_v4l2m2m` still returned 3 of 60 frames
and reported exit status zero. Systemd remained `running` during the test. Logs are under
`out/native-check/venus-live/`.

The final reboot cleared the RAM staging directory and unloaded the experimental modules. The installed
Venus module files matched all three pre-test SHA-256 hashes. Omarchy returned to its native root and
an active Wayland session, with zero failed systemd units.

### Regular kernel deployment

Patch `0009` integrates the HFI v4 EOS change. It applies to the pinned sources and passes
`checkpatch`. The full `scripts/build-kernel.sh` build with GCC 15.3 produced the kernel, DTB
and 1,538 modules for `7.2.13-gts4lvwifi-venus1-g36f309c07087-dirty`. The native recovery reused the
existing initramfs userspace tools and included matching early-boot modules. The initramfs and
recovery verifiers passed.

The new module tree was staged beside the previous one. The three installed Venus modules
matched the build hashes. The verified rollback copy of the full previous recovery partition
is under `out/venus-release/prev/`. The new 16,887,808-byte recovery was written to `/dev/mmcblk0p49`
and read back with SHA-256 `f4d44805d36d061a55155ce0c13bbd21e0a4844cdfea861aae9a0b0a1af07ed6`.
The new kernel booted the existing native ext4 root, cleared `/boot-attempt` and reached an active
Wayland session with zero failed units. The live session exposed the protected speaker sink.
The OpenGL and Vulkan smoke queries reported Freedreno FD615 and Turnip Adreno 615.

After firmware setup, explicit `modprobe` loaded the three Venus modules from the new release's
installed module tree. GStreamer encoded and decoded all 60 frames and both pipelines exited
cleanly. FFmpeg 9.0.2's `h264_v4l2m2m` returned 60 software-identical frames from both MP4 and raw
H.264 in initial runs with `-fps_mode passthrough`. Repeated unpaced raw-stream runs with
passthrough intermittently returned short output, including 23 and 24 frames in a five-run comparison.
The five interleaved runs with `-readrate 1 -fps_mode passthrough` each returned 60 software-identical
frames. The updated `scripts/venus-smoke.sh` passed all three consecutive runs, checking paced
FFmpeg decode, GStreamer decode and GStreamer encode.
The cause of the intermittent unpaced runs remains open.
Logs and the verified recovery are under `out/venus-release/`.

The next live run extended `scripts/venus-smoke.sh` to 1280×720 and 1920×1080 at 30 fps.
At 480p, 720p and 1080p, both GStreamer and paced FFmpeg decoded all 60 H.264 frames,
with pixels matching the software reference. The GStreamer hardware encoder produced 60
decodable frames at each size. Two repeat runs at 1080p also passed every check.
Systemd remained `running` with the same boot ID.
Logs are under `out/venus-resolutions/`.

### Decoder seeking

The installed decoder played the start of a synthetic 720p H.264 MP4, then returned no
frames after the first flushing seek. The GStreamer trace showed OUTPUT and CAPTURE
stopping, followed by CAPTURE starting before OUTPUT. Patch `0010` resumes the deferred
capture queue when OUTPUT restarts, provided videobuf2 has already invoked the CAPTURE
start callback. [linux-media proposal for the same queue order](https://lists.openwall.net/linux-kernel/2026/09/28/2957)

An in-tree build with the running kernel's vermagic passed a temporary trial from `/run`.
The trial restored the original decoder. The rebuilt `venus-dec.ko` was then installed in
the running release's module tree and reloaded through `modprobe`. Its stored SHA-256 and
the running module's build ID matched the build. The original module is saved under
`out/venus-seek/rollback/`.

On the installed module, `scripts/venus-smoke.sh seek-h264` and `seek-h265` passed on
synthetic 1280×720, 30 fps MP4s using 8-bit video with B-frames and one-second GOPs.
Both tests sought forward and backward to exact frames on the same pipeline, reached EOS,
resumed after EOS, and snapped backward to the preceding keyframe. All 51 checked frames
per codec matched the software reference. H.264 encode and decode smoke tests also passed
again at 480p, 720p and 1080p. The boot ID stayed the same and systemd reported zero failed
units. The synthetic files were generated in RAM. Logs are under `out/venus-seek/`.

### Dynamic resolution changes

A single H.264 or H.265 stream went from 640×480 to 1920×1080 and then back to 640×480.
Both codecs decoded the first 96 frames correctly. Both failed when queuing the first batch
of 640×480 CAPTURE buffers after the last change. The GStreamer V4L2 trace showed all eight
MMAP allocations succeeding and all eight QBUF calls returning `EINVAL`.

Patch `0011` validates new buffers against the negotiated CAPTURE format before STREAMON.
The active queue still uses the firmware's current output buffer size. The in-tree decoder
passed a RAM trial, was installed and reloaded through `modprobe`, and passed the same tests
from disk. GStreamer delivered all 144 frames for each codec, with the expected sizes and
pixels matching the software reference through both changes. It reached end-of-stream in
both runs. The seek tests for both codecs and the H.264 1080p encode and decode checks passed
again. The previous decoder and test logs are under `out/venus-resolution-change/`.
[V4L2 stateful decoder specification](https://www.kernel.org/doc/html/latest/userspace-api/media/v4l/dev-decoder.html)

## microSD and host Bluetooth on the native installation (2026-11-30)

On the `-venus1` kernel the removable slot at `8804000.mmc` detected a 14.9 GiB SDHC card
in SDR104 mode and the desktop automounted its existing VFAT partition. The test wrote an 8 MiB
temporary file, called fsync, read it back with direct I/O and matched the SHA-256 of the input.
The test file was removed and the filesystem synced. This test covered the inserted card and its
existing filesystem.

The tablet and the development PC paired over classic Bluetooth with matching numeric
confirmation codes. Both BlueZ instances reported `Paired` and `Bonded`. A manual connection
from the PC made `Connected` true on both sides. Both adapters finished with discoverability off.

After an orderly tablet reboot, the SDHC card enumerated again and its VFAT filesystem was mounted.
Both Bluetooth peers retained their bonds. The adapters were disconnected when first checked, then
the PC connected again without pairing. BlueZ reported `Connected` on both sides and
`Discoverable` was off. The tablet was running with zero failed systemd units. Logs are under
`out/microsd-check/` and `out/bluetooth-check/`.

### Camera route follow-up

The camera graph on this boot exposed the two sensor drivers at different I²C adapter numbers
from those in the installed helper. A dynamic lookup found the rear sensor, but routing returned
`EBUSY`. On the next boot `csid0` was already linked to the front sensor's PHY when the raw
helper tried to assign it to the rear sensor. WirePlumber had opened the media graph. The normal
preview now asks PipeWire for the libcamera node identified by its device-tree sensor path.

## libcamera preview (2026-11-30)

WirePlumber detected both cameras at login. libcamera logged that its software ISP could not
create a DMA buffer allocator, so the first GStreamer attempts could not negotiate converted
video. The installed kernel already provided `system_heap` as a module. Loading it exposed
`/dev/dma_heap/system`, which originally allowed access only to root. [libcamera FAQ](https://libcamera.org/faq.html#why-do-i-need-dma-heaps-or-udmabuf)

After a temporary permission grant for the active Wayland user and a WirePlumber restart, both
cameras delivered 640×480 BGRA through their libcamera PipeWire nodes. The device overlay now
loads `system_heap` through modules-load.d and uses a udev `uaccess` rule on that heap. Applying
the rule after removing the temporary permission restored access through the active seat.

`gts4lv-camera preview rear|front` selects the requested node by device-tree path and sends its
converted frames to a Wayland window. Hyprland mapped both previews in sequence and the
Wayland sink logged rendering for each. A separate headless test got 64 complete frames from
each sensor and found all 64 distinct within each stream. Test images stayed in memory on the
tablet.

After an orderly reboot into the same native root, `system_heap` was loaded, udev granted
the active Wayland user access, and both cameras streamed 16 complete BGRA frames without
manual setup. Hyprland mapped both 15-second previews after the reboot and the owner confirmed
that both were visible. Systemd reported zero failed units. The USB link took over two minutes
to return during this reboot. The test results are under `out/camera-check/`.

### Sustained capture and recording

On a boot that had been running for about four hours and forty minutes, both PipeWire nodes
negotiated 640×480 but delivered zero frames. Restarting WirePlumber with the default software
ISP mode or with `LIBCAMERA_SOFTISP_MODE=cpu` did not recover streaming. The temporary CPU setting
was removed. Direct V4L2 capture on the negotiated rear route also timed out. The VFE counted two
interrupts during the raw attempt and the driver returned no frame.

An orderly reboot restored capture. USB SSH returned after 38 seconds and systemd subsequently
reported `running` with zero failed units. A 30-second GStreamer capture received 3,484 640×480 RGBA
buffers from the rear and 3,583 from the front. All timestamps increased. The rear had one consecutive
repeat and a maximum arrival gap of 40 ms. The front had no repeated buffers and a maximum gap of
16 ms. Five subsequent short captures reopening and switching cameras all passed.

An eight-second MP4 test reached end-of-stream on the rear camera and timed out on the front. A
follow-up used `videorate` for 30 fps and stopped each ten-second GStreamer session with an explicit
end-of-stream. The front file decoded all 296 H.264 frames and the rear file decoded all 297. The
test used software encoding and left only diagnostic logs under `out/camera-check/`.

OBS Studio 32.2.2 opened the Omarchy camera permission sheet when an isolated test profile loaded
its PipeWire camera source. OBS started its encoder before the sheet was answered. Both resulting
files contained a single repeated image. The tablet's portal reported that the requests closed
unanswered. The temporary profiles and clips were removed.

### Colour conversion

The built-in colour-bar pattern gave eight distinct stripes in the 10-bit Bayer data from both
sensors. With libcamera's default EGL ISP on Freedreno FD615, both PipeWire streams rendered
those stripes mostly as the same grey, with only the black stripe remaining distinct. A repeat
with the CPU ISP restored yellow, cyan, green, magenta, red and blue in both 640×480 outputs. The
CPU output used a tighter crop. Each sensor delivered 100 complete BGRA buffers per comparison,
and both V4L2 test-pattern controls were restored to `Disabled`.

The device rootfs now sets `LIBCAMERA_SOFTISP_MODE=cpu` in a systemd user drop-in for WirePlumber.
It applies to the desktop PipeWire camera nodes. The same drop-in was installed and read back on
the tablet. [libcamera configuration](https://lists.libcamera.org/pipermail/libcamera-devel/2025-December/055994.html)

With the installed drop-in, the colour-bar result repeated and 30-second captures received
3,564 rear and 3,587 front buffers. All timestamps increased and the longest arrival gap was
16 ms. In an MP4 run with the default GStreamer PipeWire buffer pool, the front pipeline
received two buffers and stopped progressing while the VFE interrupt count continued rising.
With `pipewiresrc use-bufferpool=false`, both ten-second test recordings completed. Each file
decoded all 297 H.264 frames at 640×480 and 30 fps. This result covers one recording per camera
with that setting. Logs are under `out/camera-check/`.

On the next orderly reboot, SSH and the Wayland session were ready after 107 seconds. WirePlumber
loaded the CPU setting from the installed drop-in. The normal `gts4lv-camera preview` command
rendered both cameras in separate five-second tests. Systemd reported zero failed units and
PipeWire still exposed the speaker sink.

### Preview orientation

The owner reported the camera preview appeared sideways when switching between portrait and landscape.
On the active portrait session, Hyprland reported transform `1` on `DSI-1` and the old preview sent
Wayland buffer transform `0` for both lenses. The preview now reads the internal display transform
from Hyprland and updates the Wayland buffer transform while the same stream plays. The two lenses
face opposite directions, so their quarter turns use opposite signs. [Camera orientation reference](https://developer.android.com/media/camera/camera2/camera-preview)

The installed helper sent buffer transforms `3` for the rear camera and `1` for the front camera in
the live portrait session. Both rendered at a portrait aspect ratio and exited cleanly on Ctrl+C.
A second test replayed all four monitor transforms through a test socket while both cameras rendered
in turn on the tablet. Each preview stayed open through the full sequence. Physical scene orientation
and rotation in third-party apps still need a visual check. The previous helper and the test logs
are under `out/camera-orientation/`.

### Display power and camera capture

Both cameras again delivered no frames, this time after about 69 minutes of uptime. Hyprland
and DRM reported that DSI-1 was in DPMS off. A compositor DPMS enable immediately restored
both 32-frame captures in the same boot. [Hyprland DPMS dispatcher](https://wiki.hypr.land/configuring/core/dispatchers/)

In controlled three-second samples, switching DSI-1 off stopped new frames and VFE interrupts
after a short tail even when capture had already started. The rear camera resumed when the
display woke and could also start receiving frames when it had been opened with the display off.
The front camera failed to resume in one sequence. The CAMSS PHY supply stayed enabled while
the display was off. The display's multimedia interconnect requests dropped to zero, and no
camera interconnect request was recorded. This identifies a dependency to test. The measurements
are under `out/camera-endurance/`.

With DSI-1 awake, separate 75-second captures each passed at 640×480. The rear delivered 8,968
buffers and the front 8,992. Each stream had strictly increasing timestamps and no consecutive
repeats. After the DPMS cycles, the GPU smoke test reported Freedreno FD615 and Turnip Adreno 615.
DSI-1 was on and the FTS1BA90A still had `/dev/input/event3`. A physical touch after wake was
outside this USB test. Logs are also under `out/display-after-wake/`.

On 2026-12-01, both cameras again delivered zero frames and zero VFE interrupts when
opened with DSI-1 off. A temporary module in RAM added a CAMSS HF0-to-DDR interconnect
request of 795,279 kB/s average and 800,000 kB/s peak. The interconnect summary confirmed
the request. Both cameras still opened at zero frames with DSI-1 off. In the same streams,
turning DSI-1 on produced 368 rear and 369 front frames in three seconds. Switching it off
again returned a tail of 64 frames per camera. The HF0-to-DDR request at this bandwidth
was insufficient for screen-off capture. The module was unloaded, its request disappeared,
and the boot ID and systemd state were checked before the USB link disconnected.

The live clock summary had `gcc_camera_axi_clk` disabled during camera capture. The DTB
already declares it for CAMSS, and the SDM670 VFE clock lists omit it. A temporary module
to enable only that clock and an experimental `qcom-camss.ko` that takes the clock when
enabling a VFE were cross-built with the running kernel's vermagic. The diagnostic module
can test the clock independently before replacing the driver in RAM. Both still need
live validation. Logs and diagnostic sources are under `out/camera-icc/` and `out/camera-axi/`.

After reconnecting on 2026-12-01, the temporary AXI-only module raised the clock's enable
and prepare counts from 0 to 1. Both cameras still opened at zero frames and zero VFE IRQs
with DSI-1 off. Both produced 369 frames in the three-second window with DSI-1 on and a
tail of 64 frames when it switched off. Unloading the module returned both clock counts to
zero. The baseline then reproduced the screen-off stall, and the same boot remained
`running`. The test did not require replacing the camera driver. See `out/camera-axi/live/`.

A later native2 pass measured both cameras through display off/on. VFE IRQs stopped while
DSI-1 was off, and the front stream stayed stalled after one wake. `titan_top_gdsc` and
`ife_0_gdsc` remained on. The `cx` and `mx` genpd performance states stayed at 256, and
the observed CAM_CC clocks kept their counts and rates. The SDM670 interconnect tables
show a separate uncompressed camera path and a shared `MM1` group with the DPU. The
diagnostic module under `out/camera-uncomp.287iZc/` was built for `native2` to vote only
on `MASTER_CAMNOC_HF0_UNCOMP` to `SLAVE_CAMNOC_UNCOMP`. Because the board DTB exposes
`compatible = "qcom,sdm670-mtp"` with `model` prefixed `"Samsung GTS4LVWIFI PROJECT"`,
the probe was updated to check the board `model` and rebuilt for `native2`. Loaded in RAM,
it registered a `200000` avg / `400000` peak vote in `interconnect_summary`; with `DSI-1`
off, both rear and front streams still logged `0` VFE interrupts over 2 s and resumed to
`484` and `482` VFE interrupts over 2 s on wake before unloading cleanly (`uncomp-live.log`).

The preview now releases the pipeline on DSI-1 DPMS off and reopens it on wake. The
rear and front previews returned to 246 and 244 VFE IRQs per second respectively after
wake, from zero with the display off. The test restored the initial display state.
See `out/camera-uncomp.287iZc/preview-live.log`.
The installed helper passed the same test through `gts4lv-camera preview` for both
lenses. Starting the front preview while DSI-1 was already off produced no VFE IRQs
until wake. It then produced 244 per second. The previous installed helper is backed
up under `out/camera-uncomp.287iZc/`.

The owner confirmed both live previews were upright after switching the preview to
`glimagesink` and applying opposite rotation signs for the two cameras. The rear
640×480 preview looked soft. A reference colour and exposure check is still open.
OBS Studio 32.2.2 captured the front camera through the PipeWire Camera portal at
1280×720 using `BGRx`. The 3.8-second H.264/AAC MP4 decoded to 114 distinct video
frames. In the rear-camera 720p trial, libcamera selected its 4128×3096 SoftISP
input mode and OBS recorded black frames.

## Bluetooth audio profile on the native installation

The paired PC requested the tablet's A2DP Sink profile. BlueZ reported a successful connection,
the PC created a stereo 48 kHz PipeWire sink, and the tablet created an AAC A2DP media node.
On a later test, the PC sink was `RUNNING` during a six-second stereo tone sequence and the
owner heard the sound from the tablet speakers. Native playback from a phone and output to
a Bluetooth headset remain open. The profile log is under `out/bluetooth-check/`.
[BlueZ Device API](https://bluez.readthedocs.io/en/latest/device-api/)

## Native USB host and display checks (2026-12-01)

With a passive USB flash drive attached, the role switch stayed in `device` mode. Forcing
`host` brought up the xHCI USB 2.0 and 3.0 root hubs without enumerating the drive. The test
restored gadget mode and USB SSH. Automatic Type-C role switching and SM5705 OTG VBUS remain open.

Hyprland now binds XKB `code:160` for the board's `KEY_SCREENLOCK` and forwards the press
and release to `omamobile-keys`. The owner confirmed that the short press blanks and wakes
the display and that touch responds after wake. The owner also confirmed the MSM text console
was readable on VT8 before returning to Hyprland on VT1. Touch coverage at the edges still
needs a dedicated check. After a sensor-proxy restart, the autorotation helper successfully
claimed the accelerometer once `HasAccelerometer` became true.

## Native Wi-Fi reconnection

NetworkManager recovered the saved Wi-Fi connection twice after radio off/on, each time in
nine seconds. Both runs associated at 5520 MHz and obtained a global IPv4 address. HTTPS
bound to `wlan0` returned 200 before and after the cycles. USB SSH stayed on `usb0`, the
boot ID stayed the same and systemd remained `running`. Logs are under `out/wifi-native/`.

## Native release checks

The patched kernel, DTB, native initramfs and recovery were built and checked offline. The
recovery verifier accepted the 16,887,808-byte image. Its SHA-256 is
`673701fd3614566a8f6536ff0505a5a067cb7472111922f374a8bc817d04d22f`. The candidate
directory `out/native-candidate.tB4nk2/` contains the recovery, 1,538 kernel modules and their
verified checksum manifest. It uses the previously verified initramfs tools with newly built
matching modules. The tablet is still on its existing recovery.

The archived Omarchy rootfs passes the test-image password check and fails the release password
check. The Omarchy verifier now also requires the camera preview helper, dependencies, DMA heap
configuration and CPU colour conversion. It rejects the dated archive and passes a focused
fixture with the current overlay. Verification logs for that archive are under `out/release-check/`.

On 2026-12-01, a new native rootfs was built with QEMU user emulation in an isolated user and
mount namespace. It used the locked Arch Linux ARM base, the current overlay and the existing
native candidate's 1,538 modules. Omarchy 4.0.6-1 passed verification with 29 mobile patches.
Arch Linux ARM supplied Qt 6.12.1, and the stable Quickshell binary reported an ABI mismatch.
The build now pins the Omarchy-signed Quickshell build `0.3.2.r7.g2b4501a-15` from the same
source revision and checks its Qt compatibility before exporting the rootfs. That build passed
the check in the candidate. A 12 GiB image had only 25,962 free ext4 blocks before the reserved
blocks. The Omarchy builder now defaults to 16 GiB and still accepts `ROOTFS_MB`.

The 16 GiB candidate is under `out/rootfs-native-offline/candidate/`. The two archive verifiers
and `e2fsck -fn` passed. All 1,538 archived modules matched the candidate build by SHA-256.
The companion recovery is set to native mode. `scripts/verify-native-release.py` checked the
kernel release and matched all 1,538 modules and the depmod index in the ext4 image against the
archive. Its 16 early initramfs modules also matched. The verifier rejected a file-backed
recovery and a test image with a different Venus decoder.
In QEMU user emulation, Quickshell loaded an offscreen QML configuration with the Hyprland
and PipeWire modules, Hyprland reported matching library versions, and GStreamer exposed the
PipeWire source and Wayland sink properties used by the camera preview. See
`out/rootfs-native-offline/candidate/userspace-smoke.log`.
The native installer now checks the model, recovery mode, module release and partition
capacity with `--image PATH --check` and confirms that userdata is unmounted. A simulated
recovery completed transfer and SHA-256 readback. The flashing tool now has a read-only
`--check` and restricts writes to the exact SM-T720 or SM-T720N model and recovery partition.
The native initramfs also checks the installed module index before switching root. In the
offline boot-path test, an absent or empty index kept the USB shell available, a matching
index led to `switch_root`, and the existing boot-attempt marker still took precedence.
The Python transport was tested on loopback with the actual AArch64 BusyBox telnetd from
the recovery and with binary transfers. BusyBox closes the command session if the client
half-closes immediately, so the client waits for the shell to send its response and exit.
The candidate still needs its install and boot checks on the tablet.

A second candidate, `out/rootfs-native2.E8Ij7Y/candidate/`, uses kernel release
`7.2.13-gts4lvwifi-native2-g36f309c07087-dirty`. An initially clean checkout of the pinned
kernel exposed a malformed deletion in patch 0008. Fixing that line made the resulting
board DTS match the previous build. The new DTB keeps `mmc@8804000` enabled with the
microSD supplies and card-detect GPIO. The clean kernel build includes the MSM fbdev fix.
The native recovery was built separately with freshly compiled initramfs tools. In another
isolated Arch ARM environment, all four Qualcomm packages rebuilt from their checksummed
sources. The 16 GiB image installs those packages and the new kernel's modules on the
verified Omarchy userspace. QEMU userspace checks passed for Quickshell, Hyprland and
GStreamer. The archive, ext4 image and recovery passed the strict module checks (1,538
rootfs modules and 16 initramfs modules) and `e2fsck -fn`. `SHA256SUMS` records the release
pair and its inputs. The full filesystem image remains verified offline. The matching
kernel and recovery were then tested with the existing ext4 root.

### Native2 on the installed filesystem (2026-12-01)

USB SSH identified the SM-T720 running the `venus1` kernel with the battery charging at
24%. The original 72,744,960-byte recovery partition was backed up and its full SHA-256
matched the tablet's read. A compact, verified copy of its packed image also remains in
`out/native2-live.bPYLDD/`. The `native2` module tree was staged beside `venus1`; all 1,538
installed `.ko` files matched their build hashes. The `native2` recovery image was written
to `/dev/mmcblk0p49` and read back with SHA-256
`96fddce0b5d6b6c8b065da08915d10d6d98562bdbd9a4e86fbc6536b6c219b2e`.

After the reboot, `native2` mounted the existing `/dev/mmcblk0p57` ext4 filesystem and
cleared the boot-attempt marker. Systemd reached `running` with zero failed units and
SDDM had an active Wayland session on `seat0`. Freedreno FD615 and Turnip Adreno 615
passed the graphics checks. The touchscreen was exposed as `event3`. On the MSM framebuffer,
writing text on VT8 changed the framebuffer bytes and kept the count of `sys_imageblit`
system-memory warnings at zero. The test switched back to VT1. A visual check of the
terminal output passed in the later test above. See `out/native2-live.bPYLDD/`.

Venus on `native2` passed H.264 encode and decode at 640×480 and 1920×1080 at 30 fps.
GStreamer and paced FFmpeg produced 60 software-identical decoded frames at each size.
The 720p H.264 and H.265 seek tests matched all 51 checked frames per codec. In five
alternating comparisons, all five paced runs and four unpaced runs matched all 60 frames.
The first unpaced run returned 21 frames with a first pixel mismatch at frame 17 and
reported exit zero. The same boot remained `running` afterwards.

### Suspend and Venus diagnostic boot (2026-12-01)

All 1,538 `pmdebug2` modules were staged and checked by hash. The tablet booted that recovery
from the existing ext4 root and reached `running`. In `pm_test=freezer`, the kernel froze and
thawed processes in the same boot. About 51 ms after its recorded suspend exit, the ADSP logged
a fatal error and started remoteproc recovery. `iio-sensor-proxy` then logged a SIGSEGV and
systemd entered `degraded`. The `devices` phase also returned in the same boot, with zero
kernel suspend failures and the sensor service still failed. Both completed tests restored
`pm_test=none`.

The saved `devices` trace contains 2,056 paired callbacks with zero errors. Wi-Fi
was the longest at 1.83 seconds to suspend and 0.33 seconds to resume. The display
controller took 152 ms to suspend and 48 ms to resume. The awake `native2` system
has RTC and power-key wakeup enabled. A five-second RTC alarm raised exactly one
`pm8xxx_rtc_alarm` interrupt, in the same boot, and the alarm was cleared.
`scripts/suspend-smoke.sh rtc-active` repeats that check without entering suspend.

Later on `pmdebug2`, the `platform` phase initially completed `4,254` ftrace callbacks (`success 1, fail 0`)
and resumed in the same boot, after which the ADSP crashed 49 ms past `PM: suspend exit`
(`:0:EX:kernel:0:IST46:128:PC=f004657c`) and `iio-sensor-proxy` dumped core on a `libgudev`
uevent during ADSP recovery. With `gts4lv-audio stop` (`adsp: offline`) and `iio-sensor-proxy`
stopped beforehand, `scripts/suspend-smoke.sh rtc-active` passed (`0 -> 1` IRQ) and
`scripts/suspend-smoke.sh platform` completed cleanly (`4,026` callbacks, `success 2`,
`systemd running`, no ADSP crash). The `processors` and `core` `pm_test` modes are
unsupported by Linux `s2idle`.

A controlled real `s2idle` (`pm_test=none`) with `+8` s RTC wakealarm (`adsp: offline`)
succeeded on `pmdebug2`: the tablet woke from `IRQ 148` (`pm8xxx_rtc_alarm`, `rtc_irq 1 -> 2`)
with the same `boot_id`, and `systemd`, Wi-Fi, `gts4lv-audio`, `iio-sensor-proxy` and
`scripts/gpu-smoke.sh` all recovered (`s2idle-rtc.log`). Two consecutive `+6` s `s2idle` RTC
cycles stopping and restarting audio/sensors around sleep also passed (`success 4`, `success 5`,
`s2idle-repeat.log`). After restoring the `native2` recovery (`96fddce0...`), one `+6` s
`s2idle` RTC wake cycle passed directly on `native2` (`rtc_irq 0 -> 1`, `boot_id` unchanged,
`gts4lv-audio: ready`, both sensors true, `systemd running`; `native2-s2idle.log`).
`gts4lv-cpu-stability` keeps `cpu-sleep-0-0` disabled (WFI-only `s2idle`). Logs for
the timed tests are under `out/pm-trace.EnZXw3/` and `out/ffmpeg-venus-fix.Aw6NTc/power-*.log`.

A later `native2` power-key trial resumed in the same boot after 61 seconds, with a successful
return from `/sys/power/state` and `suspend_stats/success` increasing from 1 to 2. The
`pm8941_pwrkey` IRQ count increased by two while the RTC IRQ count stayed at one, even
though the fallback alarm was set for 45 seconds. Both sensor properties returned true.
All four speaker amplifiers reported `Enable(1) failed: -110` during playback setup after
resume. The existing audio helper also reported `0 of 4` protection DSPs because the boot
messages had aged out of `dmesg`. The running driver still reported `booted=Y` and firmware
ID `0x000400a4` for each amp. Systemd sleep remains disabled pending reliable speaker
recovery, an ADSP stop/start hook and battery-drain measurements.

A normal reboot restored the speaker path on `native2`. The updated helper checks the
four live DSP states before using a silent PCM stream to start the amplifiers and checks
for new power-up timeouts before raising the gain. Two consecutive runs on the rebooted
tablet passed without new amplifier or AFE errors. All four amps read back raw gain `721`
(-12 dB) with DSP routing. The tested helper was installed on the tablet.

The sensor proxy core backtrace ended in `strlen` through GLib logging. It points into the
libssc 0.4.4 sensor-disable callback. The installed binary and matching release source both
log `error->message` after `g_task_return_error` takes ownership and the code unrefs the task.
The same order occurs in the enable callback. An isolated patch moves those logs before the
transfer. Starting the sensor proxy again restarted its FastRPC dependencies. Both
`HasAccelerometer` and `HasAmbientLight` returned true on recheck. The script now waits briefly
after thaw and prints failed units even when systemd has entered `degraded`.
[GLib error ownership](https://docs.gtk.org/gio/method.Task.return_error.html)
The patched libssc built for AArch64, kept the same 68 exported SSC functions and passed
the direct QEMU test with the SSC service absent. The full Meson suite uses a Python GI
mock server that was unavailable in the build environment. The patch and build logs are
under `out/native2-live.bPYLDD/libssc-source/`. The tablet still uses its packaged library.

The second trace-enabled Venus comparison captured the short unpaced run. FFmpeg demuxed 60
packets, but only 22 reached successful V4L2 OUTPUT queue operations. CAPTURE returned 22
frames followed by a zero-byte `LAST` buffer. The paired paced run queued all 60 packets and
returned 60 frames before `LAST`. Both traces used zero buffer timestamps. The failed run and
its matched paced reference are in `out/native2-live.bPYLDD/venus-pm-repeat-trace-h264.log`.

After the diagnostics, the exact `native2` recovery was restored and read back with its
original SHA-256. The tablet returned to the existing native root with an active Wayland
session, working GPU, both sensor properties true and systemd `running` with zero failed
units. A USB role query over the cable reported DWC3 `device` mode, SM5705 input online
and the gadget bound to `a600000.usb`. USB host enumeration still needs a peripheral.

### FFmpeg capture startup (2026-12-01)

On `native2` with FFmpeg 9.0.2, 24 unpaced decoder trials under `strace` matched all 60
software frames. A subsequent untraced run returned 26 frames. A smaller in-process
ioctl trace captured a matching short run with 21 decoded frames. While the 16 OUTPUT
buffers were occupied, FFmpeg issued repeated CAPTURE `VIDIOC_G_FMT` calls. There were
55 `EINVAL` returns before capture started. FFmpeg then issued `V4L2_DEC_CMD_STOP` after
only 21 successful OUTPUT `QBUF` calls, although the demuxer read all 60 packets.
A separate trace showed `STOP` after 16 OUTPUT buffers with no CAPTURE `STREAMON`,
leaving zero decoded frames.

The FFmpeg 9.0.2 receive path retains a pending packet when OUTPUT is full, then drops
that packet on the cleanup path if its CAPTURE startup attempt also fails. The Linux
decoder API describes the source-change event that makes the parsed format available.
[FFmpeg receive path](https://github.com/FFmpeg/FFmpeg/blob/n9.0.2/libavcodec/v4l2_m2m_dec.c)
[Stateful V4L2 decoder API](https://docs.kernel.org/userspace-api/media/v4l/dev-decoder.html)

A temporary diagnostic shim waited for `POLLPRI` when OUTPUT filled while the CAPTURE
format was pending, then retried `G_FMT`. It passed 40 initial unpaced runs. In 25 more
alternating pairs with the same shim, one control returned 21 frames and every run with
waiting enabled matched the 60-frame reference. Two of those runs actually waited and
both obtained the format on retry. The shim lived in RAM and was removed. The device
remained on `native2` with systemd `running`. Logs and prototype are under
`out/venus-ioctl.edmKVv/`.

The [FFmpeg source patch](device/gts4lvwifi/rootfs/patches/ffmpeg/0001-wait-for-v4l2-capture-setup.patch)
retains input during CAPTURE format negotiation and waits for source change when OUTPUT
is full or at EOF. It also keeps waiting after an event-only wakeup during drain. That
second change fixed an assertion observed on a valid single-frame stream in the first
patched build. The patch applied to the verified FFmpeg 9.0.2 and 9.1 releases. Each
patched build matched the software reference in 40 live trials, covering raw H.264,
one-frame H.264, H.264 in MP4 and raw HEVC. The respective unpatched builds failed 9 and
16 of 40 trials. These tests used reduced builds in RAM. The live tablet uses the
Arch Linux ARM FFmpeg 9.0.2 package. Logs are under `out/ffmpeg-venus-fix.Aw6NTc/`.

The full FFmpeg 9.1 build used the feature flags and Chromium compatibility patch
from Arch Linux ARM's `2:9.1-2` recipe. All seven shared libraries matched the
distribution's SONAMEs and exported symbols. In QEMU, the decoder, encoder, filter,
format, protocol and accelerator lists matched the distribution verbatim. Eight
software H.264 frames matched by hash. `makepkg` packaged the AArch64 build as
`ffmpeg 2:9.1-2.1`. The package and checksum are in
`out/ffmpeg-venus-fix.Aw6NTc/full-package/`. The rootfs builder accepts the local
package alongside the Qualcomm packages and keeps a newer distribution release.
[Arch Linux ARM FFmpeg recipe](https://github.com/archlinuxarm/PKGBUILDs/blob/3ff0b16515b2662247daee60bd6dcb6ea9d2ed8e/extra/ffmpeg/PKGBUILD)

The packaged binary and libraries also passed the same 40 unpaced Venus trials on the
tablet. The test unpacked them to `/run` with the five newer library SONAMEs needed on
the older live system. Each decoded frame matched the software reference. The system
remained `running` in the same boot, the temporary bundle was removed, and the installed
FFmpeg package stayed at `2:9.0.2-2`. See `out/ffmpeg-venus-fix.Aw6NTc/full-live.log`.

The same package also passed five unpaced 1080p runs each of H.264 High and HEVC
Main in MP4. The 90-frame clips contained 57 and 71 B-frames respectively.
Venus matched the software reference for every frame hash, timestamp and frame
duration. See `out/ffmpeg-repro.00TiHm/venus-1080p/live.log`.

The reproducible recipe was also built in an AArch64 chroot and packaged alongside
the Qualcomm packages. The six package checksums passed, and the rebuilt FFmpeg matched
the stock version's shared-library SONAMEs, exported symbols, installed paths and
QEMU capability lists. See `out/ffmpeg-repro.00TiHm/repo/` and `full-smoke/`.

### Sensor package (2026-12-01)

The libssc error lifetime fix now builds as `libssc 0.4.4-1.1` with the board's
Qualcomm package repository. The native image build upgrades to the local package
when it is at least as recent as the installed distro release. The package passed
the QEMU install and file checks, and a temporary live service override confirmed
that `iio-sensor-proxy` loaded the new library and reported accelerometer and light.
The test restored the packaged library and both sensors remained available.
See `out/sensor-package.jtL2z4/`.

After the temporary test, `libssc 0.4.4-1.1` was installed on the native tablet
through pacman. The packaged library hash matched the running system's copy,
`iio-sensor-proxy` loaded it after a service restart, and both sensor properties
returned true. The same boot remained `running`. During the later `INT3` ADSP
crash and clean stop on `native2`, `iio-sensor-proxy` deactivated cleanly without
SIGSEGV (`Deactivated successfully`) and restored both sensor properties after
restart. The signed stock package and the installation record are under
`out/native2-libssc-live.*`.

The 16 GiB candidate in `out/rootfs-native2-next.3tkNNZ/candidate/` combines libssc
`0.4.4-1.1` with the preview wake fix and retains the verified `native2` recovery.
It passed the module and ext4 checks, SHA-256 verification, the QEMU userspace smoke
and a simulated installer preflight. The installed tablet still uses its existing
filesystem, with the preview helper updated in place.

The subsequent 16 GiB candidate in `out/rootfs-native2-venus.cMDciw/candidate/`
also includes FFmpeg `2:9.1-2.1`. Pacman verified all FFmpeg and libssc files in
QEMU. The seven FFmpeg libraries retain the distribution ABI and package file
list. The native release verifier matched 1,538 rootfs modules and 16 recovery
modules, and `e2fsck -fn` and `SHA256SUMS` passed. File readback from ext4 matched
the FFmpeg executable, libavcodec, libssc and the camera preview. Quickshell,
Hyprland and GStreamer passed the QEMU smoke checks. The simulated installer
accepted the exact image and kernel pair. The candidate awaits a fresh install
and boot on the tablet.

The live `native2` microSD was mounted as VFAT on `/dev/mmcblk1p1` and a read-only
8 MiB direct read completed. The audio service and ADSP were `running` during the
clock survey. See the [audio clock measurements](docs/AUDIO-PLAN.md#internal-clock-state-on-native2-2026-12-01).

## Offline hardware diagnostics (2026-12-01)

- **Suspend.** Built `7.2.13-gts4lvwifi-pmdebug1-g36f309c07087-dirty` with `CONFIG_PM_DEBUG=y`
  and matching modules. The native initramfs and recovery passed their offline checks. The
  image and modules are under `out/pm-debug.ojxLDq/`. `scripts/suspend-smoke.sh` runs one
  kernel test phase after verifying a diagnostic kernel, restores `pm_test=none` afterwards,
  and captures the power trace when available. Start with `freezer`, then test `devices` and
  `platform` separately. The kernel stops these checks before the s2idle loop. The script's
  host-side test confirmed it rejects a regular kernel. The live results for the trace
  build are recorded above. [Linux suspend debugging](https://docs.kernel.org/6.16/power/basic-pm-debugging.html)
  The second build under `out/pm-trace.EnZXw3/` adds ftrace and event tracing. Its recovery
  passed offline verification, and the kernel and modules expose the power, V4L2 and vb2
  tracepoints used by the suspend and Venus tools. The updated image is in
  `out/pm-trace.EnZXw3/guarded-recovery/`. It includes the native boot check and its 16
  early modules match the staged diagnostics build. `scripts/sync-modules.sh --stage
  --module-tree PATH` staged all 1,538 modules and regenerated the identical depmod index
  on a simulated tablet. A truncated transfer left no installed release. The simulated
  tablet also rejected an unknown model and retained modules from an existing release.
- **Venus.** `scripts/venus-smoke.sh pace-h264` alternates five unpaced and paced runs of the
  same 60-frame H.264 stream and reports whether a short run still matches the software prefix.
  The `trace-h264` mode also records V4L2 queue and videobuf2 completion events in a private
  trace instance. The software decoder passed all six runs in three pairs on the PC. The
  candidate's FFmpeg 9.1 also matched the software reference in all four QEMU runs.
  See `out/rootfs-native2.E8Ij7Y/candidate/venus-software-smoke.log`. The tablet's
  unpaced hardware output remains open.
- **USB host.** `scripts/usb-role-smoke.sh` reads the DWC3 role, charger input, gadget binding
  and USB topology. With `--expect VID:PID`, it requires host mode and enumeration under the
  tablet's DWC3 controller. Simulated sysfs checks passed in host mode and rejected the same
  device in gadget mode and a device on another controller. The live test still needs a USB
  peripheral. [Linux USB role ABI](https://www.kernel.org/doc/html/v7.2/admin-guide/abi-testing-files.html)
- **Bluetooth audio.** `scripts/bluetooth-audio-smoke.py` checks the A2DP graph for a headset
  or incoming phone audio. It can require a running linked node or a direct link from a phone
  stream to the tablet speakers. Offline graph checks accepted active A2DP links and rejected
  an idle transport and an output routed to another sink. The tool reports the profile and
  codec without recording Bluetooth addresses. Live playback remains open.
- **Internal audio.** The Android reference uses `INT3_MI2S_TX` and a 9.6 MHz `MCLK0`
  (`0x305`), which matches the current device tree. The clock probe under
  `out/audio-clock-probe.jR735w/` was built for the native candidate kernel. Its default mode
  reads the exposed clock state. Its optional `try_vote=1` mode requests the Q6AFE digital
  codec core clock and drops the vote on unload. Both modes await testing on the tablet.
  The AXI camera and codec clock probes were also built with `native2` vermagic in
  `out/rootfs-native2.E8Ij7Y/diagnostics/`.
- **Display console.** Added the upstream MSM fbdev fix that marks the backing buffer as
  system memory. The MSM fbdev object compiled with the fix. Its effect on the virtual
  terminal still needs a visual check. [Upstream patch](https://lists.openwall.net/linux-kernel/2026/07/30/1538)
