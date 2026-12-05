#!/usr/bin/env bash
# lid-keep-awake-toggle.sh — toggle "closing the lid keeps the laptop running".
#
# No root, no password. A systemd --user unit holds a `handle-lid-switch`
# inhibitor lock, so systemd-logind ignores lid close while it runs. Stopping
# the unit releases the lock and logind's normal lid action returns.
#
#   super + alt + l  ->  toggle
#
# The unit lives in ~/.config/systemd/user/lid-keep-awake.service.
set -euo pipefail

UNIT="lid-keep-awake.service"
DROPIN="/etc/systemd/logind.conf.d/90-lid-toggle.conf"

notify() {
	# $1 = message, $2 = urgency, $3 = icon
	command -v notify-send >/dev/null 2>&1 || return 0
	notify-send -u "$2" -i "$3" "Lid switch" "$1" 2>/dev/null || true
}

fail() {
	notify "$1" critical dialog-error
	echo "$1" >&2
	exit 1
}

# What logind does on lid close once the inhibitor is released.
default_action() {
	local action
	action="$(grep -m1 -E '^HandleLidSwitch=' "$DROPIN" 2>/dev/null | cut -d= -f2 || true)"
	case "$action" in
	lock) echo "locks the screen" ;;
	hibernate) echo "hibernates" ;;
	ignore) echo "does nothing" ;;
	suspend | *) echo "suspends" ;;
	esac
}

command -v systemctl >/dev/null 2>&1 || fail "systemctl not found — nothing changed."
systemctl --user cat "$UNIT" >/dev/null 2>&1 || fail "Unit $UNIT is not installed — nothing changed."

if systemctl --user is-active --quiet "$UNIT"; then
	want=off
	systemctl --user stop "$UNIT" || fail "Could not stop $UNIT — nothing changed."
else
	want=on
	systemctl --user start "$UNIT" || fail "Could not start $UNIT — nothing changed."
fi

# Confirm the state really flipped instead of trusting the command's exit code.
if systemctl --user is-active --quiet "$UNIT"; then
	state=on
else
	state=off
fi
[[ "$state" == "$want" ]] || fail "State did not change (wanted $want, got $state)."

if [[ "$state" == "on" ]]; then
	MSG="On — closing the lid keeps the laptop running"
	ICON="computer-laptop"
else
	MSG="Off — closing the lid $(default_action)"
	ICON="system-suspend"
fi

notify "$MSG" normal "$ICON"
echo "$MSG"
