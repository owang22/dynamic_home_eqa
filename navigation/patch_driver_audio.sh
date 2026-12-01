#!/usr/bin/env bash
# Make the Go2 driver (in container go2_test) receive the dog's microphone and publish it, which it otherwise never asks for.
# Oliver OK'd 2026-11-30 (collision / impact sounds matter most; record all audio while disk allows).
#   /go2/audio  go2_interfaces/AudioData: time_frame = unix ns of the first sample (receive time minus the frame length),
#               data = 48 kHz mono signed 16-bit little-endian PCM, ~0.1 s (9600 bytes) per message, ~345 MB/h raw.
# The driver adds a recvonly audio transceiver next to the video one and sends {"type":"aud","data":"on"} after
# validation (as it does "vid"). Every audio step is wrapped: a failure stops audio only, never video, data or control.
# Kill switch without undoing: docker exec go2_test touch /root/go2_audio_off, then restart the driver.
# The patch replaces infrastructure/webrtc/go2_connection.py with driver_patches/go2_connection_audio.py, only if the
# installed file is the stock one (sha256 checked). Like the other patch_driver_*.sh it survives `docker restart` but not
# recreating the container: after a recreate, run this again, then restart the driver.
#   ./patch_driver_audio.sh            apply (safe to run twice; keeps the original as *.audio.orig)
#   ./patch_driver_audio.sh --undo     put the original back
# Apply only while the dog is off or idle: the driver must be restarted afterwards (docker restart go2_test, which
# also stops the L515 receiver and the console; bring them back with ~/oliver/deploy_console.sh and go2_wake.sh).
set -euo pipefail
C=${GO2_CONTAINER:-go2_test}
F=/ros2_ws/install/go2_robot_sdk/lib/python3.10/site-packages/go2_robot_sdk/infrastructure/webrtc/go2_connection.py
HERE=$(dirname "$(readlink -f "$0")")
NEW="$HERE/driver_patches/go2_connection_audio.py"
STOCK=17d130ea725bfac0e817a74cb1d91e5282cdeb08d456fbc7b595dd8a679497b6
cur=$(docker exec $C sha256sum "$F" | cut -d' ' -f1)
if [ "${1:-}" = "--undo" ]; then
    docker exec $C test -f "$F.audio.orig" || { echo "no $F.audio.orig: not patched"; exit 0; }
    docker exec $C cp "$F.audio.orig" "$F"
    docker exec $C python3 -m py_compile "$F" && echo "audio patch removed; restart the driver to take effect"
    exit 0
fi
if [ "$cur" = "$(sha256sum "$NEW" | cut -d' ' -f1)" ]; then echo "already patched"; exit 0; fi
[ "$cur" = "$STOCK" ] || { echo "installed go2_connection.py is not the stock file; patch not applied"; exit 1; }
docker exec $C bash -c "test -f $F.audio.orig || cp $F $F.audio.orig"
docker cp -q "$NEW" "$C:$F"
docker exec $C python3 -m py_compile "$F" && echo "patched; now restart the driver (only while the dog is off or idle)"
