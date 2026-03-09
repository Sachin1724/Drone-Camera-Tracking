"""
DJI-Style Drone Prototype — Central Configuration
===================================================
All system parameters in one place.
"""

import os
import uuid
from enum import Enum

# ============================================================
# PATHS
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "Previous", "yolov8n.pt")
RECORDINGS_DIR = os.path.join(BASE_DIR, "recordings")
os.makedirs(RECORDINGS_DIR, exist_ok=True)

# ============================================================
# CAMERA
# ============================================================
CAMERA_INDEX = 0
MAX_CAMERAS = 5                    # Max camera indices to scan
RECORDING_RES = (1920, 1080)       # High-quality recording pipeline
PREVIEW_RES = (640, 480)           # Low-latency preview + tracking pipeline
CAMERA_FPS = 30

# ============================================================
# RECORDING
# ============================================================
RECORDING_CODEC = "XVID"           # Codec for cv2.VideoWriter
RECORDING_FPS = 30.0

# ============================================================
# STREAMING (MJPEG over HTTP)
# ============================================================
STREAM_HOST = "0.0.0.0"
STREAM_PORT = 8554
STREAM_JPEG_QUALITY = 60           # 0-100, lower = smaller/faster

# ============================================================
# WEB CONTROLLER
# ============================================================
CONTROLLER_HOST = "0.0.0.0"
CONTROLLER_PORT = 8080

# ============================================================
# WEBSOCKET COMMAND CHANNEL
# ============================================================
WS_HOST = "0.0.0.0"
WS_PORT = 8765

# ============================================================
# DEVICE DISCOVERY (UDP Broadcast)
# ============================================================
DISCOVERY_PORT = 5353
DISCOVERY_INTERVAL = 2            # Seconds between broadcasts
DEVICE_NAME = "DJI-PROTO-DRONE"
DEVICE_ID = str(uuid.uuid5(uuid.NAMESPACE_DNS, "dji-proto-drone"))[:8]
FIRMWARE_VERSION = "1.2.0"

# ============================================================
# TRACKING (YOLOv8)
# ============================================================
DETECTION_INTERVAL = 45            # Run detection every N frames
CONFIDENCE_THRESHOLD = 0.45
TARGET_CLASSES = [
    "person", "dog", "cat", "bird",
    "cow", "horse", "sheep", "car",
    "bicycle", "motorcycle"
]

# ============================================================
# PID CONTROLLER
# ============================================================
PID_KP = 0.5                      # Proportional gain
PID_KI = 0.01                     # Integral gain
PID_KD = 0.15                     # Derivative gain
PID_DEADZONE = 15                 # Pixels — no correction if error < this
PID_OUTPUT_LIMIT = 100            # Max control output magnitude

# ============================================================
# OCCLUSION / TRACKING LOSS
# ============================================================
TRACKING_CONFIDENCE_DECAY = 2.0   # Confidence lost per frame when detection missing
TRACKING_REACQUIRE_THRESHOLD = 30 # Below this → run detection more often
TRACKING_LOST_THRESHOLD = 10      # Below this → switch to HOVER mode
TRACKING_REDETECT_INTERVAL = 10   # Faster detection when confidence low

# ============================================================
# KALMAN FILTER
# ============================================================
KALMAN_PROCESS_NOISE = 0.03
KALMAN_MEASUREMENT_NOISE = 0.5

# ============================================================
# SIMULATED TELEMETRY
# ============================================================
SIM_BATTERY_START = 100
SIM_BATTERY_DRAIN = 0.005         # Per frame
SIM_LATITUDE = 20.2961
SIM_LONGITUDE = 85.8245
SIM_ALTITUDE = 12.5


# ============================================================
# COMMAND DEFINITIONS
# ============================================================
class DroneCommand(Enum):
    START_RECORD = "START_RECORD"
    STOP_RECORD = "STOP_RECORD"
    ENABLE_TRACKING = "ENABLE_TRACKING"
    DISABLE_TRACKING = "DISABLE_TRACKING"
    TARGET = "TARGET"              # Payload: "x,y"
    SWITCH_CAMERA = "SWITCH_CAMERA" # Payload: camera_index (int)
    NEXT_CAMERA = "NEXT_CAMERA"    # Cycle to next available camera
    TARGET_RECT = "TARGET_RECT"    # Payload: "x1,y1,x2,y2" (draw-to-select)
    STATUS_REQUEST = "STATUS_REQUEST"
    IDENTIFY = "IDENTIFY"          # Respond with device capabilities
    SET_PARAM = "SET_PARAM"        # Payload: "key:value" (remote config)


def parse_command(raw: str):
    """Parse a raw command string into (DroneCommand, payload) tuple."""
    raw = raw.strip().upper()
    if raw.startswith("TARGET:"):
        parts = raw.split(":", 1)[1].split(",")
        if len(parts) == 2:
            try:
                x, y = float(parts[0]), float(parts[1])
                return DroneCommand.TARGET, (x, y)
            except ValueError:
                return None, None
    if raw.startswith("SWITCH_CAMERA:"):
        try:
            idx = int(raw.split(":", 1)[1])
            return DroneCommand.SWITCH_CAMERA, idx
        except ValueError:
            return None, None
    if raw.startswith("TARGET_RECT:"):
        try:
            parts = raw.split(":", 1)[1].split(",")
            if len(parts) == 4:
                x1, y1, x2, y2 = [float(p) for p in parts]
                return DroneCommand.TARGET_RECT, (x1, y1, x2, y2)
        except ValueError:
            return None, None
    if raw.startswith("SET_PARAM:"):
        try:
            payload = raw.split(":", 1)[1]
            return DroneCommand.SET_PARAM, payload
        except (ValueError, IndexError):
            return None, None
    for cmd in DroneCommand:
        if raw == cmd.value:
            return cmd, None
    return None, None
