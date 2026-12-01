#!/bin/bash
# Pin the Arch Linux ARM recipe while applying the tablet's capture fix.
set -euo pipefail

tablet_patch=${1:?FFmpeg capture patch}
cd -- "$(dirname "$0")"
revision=3ff0b16515b2662247daee60bd6dcb6ea9d2ed8e
upstream=https://raw.githubusercontent.com/archlinuxarm/PKGBUILDs/$revision/extra/ffmpeg
recipe_sha=d2719e36b80204c45b716659ee797ed7508e2d368422e1122da07c54dacb6542
chromium_patch=0001-Add-av_stream_get_first_dts-for-Chromium.patch
tablet_patch_name=${tablet_patch##*/}

curl --fail --silent --show-error --location --retry 2 "$upstream/PKGBUILD" -o PKGBUILD
printf '%s  %s\n' "$recipe_sha" PKGBUILD | sha256sum --check
cp -- "$tablet_patch" .
tablet_patch_sha=$(sha256sum -- "$tablet_patch_name")

# The tarball has the same release sources as the tag. Its checksum was
# recorded after verifying the release signature from ffmpeg.org.
cat >> PKGBUILD <<RECIPE

pkgrel=2.1
arch=(aarch64)
options+=(!debug)
source=(
  "https://ffmpeg.org/releases/ffmpeg-\${pkgver}.tar.xz"
  "$upstream/$chromium_patch"
  "$tablet_patch_name"
)
unset b2sums validpgpkeys
sha256sums=(
  '1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433'
  'f865d677f8ad39c79dde69186629cb6468c2b289c4156dbb8dec8e68b0131b40'
  '${tablet_patch_sha%% *}'
)

prepare() {
  ln -sfnT "ffmpeg-\${pkgver}" ffmpeg
  cd ffmpeg
  patch -Np1 -i "../$chromium_patch"
  patch -Np1 -i "../$tablet_patch_name"
}
RECIPE
