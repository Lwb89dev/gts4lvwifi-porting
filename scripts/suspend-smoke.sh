#!/bin/bash
# Exercise one kernel PM test or check the RTC alarm while the tablet is awake.
set -euo pipefail

case ${1:-} in
freezer|devices|platform|rtc-active) stage=$1 ;;
*) printf 'Usage: %s {freezer|devices|platform|rtc-active}\n' "$0" >&2; exit 2 ;;
esac
[ "$#" -eq 1 ] || exit 2

root=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
host=${TABLET_IP:-172.16.42.1}
known_hosts=${TABLET_KNOWN_HOSTS:-$root/out/keys/known_hosts}

timeout --kill-after=5 90 ssh -F /dev/null -i "$root/out/keys/gts4lv_ed25519" \
	-o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=5 \
	-o ServerAliveInterval=20 -o ServerAliveCountMax=3 \
	-o UserKnownHostsFile="$known_hosts" -o StrictHostKeyChecking=yes \
	"root@$host" "bash -s -- $stage" <<'TABLET'
set -euo pipefail

die() { printf 'suspend-smoke: %s\n' "$*" >&2; exit 1; }
stage=$1
grep -aq 'GTS4LVWIFI' /proc/device-tree/model || die 'unexpected board'
grep -Exq 'androidboot.em.model=SM-T720N?' < <(tr ' ' '\n' </proc/cmdline) || die 'unexpected model'
[[ $(findmnt -no FSTYPE /) == ext4 ]] || die 'the tablet rootfs is not mounted'
if [ "$stage" != rtc-active ]; then
	[[ $(uname -r) == *gts4lvwifi-pmdebug* ]] || die 'boot the gts4lvwifi PM diagnostic kernel first'
fi

exec 9>/run/gts4lv-pm-test.lock
flock -n 9 || die 'a PM test is already running'

rtc_irq_count() {
	awk '
		NR == 1 { cpus = NF }
		$NF == "pm8xxx_rtc_alarm" {
			for (i = 2; i <= cpus + 1; i++) count += $i
			found = 1
		}
		END { if (!found) exit 1; print count + 0 }
	' /proc/interrupts
}

check_active_rtc_alarm() (
	rtc=/sys/class/rtc/rtc0
	alarm=$rtc/wakealarm
	boot=$(cat /proc/sys/kernel/random/boot_id)
	grep -q '^rtc-pm8xxx' "$rtc/name" || die 'the PMIC RTC is unavailable'
	[ "$(cat "$rtc/device/power/wakeup")" = enabled ] || die 'RTC wakeup is disabled'
	current=$(cat "$alarm")
	[ -z "$current" ] || die 'an RTC alarm is already set'
	before=$(rtc_irq_count) || die 'the RTC alarm interrupt is unavailable'
	printf '+5\n' > "$alarm"
	trap 'printf "0\n" > "$alarm"' EXIT
	trap 'exit 130' INT
	trap 'exit 143' TERM HUP
	[ -n "$(cat "$alarm")" ] || die 'the RTC alarm was not armed'
	sleep 7
	after=$(rtc_irq_count)
	printf 'RTC alarm IRQ count %s -> %s with tablet awake\n' "$before" "$after"
	[ "$after" -eq "$((before + 1))" ] || die 'expected one RTC alarm interrupt'
	[ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot" ] || die 'boot ID changed'
	printf '0\n' > "$alarm"
	[ -z "$(cat "$alarm")" ] || die 'the RTC alarm is still armed'
	trap - EXIT
	systemctl is-system-running
)

if [ "$stage" = rtc-active ]; then
	check_active_rtc_alarm
	exit
fi

test_control=/sys/power/pm_test
grep -Fq '[none]' "$test_control" || die 'another PM test has been selected'
grep -wq "$stage" "$test_control" || die "PM test $stage is unavailable"
grep -wq freeze /sys/power/state || die 's2idle is unavailable'

instance=
cleanup() {
	local status=$?
	printf 'none\n' > "$test_control" || status=1
	if [ -n "$instance" ]; then
		printf '0\n' > "$instance/tracing_on" || true
		cat "$instance/trace" || true
		rmdir "$instance" || true
	fi
	exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

trace_root=/sys/kernel/tracing/instances
if [ -d "$trace_root" ]; then
	instance=$(mktemp -d "$trace_root/gts4lv-pm.XXXXXX")
	for event in suspend_resume device_pm_callback_start device_pm_callback_end; do
		printf '1\n' > "$instance/events/power/$event/enable"
	done
	printf '1\n' > "$instance/tracing_on"
fi

boot=$(cat /proc/sys/kernel/random/boot_id)
printf '%s\n' "$stage" > "$test_control"
grep -Fq "[$stage]" "$test_control" || die 'kernel did not select the test mode'
printf 'Running PM test %s\n' "$stage"
freeze_status=0
printf 'freeze\n' > /sys/power/state || freeze_status=$?
# Give services time to handle device and remoteproc events after thaw.
sleep 1
[[ $(cat /proc/sys/kernel/random/boot_id) == "$boot" ]] || die 'boot ID changed'
for stat in success fail last_failed_dev last_failed_errno last_failed_step; do
	[ -r "/sys/power/suspend_stats/$stat" ] || continue
	printf '%s %s\n' "$stat" "$(cat "/sys/power/suspend_stats/$stat")"
done
grep -Fq "[$stage]" "$test_control" || die 'PM test mode changed during the test'
system_state=$(systemctl is-system-running) || true
printf 'systemd %s\n' "$system_state"
systemctl --failed --no-legend
[ "$freeze_status" -eq 0 ] && [ "$system_state" = running ]
TABLET
