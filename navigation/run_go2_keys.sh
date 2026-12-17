#!/usr/bin/env bash
# Keyboard control for the Go2.
# Before starting, makes sure the driver container (go2_test) is connected to the dog,
# restarting it if needed (e.g. after the dog was power-cycled), and that the
# dashboard (http://localhost:8080: live sensors, driving, recording) is running.
#   ./run_go2_keys.sh          check the driver, restart only if it gets no data
#   ./run_go2_keys.sh --reset  always restart the driver first
set -u
HERE=$(dirname "$(readlink -f "$0")")
SITE="$HERE/go2_site.env"; [ -f "$SITE" ] && . "$SITE"   # dog + L515 Pi addresses: edit only that file when the dog moves
DOG=${GO2_DOG_IP:-172.17.39.82}
C=go2_test
ROS='source /opt/ros/humble/setup.bash && source /ros2_ws/install/setup.bash'

driver_ok() {
    docker exec $C bash -c "$ROS && timeout 4 ros2 topic hz /imu 2>/dev/null | grep -q average"
}

wait_for() {  # wait_for <seconds> <description> <command...>
    local secs=$1 what=$2; shift 2
    printf '%s' "$what"
    for _ in $(seq "$secs"); do
        if "$@" >/dev/null 2>&1; then echo " ok"; return 0; fi
        printf '.'; sleep 1
    done
    echo " timed out"; return 1
}

wait_for 90 "Waiting for the dog on the network ($DOG)" ping -c1 -W1 $DOG \
    || { echo "Dog not reachable. Is it on, and is GO2_DOG_IP in go2_site.env right?"; exit 1; }
wait_for 60 "Waiting for the dog's WebRTC port" nc -z -w1 $DOG 9991 \
    || { echo "Dog is up but not accepting connections yet. Try again in a minute."; exit 1; }

if ! docker inspect $C >/dev/null 2>&1; then
    echo "Creating driver container..."
    mkdir -p "$(dirname "$(readlink -f "$0")")/go2_recordings" "$(dirname "$(readlink -f "$0")")/go2_maps"
    docker run -d --name $C --net=host --entrypoint bash \
        -v "$(dirname "$(readlink -f "$0")")/go2_recordings:/recordings" -v /etc/localtime:/etc/localtime:ro \
        -v "$(dirname "$(readlink -f "$0")")/go2_maps:/maps" -e MAP_NAME=lab \
        -v "$SITE:/site.env:ro" \
        -e ROBOT_IP=$DOG -e CONN_TYPE=webrtc -e ROS_DOMAIN_ID=78 ${GO2_IMAGE:-rosrobot:go2_test_1212} \
        -c "$ROS && . /site.env && export ROBOT_IP=\$GO2_DOG_IP && ros2 launch go2_robot_sdk robot.launch.py rviz2:=false nav2:=false slam:=false foxglove:=false joystick:=false teleop:=false" >/dev/null
elif [ "$(docker inspect -f '{{.State.Running}}' $C 2>/dev/null)" != "true" ]; then
    echo "Starting driver..."; docker start $C >/dev/null
elif [ "${1:-}" = "--reset" ]; then
    echo "Restarting driver..."; docker restart $C >/dev/null
elif ! driver_ok; then
    echo "Driver not receiving data; restarting it..."; docker restart $C >/dev/null
else
    echo "Driver already connected."
fi

wait_for 45 "Waiting for sensor data" driver_ok || {
    echo "Driver still has no data. Close the Unitree app on all phones (only one connection"
    echo "is allowed), then run this again with --reset."; exit 1; }

HERE=$(dirname "$(readlink -f "$0")")
docker cp -q "$HERE/go2_keys.py" $C:/root/go2_keys.py
docker cp -q "$HERE/go2_dashboard.py" $C:/root/go2_dashboard.py
docker cp -q "$HERE/go2_agent.py" $C:/root/go2_agent.py
docker cp -q "$HERE/go2_mapper.py" $C:/root/go2_mapper.py
docker cp -q "$HERE/go2_trail.py" $C:/root/go2_trail.py
docker cp -q "$HERE/go2_nav.py" $C:/root/go2_nav.py
docker cp -q "$HERE/go2_markers.py" $C:/root/go2_markers.py
docker cp -q "$HERE/go2_examples.py" $C:/root/go2_examples.py
docker cp -q "$HERE/go2_history.py" $C:/root/go2_history.py
docker cp -q "$HERE/go2_marker_table.py" $C:/root/go2_marker_table.py
docker cp -q "$HERE/go2_patrol.py" $C:/root/go2_patrol.py
docker cp -q "$HERE/go2_link_quality.py" $C:/root/go2_link_quality.py
# 12-12 (Oliver, IRB): live face blur, started BEFORE the dashboard so no recording begins without it. Bags record
# its blurred camera topics only (go2_dashboard.py BLUR_REC). Code + models in $HERE/privacy (from cheetah go2/privacy).
docker exec $C mkdir -p /root/privacy && docker cp -q "$HERE/privacy/." $C:/root/privacy/
if ! docker exec $C pgrep -f face_blur_node.py >/dev/null; then
    docker exec -d $C bash -c "$ROS && cd /root/privacy && exec python3 face_blur_node.py --model scrfd_10g.onnx --pose yolo11n-pose.onnx --threads 4 > /tmp/face_blur.log 2>&1"
fi
if ! docker exec $C pgrep -f go2_link_quality.py >/dev/null; then
    docker exec -d -e GO2_DOG_IP=$DOG $C bash -c "$ROS && exec python3 /root/go2_link_quality.py > /tmp/link_quality.log 2>&1"
fi
if ! docker exec $C pgrep -f go2_dashboard.py >/dev/null; then
    docker exec -d -e MAP_NAME=${GO2_MAP:-lab} $C bash -c "$ROS && exec python3 /root/go2_dashboard.py 8080 > /tmp/dash.log 2>&1"
fi
URL=http://localhost:8080
wait_for 15 "Starting dashboard" curl -sf -o /dev/null $URL
if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null; then
    xdg-open $URL >/dev/null 2>&1 &
    echo "Opened the dashboard in your browser: $URL (tick Enable driving there to drive)"
else
    echo "Dashboard: $URL (no desktop session here, so open it yourself)"
fi
echo "Terminal keyboard control also works below. Press x to quit."

docker exec -it $C bash -c "$ROS && python3 /root/go2_keys.py"
