import asyncio
import json
import logging

logger = logging.getLogger(__name__)
_node = _pub = None


def _publish(text):
    global _node, _pub
    import rclpy
    from std_msgs.msg import String
    if _pub is None:
        _node = rclpy.create_node("go2_rtp_stats")
        _pub = _node.create_publisher(String, "/go2/rtp_stats", 10)
    _pub.publish(String(data=text))


async def link_stats_loop(pc):
    try:
        while pc.connectionState not in ("closed", "failed"):
            await asyncio.sleep(0.2)
            rows = {}
            for receiver in pc.getReceivers():
                if receiver.track is None or receiver.track.kind != "video":
                    continue
                for ssrc, s in receiver._RTCRtpReceiver__remote_streams.items():
                    rows[str(ssrc)] = [s.packets_received, s.packets_lost, 1000 * s.jitter / s._clockrate]
            if rows:
                _publish(json.dumps(rows))
    except Exception as e:
        logger.error(f"RTP stats stopped: {e}")
