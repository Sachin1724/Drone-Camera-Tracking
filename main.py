"""
DJI-Style Drone Prototype — Main Orchestrator
===============================================
Entry point that starts and coordinates all threads:
  1. Camera Capture
  2. Recording Pipeline
  3. AI Tracking Engine
  4. MJPEG Streaming Server
  5. WebSocket Command Listener

Usage:
    python drone_core.py
"""

import sys
import time
import threading
import queue
import cv2
import numpy as np
import socket

import config
from camera_capture import CameraCapture
from recorder import Recorder
from tracker_engine import TrackerEngine
from stream_server import StreamServer
from command_server import CommandServer
from controller_server import ControllerServer
from pid_controller import DroneControlEngine
from discovery_server import DiscoveryServer


def get_local_ip():
    """Get the local IP address for display."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # 10.255.255.255 forces standard local route without needing WAN
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class DroneCore:
    """
    Main orchestrator for the DJI-style drone prototype.
    Initializes and coordinates all subsystems.
    """

    def __init__(self):
        # Subsystems
        self.camera = CameraCapture()
        self.recorder = Recorder(self.camera)
        self.tracker = TrackerEngine(self.camera)
        self.stream = StreamServer()
        self.command = CommandServer()
        self.controller = ControllerServer()
        self.control = DroneControlEngine()
        self.discovery = DiscoveryServer()

        # State
        self._stop_event = threading.Event()
        self._local_display = True  # Show OpenCV window on PC

        # Simulated telemetry
        self._battery = config.SIM_BATTERY_START
        self._heading = 0

    def start(self):
        """Start all subsystems."""
        local_ip = get_local_ip()

        print("=" * 60)
        print("  DJI-STYLE DRONE PROTOTYPE SYSTEM")
        print("=" * 60)
        print()

        # Start subsystems in order
        print("[CORE] Starting Camera Capture...")
        self.camera.start()
        time.sleep(0.5)  # Let camera warm up

        print("[CORE] Starting Recorder...")
        self.recorder.start()

        print("[CORE] Starting AI Tracker...")
        self.tracker.start()

        print("[CORE] Starting Stream Server...")
        self.stream.start()

        print("[CORE] Starting Command Server...")
        self.command.start()

        print("[CORE] Starting Web Controller...")
        self.controller.start()

        print("[CORE] Starting Discovery Broadcast...")
        self.discovery.start()

        print()
        print("=" * 60)
        print(f"  LIVE PREVIEW:  http://{local_ip}:{config.STREAM_PORT}/stream")
        print(f"  CONTROLLER:    http://{local_ip}:{config.CONTROLLER_PORT}")
        print(f"  COMMANDS (WS): ws://{local_ip}:{config.WS_PORT}")
        print("=" * 60)
        print()
        print("  Press Q in the local window to quit")
        print("  Press R to start recording, S to stop")
        print("  Press T to toggle tracking")
        print("  Press C to cycle cameras, 0-4 to switch directly")
        print()

        # Main loop
        self._main_loop()

    def _main_loop(self):
        """Main orchestration loop — dispatches commands and updates stream."""
        try:
            while not self._stop_event.is_set():
                # --- Process commands from WebSocket ---
                self._process_commands()

                # --- Update stream with annotated frame ---
                annotated = self.tracker.get_annotated_frame()
                if annotated is not None:
                    # Add HUD overlay for local PC display
                    display = self._draw_hud(annotated)
                    
                    # Send clean annotated frame (no HUD) to Web App/Smartphone
                    self.stream.update_frame(annotated)

                    # PID control update
                    self._update_pid_control()

                    # Local display (OpenCV window on PC)
                    if self._local_display:
                        cv2.imshow("DJI Drone Prototype — Local Monitor", display)

                # --- Broadcast status to smartphone ---
                self._broadcast_status()

                # --- Handle local keyboard ---
                if self._local_display:
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord('q'):
                        break
                    elif key == ord('r'):
                        self.recorder.start_recording()
                    elif key == ord('s'):
                        self.recorder.stop_recording()
                    elif key == ord('t'):
                        if self.tracker.tracking_enabled:
                            self.tracker.disable_tracking()
                        else:
                            self.tracker.enable_tracking()
                    elif key == ord('c'):
                        self.camera.next_camera()
                    elif key in [ord(str(i)) for i in range(config.MAX_CAMERAS)]:
                        cam_idx = int(chr(key))
                        self.camera.switch_camera(cam_idx)
                else:
                    time.sleep(0.03)

                # Simulated telemetry
                self._battery = max(0, self._battery - config.SIM_BATTERY_DRAIN)
                self._heading = (self._heading + 0.3) % 360

        except KeyboardInterrupt:
            print("\n[CORE] Interrupted by user.")
        finally:
            self.shutdown()

    def _process_commands(self):
        """Process all pending commands from the command queue."""
        while True:
            try:
                cmd, payload = self.command.command_queue.get_nowait()
            except queue.Empty:
                break

            if cmd == config.DroneCommand.START_RECORD:
                self.recorder.start_recording()

            elif cmd == config.DroneCommand.STOP_RECORD:
                self.recorder.stop_recording()

            elif cmd == config.DroneCommand.ENABLE_TRACKING:
                self.tracker.enable_tracking()

            elif cmd == config.DroneCommand.DISABLE_TRACKING:
                self.tracker.disable_tracking()
                self.control.reset()

            elif cmd == config.DroneCommand.TARGET:
                if payload:
                    tap_x, tap_y = payload
                    self.tracker.lock_target(tap_x, tap_y)

            elif cmd == config.DroneCommand.STATUS_REQUEST:
                pass  # Status is broadcast continuously

            elif cmd == config.DroneCommand.SWITCH_CAMERA:
                if payload is not None:
                    self.camera.switch_camera(int(payload))

            elif cmd == config.DroneCommand.NEXT_CAMERA:
                self.camera.next_camera()

            elif cmd == config.DroneCommand.TARGET_RECT:
                if payload:
                    rx1, ry1, rx2, ry2 = payload
                    self.tracker.lock_target_rect(rx1, ry1, rx2, ry2)

            elif cmd == config.DroneCommand.IDENTIFY:
                # Device identification is handled via status broadcast
                pass

            elif cmd == config.DroneCommand.SET_PARAM:
                if payload:
                    self._handle_set_param(payload)

    def _update_pid_control(self):
        """Update PID controller with current tracking state."""
        state = self.tracker.get_tracking_state()

        if state["status"] in (TrackerEngine.TRACKING, TrackerEngine.LOCKED):
            if state["target_center"]:
                tx, ty = state["target_center"]
                yaw, pitch, throttle = self.control.update(tx, ty)

                # In prototype mode, just print
                if abs(yaw) > 1 or abs(pitch) > 1:
                    pass  # PID outputs are shown in HUD

        elif state["status"] == TrackerEngine.HOVER:
            self.control.reset()

    def _draw_hud(self, frame):
        """Draw DJI-style HUD overlay on the frame."""
        display = frame.copy()
        h, w = display.shape[:2]

        # ── Semi-transparent top bar ──
        overlay = display.copy()
        cv2.rectangle(overlay, (0, 0), (w, 35), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.55, display, 0.45, 0, display)

        # ── Semi-transparent bottom bar ──
        overlay = display.copy()
        cv2.rectangle(overlay, (0, h - 40), (w, h), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.55, display, 0.45, 0, display)

        # Top bar — FPS / BAT / HDG / ALT / CAM
        cv2.putText(display, f"FPS: {int(self.camera.fps)}",
                    (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        bat_color = (0, 255, 0) if self._battery > 20 else (0, 0, 255)
        cv2.putText(display, f"BAT: {int(self._battery)}%",
                    (120, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, bat_color, 1)
        cv2.putText(display, f"HDG: {int(self._heading)}°",
                    (240, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1)
        cv2.putText(display, f"ALT: {config.SIM_ALTITUDE}m",
                    (360, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1)
        cv2.putText(display, f"CAM: {self.camera.current_camera}",
                    (470, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 255), 1)

        # Recording indicator
        if self.recorder.is_recording:
            cv2.circle(display, (w - 25, 18), 8, (0, 0, 255), -1)
            cv2.putText(display, f"REC {self.recorder.duration:.0f}s",
                        (w - 110, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

        # Bottom bar — PID + GPS
        cv2.putText(display, self.control.get_status_text(),
                    (10, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
        cv2.putText(display,
                    f"LAT: {config.SIM_LATITUDE}  LON: {config.SIM_LONGITUDE}",
                    (w - 260, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)

        # Draw AI/Detection Labels for local HUD (since they were removed from stream)
        state = self.tracker.get_tracking_state()
        
        # Detection count and status
        det_count = len(self.tracker._detections)
        if det_count > 0:
            cv2.putText(display, f"DETECTED: {det_count}",
                        (w - 140, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1)
        
        status_color = {
            "IDLE": (150, 150, 150),
            "DETECTING": (255, 255, 0),
            "TRACKING": (0, 200, 200),
            "LOCKED": (0, 255, 0),
            "SEARCHING": (0, 165, 255),
            "HOVER": (0, 0, 255),
        }.get(state["status"], (255, 255, 255))
        cv2.putText(display, f"AI: {state['status']}",
                    (10, 55), cv2.FONT_HERSHEY_SIMPLEX, 0.6, status_color, 2)

        # Draw text labels for all detections
        for det in self.tracker._detections:
            x1, y1, x2, y2, label, conf = det
            color = (255, 200, 0) if label == "person" else ((0, 200, 255) if label in ("dog", "cat", "bird", "cow", "horse", "sheep") else (200, 200, 0))
            label_text = f"{label.upper()}  {conf*100:.0f}%"
            (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.38, 1)
            lx, ly = int(x1), int(y1) - 5
            cv2.rectangle(display, (lx - 2, ly - th - 3), (lx + tw + 4, ly + 1), (0, 0, 0), -1)
            cv2.putText(display, label_text, (lx + 1, ly - 1), cv2.FONT_HERSHEY_SIMPLEX, 0.38, color, 1)
            
        # Draw text label for locked target
        if state["target_center"]:
            cx, cy = state["target_center"]
            t_color = (0, 255, 0) if state["locked"] else (0, 200, 200)
            label_text = f"{state['target_label']}  {state['confidence']:.0f}%"
            (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            lx = cx - tw // 2
            ly = (state["target_bbox"][1] if state["target_bbox"] else cy) - 12
            cv2.rectangle(display, (int(lx) - 4, int(ly) - th - 4), (int(lx) + tw + 4, int(ly) + 2), (0, 0, 0), -1)
            cv2.putText(display, label_text, (int(lx), int(ly)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, t_color, 1)

        # ── DJI OcuSync Telemetry Mini-Box (bottom-right) ──
        state = self.tracker.get_tracking_state()
        box_w, box_h = 185, 95
        bx = w - box_w - 10
        by = h - box_h - 50   # just above bottom bar

        # Dark background panel
        ovl = display.copy()
        cv2.rectangle(ovl, (bx, by), (bx + box_w, by + box_h), (0, 0, 0), -1)
        cv2.addWeighted(ovl, 0.65, display, 0.35, 0, display)

        # Colored border by lock state
        lock_status = state["status"]
        border_color = {
            "LOCKED":    (0, 255, 0),
            "TRACKING":  (0, 200, 200),
            "SEARCHING": (0, 120, 255),
            "HOVER":     (0, 0, 255),
            "DETECTING": (255, 255, 0),
            "IDLE":      (100, 100, 100),
        }.get(lock_status, (100, 100, 100))
        cv2.rectangle(display, (bx, by), (bx + box_w, by + box_h), border_color, 1)

        # Header
        cv2.putText(display, "[SYNC] OCUSYNC TRACK",
                    (bx + 6, by + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                    (180, 220, 255), 1)
        cv2.line(display, (bx, by + 18), (bx + box_w, by + 18), (60, 60, 60), 1)

        # Status
        cv2.putText(display, f"STATUS : {lock_status}",
                    (bx + 6, by + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.38,
                    border_color, 1)

        # Delta error
        if state["target_center"]:
            tx, ty = state["target_center"]
            dx = tx - config.PREVIEW_RES[0] // 2
            dy = ty - config.PREVIEW_RES[1] // 2
            dx_col = (0, 255, 0) if abs(dx) < 20 else (0, 180, 255)
            dy_col = (0, 255, 0) if abs(dy) < 20 else (0, 180, 255)
            cv2.putText(display, f"ERR X  : {dx:+.0f} px",
                        (bx + 6, by + 50), cv2.FONT_HERSHEY_SIMPLEX, 0.38, dx_col, 1)
            cv2.putText(display, f"ERR Y  : {dy:+.0f} px",
                        (bx + 6, by + 64), cv2.FONT_HERSHEY_SIMPLEX, 0.38, dy_col, 1)
        else:
            cv2.putText(display, "ERR X  : --",
                        (bx + 6, by + 50), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (100, 100, 100), 1)
            cv2.putText(display, "ERR Y  : --",
                        (bx + 6, by + 64), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (100, 100, 100), 1)

        # PID outputs
        cv2.putText(display,
                    f"YAW:{self.control.yaw_output:+5.1f}  PCH:{self.control.pitch_output:+5.1f}",
                    (bx + 6, by + 80), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (160, 200, 255), 1)

        # Center-lock aim indicator bar
        if state["target_center"]:
            tx = state["target_center"][0]
            err_norm = (tx - config.PREVIEW_RES[0] // 2) / (config.PREVIEW_RES[0] // 2)
            bar_mid  = bx + box_w // 2
            bar_end  = int(bar_mid + err_norm * (box_w // 2 - 8))
            bar_end  = max(bx + 2, min(bx + box_w - 2, bar_end))
            cv2.line(display, (bx + 2, by + 91), (bx + box_w - 2, by + 91), (50, 50, 50), 3)
            cv2.line(display, (bar_mid, by + 91), (bar_end, by + 91), border_color, 3)
            cv2.circle(display, (bar_mid, by + 91), 3, (255, 255, 255), -1)

        return display

    def _broadcast_status(self):
        """Broadcast system status to connected smartphone controllers."""
        state = self.tracker.get_tracking_state()

        # Encode target_bbox as list for JSON serialization
        bbox = list(state["target_bbox"]) if state["target_bbox"] else None

        status = {
            "recording": self.recorder.is_recording,
            "recording_duration": round(self.recorder.duration, 1),
            "tracking_enabled": self.tracker.tracking_enabled,
            "tracking_status": state["status"],
            "target_locked": state["locked"],
            "target_label": state["target_label"],
            "target_confidence": round(state["confidence"], 1),
            "target_bbox": bbox,          # [x1, y1, x2, y2] in preview coords
            "fps": round(self.camera.fps, 1),
            "battery": round(self._battery, 1),
            "heading": round(self._heading, 1),
            "altitude": config.SIM_ALTITUDE,
            "pid_yaw": round(self.control.yaw_output, 2),
            "pid_pitch": round(self.control.pitch_output, 2),
            "current_camera": self.camera.current_camera,
            "available_cameras": self.camera.available_cameras,
        }

        self.command.broadcast_status(status)

    def _handle_set_param(self, payload):
        """Handle remote parameter changes."""
        try:
            key, value = payload.split(",", 1)
            key = key.strip().upper()

            if key == "STREAM_QUALITY":
                config.STREAM_JPEG_QUALITY = int(value)
                print(f"[CORE] Stream quality set to {value}")
            elif key == "DETECTION_INTERVAL":
                config.DETECTION_INTERVAL = int(value)
                print(f"[CORE] Detection interval set to {value}")
            elif key == "CONFIDENCE_THRESHOLD":
                config.CONFIDENCE_THRESHOLD = float(value)
                print(f"[CORE] Confidence threshold set to {value}")
            else:
                print(f"[CORE] Unknown param: {key}")
        except Exception as e:
            print(f"[CORE] SET_PARAM error: {e}")

    def shutdown(self):
        """Graceful shutdown of all subsystems."""
        print("\n[CORE] Shutting down...")
        self._stop_event.set()

        self.discovery.stop()
        self.controller.stop()
        self.command.stop()
        self.stream.stop()
        self.tracker.stop()
        self.recorder.stop()
        self.camera.stop()

        cv2.destroyAllWindows()
        print("[CORE] All systems stopped. Goodbye.")


# ============================================================
# ENTRY POINT
# ============================================================
if __name__ == "__main__":
    drone = DroneCore()
    drone.start()
