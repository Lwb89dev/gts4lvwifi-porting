#!/bin/bash
# Read the Tab S5e DWC3 role and USB enumeration over SSH.
set -euo pipefail

usage() {
	printf 'Usage: %s [--expect VID:PID]\n' "$0" >&2
	exit 2
}

expected=
if [ "$#" -gt 0 ]; then
	[ "$#" -eq 2 ] && [ "$1" = --expect ] || usage
	expected=${2,,}
	[[ $expected =~ ^[0-9a-f]{4}:[0-9a-f]{4}$ ]] || usage
fi

root=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
host=${TABLET_IP:-172.16.42.1}
known_hosts=${TABLET_KNOWN_HOSTS:-$root/out/keys/known_hosts}
ssh -F /dev/null -i "$root/out/keys/gts4lv_ed25519" \
	-o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=5 \
	-o UserKnownHostsFile="$known_hosts" -o StrictHostKeyChecking=yes \
	"root@$host" "bash -s -- $expected" <<'TABLET'
set -euo pipefail
shopt -s nullglob

die() { printf 'usb-role-smoke: %s\n' "$*" >&2; exit 1; }
grep -aq 'GTS4LVWIFI' /proc/device-tree/model || die 'unexpected board'
grep -Exq 'androidboot.em.model=SM-T720N?' < <(tr ' ' '\n' </proc/cmdline) || die 'unexpected model'

is_tablet_controller() {
	local path
	path=$(readlink -f "$1") || return 1
	[[ $path == */a600000.usb/* ]]
}

switches=()
for path in /sys/class/usb_role/*/role; do
	is_tablet_controller "$path" && switches+=("$path")
done
[ "${#switches[@]}" -eq 1 ] || die 'could not identify the DWC3 role switch'
role=$(<"${switches[0]}")
printf 'DWC3 role: %s\n' "$role"

incoming=/sys/class/power_supply/sm5705-charger/online
if [ -r "$incoming" ]; then
	printf 'SM5705 charger input: %s\n' "$(<"$incoming")"
fi
udc=/sys/kernel/config/usb_gadget/g1/UDC
if [ -r "$udc" ]; then
	printf 'Gadget UDC: %s\n' "$(<"$udc")"
fi

expected=${1:-}
found=no
for device in /sys/bus/usb/devices/*; do
	is_tablet_controller "$device" || continue
	[ -r "$device/idVendor" ] && [ -r "$device/idProduct" ] || continue
	name=${device##*/}
	id="$(<"$device/idVendor"):$(<"$device/idProduct")"
	case $name in
	usb[0-9]*) printf 'Root hub %s %s\n' "$name" "$id"; continue ;;
	esac
	printf 'USB device %s %s\n' "$name" "$id"
	[ "$id" != "$expected" ] || found=yes
done

[ -n "$expected" ] || exit 0
[ "$role" = host ] || die 'DWC3 is not in host mode'
[ "$found" = yes ] || die "USB device $expected did not enumerate on DWC3"
TABLET
