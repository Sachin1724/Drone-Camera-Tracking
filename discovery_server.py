"""
DJI-Style Drone Prototype — Discovery Server
===============================================
UDP broadcast server for WiFi device discovery.
Broadcasts drone identity and connection details so that
mobile controllers on the same network can auto-discover the drone.
"""

import socket
import threading
import json
import time
import config


class DiscoveryServer:
    """
    UDP broadcast server for drone discovery.
    Periodically broadcasts a JSON beacon on the local network
    so mobile apps can find the drone without manual IP entry.
    """

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._local_ip = self._get_local_ip()

    def _get_local_ip(self):
        """Get the local IP address."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    def start(self):
        """Start the discovery broadcast thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._broadcast_loop,
            name="DiscoveryServer",
            daemon=True
        )
        self._thread.start()
        print(f"[DISCOVERY] Broadcasting on UDP port {config.DISCOVERY_PORT}")

    def _broadcast_loop(self):
        """Broadcast drone beacon periodically."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(1.0)

        beacon = json.dumps({
            "type": "drone_discovery",
            "name": config.DEVICE_NAME,
            "id": config.DEVICE_ID,
            "ip": self._local_ip,
            "ws_port": config.WS_PORT,
            "stream_port": config.STREAM_PORT,
            "controller_port": config.CONTROLLER_PORT,
            "firmware": config.FIRMWARE_VERSION,
            "capabilities": [
                "tracking", "recording", "multi_camera",
                "pid_control", "live_stream", "telemetry"
            ]
        }).encode("utf-8")

        while not self._stop_event.is_set():
            try:
                sock.sendto(beacon, ("<broadcast>", config.DISCOVERY_PORT))
            except Exception as e:
                print(f"[DISCOVERY] Broadcast error: {e}")
            time.sleep(config.DISCOVERY_INTERVAL)

        sock.close()

    def stop(self):
        """Stop the discovery server."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        print("[DISCOVERY] Stopped.")
