#!/usr/bin/env bash
set -euo pipefail
C=${GO2_CONTAINER:-go2_test}
D=/ros2_ws/install/go2_robot_sdk/lib/python3.10/site-packages/go2_robot_sdk/infrastructure/webrtc
F=$D/go2_connection.py
HERE=$(dirname "$(readlink -f "$0")")
if [ "${1:-}" = "--undo" ]; then
    docker exec "$C" bash -c "test -f $F.link.orig && mv $F.link.orig $F && rm -f $D/link_stats.py && python3 -m py_compile $F"
    echo "removed; takes effect at the next driver start"
    exit 0
fi
if docker exec "$C" grep -q link_stats_loop "$F"; then echo "already patched"; exit 0; fi
docker cp -q "$HERE/driver_patches/link_stats.py" "$C:$D/link_stats.py"
docker exec -i "$C" python3 - "$F" <<'PY'
import shutil, sys
path = sys.argv[1]
text = open(path).read()
edits = [("from .http_client import", "from .link_stats import link_stats_loop\nfrom .http_client import"),
         ('        if track.kind == "video" and self.on_video_frame:\n',
          '        if track.kind == "video" and self.on_video_frame:\n'
          '            self._link_stats_task = asyncio.ensure_future(link_stats_loop(self.pc))\n')]
for old, new in edits:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
compile(text, path, "exec")
shutil.copy2(path, path + ".link.orig")
open(path, "w").write(text)
PY
echo "patched; takes effect at the next driver start"
