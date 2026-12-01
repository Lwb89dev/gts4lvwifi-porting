# Shell helpers for the host side of the recovery USB connection.

ncc() {
	local source=()
	local fallback=()
	if [ "${1:-}" = --no-half-close ]; then
		fallback=(--no-half-close)
		shift
	fi
	[ -z "$bind" ] || source=(-s "$bind")
	if command -v nc >/dev/null 2>&1; then
		nc "${source[@]}" "$@"
	else
		python3 -I "$root/scripts/tcp-client.py" "${fallback[@]}" "${source[@]}" "$@"
	fi
}
