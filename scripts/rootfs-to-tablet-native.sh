#!/bin/bash
# Install an Omarchy rootfs image directly on userdata. This deliberately
# replaces Android/Lineage userdata; it is only for a recovery image built
# with GTS4LV_ROOT_MODE=native. The recovery USB shell remains available if
# the copy is interrupted, so rerunning this script is safe.
#
#   TABLET_BIND=172.16.42.3 ROOTFS_VARIANT=omarchy \
#     scripts/rootfs-to-tablet-native.sh [--image PATH] [--check | --reboot]
set -euo pipefail

root=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
cd "$root"
host=${TABLET_IP:-172.16.42.1}
bind=${TABLET_BIND:-}
variant=${ROOTFS_VARIANT:-}
image_port=${ROOTFS_IMAGE_PORT:-9004}
transfer_timeout=${ROOTFS_TRANSFER_TIMEOUT:-1800}
case $variant in
"") image_dir=out/rootfs ;;
*[!a-z0-9-]*) echo "ROOTFS_VARIANT may contain only a-z, 0-9 and -" >&2; exit 1 ;;
*) image_dir=out/rootfs-$variant ;;
esac
image=$image_dir/rootfs.img
listener_pid=/tmp/gts4lv-native-rootfs-listener.pid
listener_log=/tmp/gts4lv-native-rootfs-listener.log
reboot=0
check=0

usage() {
	echo 'Usage: rootfs-to-tablet-native.sh [--image PATH] [--check | --reboot]' >&2
	exit 2
}
while [ "$#" -gt 0 ]; do
	case $1 in
	--reboot) reboot=1 ;;
	--check) check=1 ;;
	--image)
		[ "$#" -gt 1 ] && [ -n "$2" ] || usage
		image=$2
		shift ;;
	*) usage ;;
	esac
	shift
done
[ "$((check + reboot))" -le 1 ] || usage

die() { echo "rootfs-to-tablet-native: $*" >&2; exit 1; }

# shellcheck source=scripts/lib/recovery-transport.sh
source "$root/scripts/lib/recovery-transport.sh"

# Run a command in the unauthenticated recovery shell and retain only its
# delimited output. This must never be used after switch_root.
t() {
	printf 'echo __BEGIN__; %s\necho __END__\nexit\n' "$1" |
		ncc --no-half-close -w "${2:-30}" "$host" 23 |
		LC_ALL=C tr -d '\r\000' |
		LC_ALL=C sed 's/\x1b\[[0-9;]*m//g' |
		sed -n '/^__BEGIN__$/,/^__END__$/p' | sed '1d;$d' |
		grep -v '^~ # ' || true
}

case $image_port in
""|*[!0-9]*|0) die "ROOTFS_IMAGE_PORT must be a TCP port number" ;;
esac
[ "$image_port" -le 65535 ] || die "ROOTFS_IMAGE_PORT must be at most 65535"
case $transfer_timeout in
""|*[!0-9]*|0) die "ROOTFS_TRANSFER_TIMEOUT must be a positive integer" ;;
esac
[ -f "$image" ] || die "no $image"
image=$(realpath -e -- "$image")
image_bytes=$(stat -c %s "$image")
[ "$image_bytes" -gt 0 ] || die "$image is empty"
[ $((image_bytes % 4194304)) -eq 0 ] || die "$image must be a multiple of 4 MiB"
command -v debugfs >/dev/null 2>&1 || die 'debugfs from e2fsprogs is required to check the local image'
if [ -n "$bind" ]; then
	ip -4 addr show | grep -Fq " $bind/" || die "TABLET_BIND $bind is not a local IPv4 address"
fi
ncc -z -w2 "$host" 23 2>/dev/null || die "the recovery shell does not answer on $host:23"

info=$(t 'uname -r; tr "\0" " " < /proc/device-tree/model; echo; tr " " "\n" < /proc/cmdline | grep -Ex "androidboot.em.model=SM-T720N?"; test -f /etc/gts4lv-root-mode && cat /etc/gts4lv-root-mode; test ! -d /run/systemd/system && echo initramfs')
echo "$info"
release=$(printf '%s\n' "$info" | grep -Em1 '^[0-9][a-zA-Z0-9._+-]*gts4lvwifi[a-zA-Z0-9._+-]*$') ||
	die "this is not the gts4lvwifi kernel"
echo "$info" | grep -q GTS4LVWIFI || die "the device tree is not GTS4LVWIFI"
echo "$info" | grep -Exq 'androidboot.em.model=SM-T720N?' || die "the model is not SM-T720 or SM-T720N"
echo "$info" | grep -qx native || die "the recovery image is not in native-root mode"
echo "$info" | grep -qx initramfs || die "the tablet has already switched to a rootfs"

module_index=$(debugfs -R "stat /usr/lib/modules/$release/modules.dep" "$image" 2>/dev/null) ||
	die "could not read the ext4 image $image"
if ! printf '%s\n' "$module_index" | grep -Eq '^Inode: [0-9]+ +Type: regular' ||
	! printf '%s\n' "$module_index" | grep -Eq '[[:space:]]Size: [1-9][0-9]*'; then
	die "$image has no module index for the recovery kernel $release"
fi

# Discover exactly one GPT userdata partition. Never accept a shell-provided
# node name: this script will overwrite the returned block device.
# shellcheck disable=SC2016
userdata=$(t 'for u in /sys/class/block/mmcblk0p*/uevent; do grep -q "^PARTNAME=userdata$" "$u" && basename "$(dirname "$u")"; done')
if [ -z "$userdata" ] || [ "$(printf '%s\n' "$userdata" | wc -l)" -ne 1 ]; then
	die "userdata partition not found or not unique ($userdata)"
fi
[[ $userdata =~ ^mmcblk0p[0-9]+$ ]] || die "unexpected userdata device ($userdata)"
capacity=$(t "echo \$((\$(cat /sys/class/block/$userdata/size) * 512))" | tail -n 1)
case $capacity in
""|*[!0-9]*) die "could not read userdata capacity ($capacity)" ;;
esac
[ "$image_bytes" -le "$capacity" ] || die "$image is larger than userdata"
mount_state=$(t "device=\$(cat /sys/class/block/$userdata/dev) && awk -v dev=\"\$device\" '\$3 == dev {mounted=1} END {print mounted ? \"mounted\" : \"unmounted\"}' /proc/self/mountinfo")
[ "$mount_state" = unmounted ] || die "could not confirm /dev/$userdata is unmounted ($mount_state)"

if [ "$check" = 1 ]; then
	printf 'Ready: %s (%s bytes) matches %s and fits /dev/%s\n' "$image" "$image_bytes" "$release" "$userdata"
	exit 0
fi

want=$(sha256sum "$image" | cut -d' ' -f1)
echo "WARNING: writing $image_bytes bytes directly to /dev/$userdata; Android/Lineage userdata will be destroyed."
echo "sending $image ($want)"
state=$(t "if test -r $listener_pid && kill -0 \$(cat $listener_pid) 2>/dev/null; then echo busy; else (setsid nc -l -p $image_port </dev/null 2>$listener_log > /dev/$userdata & echo \$! > $listener_pid); sleep 1; if kill -0 \$(cat $listener_pid) 2>/dev/null; then echo ready; else echo failed; fi; fi")
[ "$state" = ready ] || die "recovery receiver could not start ($state), see $listener_log"
dd if="$image" bs=4M status=progress | ncc -w "$transfer_timeout" "$host" "$image_port"
# A local TCP sender can finish once its payload has been acknowledged into
# the tablet's network buffers, before netcat has drained those bytes to eMMC.
# Never kill the receiver at that point: wait for its normal EOF exit first.
receiver_done=no
attempt=0
while [ "$attempt" -lt 180 ]; do
	state=$(t "if test -r $listener_pid && kill -0 \$(cat $listener_pid) 2>/dev/null; then echo alive; else echo done; fi" | tail -n 1)
	case $state in
	done)
		receiver_done=yes
		break
		;;
	esac
	attempt=$((attempt + 1))
	sleep 1
done
[ "$receiver_done" = yes ] || die "receiver did not drain to eMMC within 180 seconds; it was left running"
t "rm -f $listener_pid $listener_log; sync" 120 >/dev/null
have=$(t "dd if=/dev/$userdata bs=4M count=$((image_bytes / 4194304)) 2>/dev/null | sha256sum" 1800 | awk '{print $1}')
[ "$have" = "$want" ] || die "tablet rootfs hash is $have, wanted $want"
echo "native root written and verified: $have"
if [ "$reboot" = 1 ]; then
	echo "restarting into native recovery"
	t 'rebootmode recovery' 5 >/dev/null || true
else
	echo "Reboot into recovery to start the native root."
fi
echo "On the first native Arch boot, grow the filesystem with: resize2fs /dev/$userdata"
