#!/bin/bash
# Test H.264 through the tablet's loaded Venus V4L2 encoder and decoder.
# Usage: scripts/venus-smoke.sh [480p|720p|1080p|seek-h264|seek-h265|resize-h264|resize-h265|pace-h264|trace-h264]
set -euo pipefail

usage() {
	echo 'Usage: scripts/venus-smoke.sh [480p|720p|1080p|seek-h264|seek-h265|resize-h264|resize-h265|pace-h264|trace-h264]' >&2
	exit 2
}
[ "$#" -le 1 ] || usage
mode=${1:-480p}
case $mode in
480p) width=640; height=480 ;;
720p) width=1280; height=720 ;;
1080p) width=1920; height=1080 ;;
seek-h264|seek-h265|resize-h264|resize-h265|pace-h264|trace-h264) ;;
*) usage ;;
esac

root=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
host=${TABLET_IP:-172.16.42.1}
key=$root/out/keys/gts4lv_ed25519
known_hosts=${TABLET_KNOWN_HOSTS:-$root/out/keys/known_hosts}

tablet() {
	ssh -F /dev/null -i "$key" -o IdentitiesOnly=yes -o BatchMode=yes \
		-o ConnectTimeout=5 -o UserKnownHostsFile="$known_hosts" \
		-o StrictHostKeyChecking=yes "root@$host" "$@"
}

case $mode in
pace-h264|trace-h264)
	trace=
	[ "$mode" != trace-h264 ] || trace=--trace
	tablet "timeout --kill-after=5 240 python3 - $trace" < "$root/scripts/venus-pace.py"
	exit
	;;
seek-*|resize-*)
	tablet "timeout --kill-after=5 65 python3 - ${mode%%-*} ${mode#*-}" < "$root/scripts/venus-decode.py"
	exit
	;;
esac

tablet "bash -s -- $width $height" <<'TABLET'
set -euo pipefail

if ! grep -qx 'androidboot.em.model=SM-T720' < <(tr ' ' '\n' </proc/cmdline) ||
	! grep -q 'GTS4LVWIFI' < <(tr '\0' '\n' </proc/device-tree/model); then
	echo 'Expected a gts4lvwifi tablet' >&2
	exit 1
fi
for element in h264parse v4l2h264dec v4l2h264enc; do
	gst-inspect-1.0 "$element" >/dev/null ||
		{ echo "GStreamer element unavailable: $element" >&2; exit 1; }
done

work=$(mktemp -d /run/gts4lv-venus-test.XXXXXX)
trap 'rm -r -- "$work"' EXIT
frames=60
width=$1
height=$2
frame_bytes=$((width * height * 3 / 2))
printf 'Venus H.264: %s×%s, 30 fps\n' "$width" "$height"

check_decoded_frames() {
	local client=$1 output=$2 code=$3 bytes match=0

	bytes=$(stat -c '%s' "$output" 2>/dev/null) || bytes=0
	printf '%s decode: %s/%s frames, exit %s\n' "$client" "$((bytes / frame_bytes))" "$frames" "$code"
	cmp -s "$output" "$work/reference.yuv" || match=$?
	rm -f -- "$output"
	[ "$match" -eq 0 ] || return 1
	echo 'Decoded pixels match the software reference'
	[ "$code" -eq 0 ]
}

check_gstreamer_decoder() {
	local code=0

	timeout --kill-after=2 25 gst-launch-1.0 -q filesrc location="$work/test.h264" ! \
		h264parse ! video/x-h264,stream-format=byte-stream,alignment=au ! \
		v4l2h264dec ! videoconvert ! video/x-raw,format=I420 ! \
		filesink location="$work/gst-decoded.yuv" || code=$?

	check_decoded_frames GStreamer "$work/gst-decoded.yuv" "$code"
}

check_ffmpeg_decoder() {
	local code=0

	# Unpaced reads can return a short stream on this tablet.
	timeout --kill-after=2 25 ffmpeg -nostdin -v error -readrate 1 -c:v h264_v4l2m2m \
		-i "$work/test.h264" -fps_mode passthrough -pix_fmt yuv420p \
		-f rawvideo "$work/ffmpeg-decoded.yuv" || code=$?

	check_decoded_frames FFmpeg "$work/ffmpeg-decoded.yuv" "$code"
}

check_encoder() {
	local code=0 count

	timeout --kill-after=2 25 gst-launch-1.0 -q videotestsrc num-buffers="$frames" ! \
		"video/x-raw,format=NV12,width=$width,height=$height,framerate=30/1" ! \
		v4l2h264enc ! filesink location="$work/encoded.h264" || code=$?
	count=$(ffprobe -v error -select_streams v:0 -count_frames \
		-show_entries stream=nb_read_frames -of csv=p=0 "$work/encoded.h264") || return 1
	printf 'GStreamer encode: %s/%s decodable frames, exit %s\n' "$count" "$frames" "$code"
	[ "$count" = "$frames" ] && [ "$code" -eq 0 ]
}

ffmpeg -nostdin -v error -f lavfi -i "testsrc2=size=${width}x${height}:rate=30" \
	-frames:v "$frames" -c:v libx264 -profile:v baseline -preset ultrafast \
	-f h264 "$work/test.h264"
ffmpeg -nostdin -v error -c:v h264 -i "$work/test.h264" -fps_mode passthrough \
	-pix_fmt yuv420p -f rawvideo "$work/reference.yuv"

status=0
check_gstreamer_decoder || status=1
check_ffmpeg_decoder || status=1
check_encoder || status=1
exit "$status"
TABLET
