#!/bin/sh
set -eu

[ -S "${XDG_RUNTIME_DIR:-}/bus" ] || exit 0

systemctl --user daemon-reload
systemctl --user enable steam-gamescope-pins.service
