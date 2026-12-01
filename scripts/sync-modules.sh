#!/bin/bash
# Copy the kernel modules of the current build (out/kernel/modules) into the
# running Arch system on the tablet over ssh and run depmod there. The root
# image keeps the modules of the build it was made from; after a kernel
# rebuild with the same release string they must match the kernel in
# recovery, or insmod fails with "disagrees about version of symbol".
# Writes only /usr/lib/modules/<release> on the tablet.
#
#   scripts/sync-modules.sh [--stage] [--module-tree DIR]
#
# --stage installs a new release before its recovery is flashed and booted.
# --module-tree selects the installed lib/modules/<release> directory.
set -euo pipefail

root=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)

die() { echo "sync-modules: $*" >&2; exit 1; }

stage=0
src=
while [ "$#" -gt 0 ]; do
	case $1 in
	--stage) stage=1 ;;
	--module-tree)
		[ "$#" -ge 2 ] && [ -n "$2" ] || die '--module-tree requires a directory'
		src=$2
		shift ;;
	-h|--help) sed -n '9,12p' "$0"; exit 0 ;;
	*) die "unknown argument: $1" ;;
	esac
	shift
done
host=${TABLET_IP:-172.16.42.1}
key=$root/out/keys/gts4lv_ed25519
known_hosts=${TABLET_KNOWN_HOSTS:-$root/out/keys/known_hosts}
if [ -n "$src" ]; then
	release=$(basename -- "$src")
else
	build=$root/out/kernel
	release=$(cat "$build/include/config/kernel.release") || die "missing kernel release in $build"
	src=$build/modules/lib/modules/$release
fi
[[ $release =~ ^[a-zA-Z0-9][a-zA-Z0-9._+-]*-gts4lvwifi([._+-][a-zA-Z0-9._+-]+)?$ ]] || die "unexpected kernel release: $release"

sshc() {
	ssh -F /dev/null -i "$key" -o IdentitiesOnly=yes -o BatchMode=yes \
		-o ConnectTimeout=10 -o UserKnownHostsFile="$known_hosts" \
		-o StrictHostKeyChecking=accept-new "root@$host" "$@"
}

[ -s "$src/modules.dep" ] || die "no installed modules for $release in $src"
[ -f "$key" ] || die "no $key: run scripts/build-rootfs.sh first"

running=$(sshc 'grep -aq GTS4LVWIFI /proc/device-tree/model && tr " " "\n" < /proc/cmdline | grep -Exq "androidboot.em.model=SM-T720N?" && uname -r') || die 'could not verify the tablet model'

send_modules() {
	tar -C "$src" --exclude=./build --exclude=./source --owner=0 --group=0 \
		--numeric-owner --mode='go-w' -cf - .
}

if [ "$stage" = 1 ]; then
	[ "$running" != "$release" ] || die "use regular sync for running release $release"
	echo "staging $release; the tablet runs $running"
	install_stage=$(cat <<'TABLET'
set -euo pipefail
release=$1
base=/usr/lib/modules
[ "$(uname -r)" != "$release" ] || exit 1
if [ -e "$base/$release" ] || [ -L "$base/$release" ]; then
	printf 'Module release already installed: %s\n' "$release" >&2
	exit 1
fi
stage=$(mktemp -d "$base/.incoming.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
target=$stage/lib/modules/$release
mkdir -p "$target"
tar -C "$target" --no-overwrite-dir --no-same-owner -xf -
rm -- "$target/modules.dep"
depmod -b "$stage" -a "$release"
test -s "$target/modules.dep"
mv -T --no-clobber "$target" "$base/$release"
test ! -e "$target"
TABLET
	)
	send_modules | sshc "bash -c $(printf '%q' "$install_stage") -- $release"
else
	[ "$running" = "$release" ] || die "the tablet runs $running, the build is $release (--stage to copy anyway)"
	send_modules | sshc "mkdir -p /usr/lib/modules/$release && tar -C /usr/lib/modules/$release --no-overwrite-dir --no-same-owner -xf - && depmod -a $release"
fi

sshc "ls /usr/lib/modules/$release/kernel | head -3; find /usr/lib/modules/$release -name '*.ko' | wc -l"
echo "synced $release"
