"""
DJI-Style Drone Prototype — AI Tracking Engine
================================================
Multi-layer tracking system:
  Layer 1: YOLOv8n object detection
  Layer 2: Target lock via tap-to-track or draw-to-select
  Layer 3: MOSSE tracker + Kalman filter
  Layer 4: Occlusion handling + confidence decay
"""

import cv2
import numpy as np
import threading
import time
import config


class TrackerEngine:
    """
    Multi-layer AI tracking engine.

    Runs in its own thread, processing preview-resolution frames.
    Provides tracking state to the PID controller and stream overlay.
    """

    # Tracking states
    IDLE = "IDLE"
    DETECTING = "DETECTING"
    TRACKING = "TRACKING"
    LOCKED = "LOCKED"
    SEARCHING = "SEARCHING"
    HOVER = "HOVER"

    def __init__(self, camera_capture):
        self._camera = camera_capture
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

        # YOLOv8 model (lazy-loaded)
        self._model = None

        # Tracking state
        self.status = self.IDLE
        self.tracking_enabled = False
        self.target_locked = False

        # Target info
        self.target_bbox = None        # (x1, y1, x2, y2) in preview frame
        self.target_center = None      # (cx, cy)
        self.target_label = "None"
        self.target_confidence = 0.0

        # MOSSE tracker
        self._tracker = None

        # Kalman filter
        self._kalman = self._init_kalman()
        self._kalman_initialized = False

        # All detected boxes (for tap-to-track selection)
        self._detections = []          # [(x1,y1,x2,y2,label,conf), ...]

        # Frame counter for detection scheduling
        self._frame_count = 0

        # Confidence management
        self._tracking_confidence = 0
        self._frames_since_detection = 0

        # Annotated frame for streaming
        self._annotated_frame = None
        self._annotated_lock = threading.Lock()

        # Flag: is this a custom user-drawn ROI?
        self._custom_target = False

    def _init_kalman(self):
        """Initialize Kalman filter for position smoothing."""
        kalman = cv2.KalmanFilter(4, 2)
        kalman.measurementMatrix = np.array(
            [[1, 0, 0, 0],
             [0, 1, 0, 0]], np.float32)
        kalman.transitionMatrix = np.array(
            [[1, 0, 1, 0],
             [0, 1, 0, 1],
             [0, 0, 1, 0],
             [0, 0, 0, 1]], np.float32)
        kalman.processNoiseCov = np.eye(4, dtype=np.float32) * config.KALMAN_PROCESS_NOISE
        kalman.measurementNoiseCov = np.eye(2, dtype=np.float32) * config.KALMAN_MEASUREMENT_NOISE
        kalman.errorCovPost = np.eye(4, dtype=np.float32)
        return kalman

    def _load_model(self):
        """Lazy-load YOLOv8 model."""
        if self._model is None:
            print("[TRACKER] Loading YOLOv8n model...")
            from ultralytics import YOLO
            self._model = YOLO(config.MODEL_PATH)
            print("[TRACKER] Model loaded.")

    def _create_tracker(self):
        """Create OpenCV MOSSE tracker (with fallback)."""
        if hasattr(cv2, "legacy"):
            if hasattr(cv2.legacy, "TrackerMOSSE_create"):
                return cv2.legacy.TrackerMOSSE_create()
        if hasattr(cv2, "TrackerMOSSE_create"):
            return cv2.TrackerMOSSE_create()
        # Fallback to KCF
        if hasattr(cv2, "legacy"):
            if hasattr(cv2.legacy, "TrackerKCF_create"):
                return cv2.legacy.TrackerKCF_create()
        if hasattr(cv2, "TrackerKCF_create"):
            return cv2.TrackerKCF_create()
        raise RuntimeError("No compatible tracker. Install opencv-contrib-python.")

    def start(self):
        """Start tracking thread."""
        self._load_model()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._tracking_loop,
                                        name="TrackerEngine",
                                        daemon=True)
        self._thread.start()

    def enable_tracking(self):
        """Enable the tracking system."""
        with self._lock:
            self.tracking_enabled = True
            self.status = self.DETECTING
            print("[TRACKER] Tracking ENABLED")

    def disable_tracking(self):
        """Disable tracking and reset state."""
        with self._lock:
            self.tracking_enabled = False
            self.target_locked = False
            self._tracker = None
            self.target_bbox = None
            self.target_center = None
            self.target_label = "None"
            self.target_confidence = 0.0
            self._tracking_confidence = 0
            self._kalman_initialized = False
            self._custom_target = False
            self.status = self.IDLE
            print("[TRACKER] Tracking DISABLED")

    def lock_target(self, tap_x, tap_y):
        """
        Lock onto the closest detected target to the tap point.
        Coordinates are in preview-frame space (0-640, 0-480).
        Auto-enables tracking if not already enabled.
        """
        with self._lock:
            if not self._detections:
                print(f"[TRACKER] No detections to lock onto at ({tap_x:.0f}, {tap_y:.0f})")
                return False

            # Find closest detection center to tap point
            best_dist = float('inf')
            best_det = None

            for det in self._detections:
                x1, y1, x2, y2, label, conf = det
                cx = (x1 + x2) / 2
                cy = (y1 + y2) / 2
                dist = ((cx - tap_x) ** 2 + (cy - tap_y) ** 2) ** 0.5

                if dist < best_dist:
                    best_dist = dist
                    best_det = det

            if best_det and best_dist < 200:  # Max 200px from tap
                x1, y1, x2, y2, label, conf = best_det
                self._custom_target = False
                self._init_tracker_on_box(x1, y1, x2, y2, label, conf)
                self.target_locked = True
                self.tracking_enabled = True
                self.status = self.LOCKED
                print(f"[TRACKER] TARGET LOCKED: {label} "
                      f"({conf*100:.0f}%) at ({(x1+x2)//2}, {(y1+y2)//2})")
                return True
            else:
                print(f"[TRACKER] No target close enough to tap at ({tap_x:.0f}, {tap_y:.0f})")
                return False

    def lock_target_rect(self, rx1, ry1, rx2, ry2):
        """
        Lock the MOSSE tracker exactly onto the user-drawn rectangle.
        The exact drawn region is always respected — YOLO class snap is NOT applied.
        Coordinates are in preview-frame space (0-640, 0-480).
        """
        with self._lock:
            # Normalize rectangle coordinates
            rx1, rx2 = min(rx1, rx2), max(rx1, rx2)
            ry1, ry2 = min(ry1, ry2), max(ry1, ry2)

            # Clamp to frame bounds
            rx1 = max(0, rx1)
            ry1 = max(0, ry1)
            rx2 = min(config.PREVIEW_RES[0], rx2)
            ry2 = min(config.PREVIEW_RES[1], ry2)

            # Minimum size guard
            if (rx2 - rx1) < 10 or (ry2 - ry1) < 10:
                print("[TRACKER] Drawn rect too small, ignoring.")
                return False

            # Always init MOSSE on the exact user-drawn region
            self._custom_target = True
            self._init_tracker_on_box(rx1, ry1, rx2, ry2, "CUSTOM", 1.0)
            self.target_locked = True
            self.tracking_enabled = True
            self.status = self.LOCKED
            print(f"[TRACKER] RECT LOCKED (custom): ({rx1:.0f},{ry1:.0f})-({rx2:.0f},{ry2:.0f})")
            return True

    def _init_tracker_on_box(self, x1, y1, x2, y2, label, conf):
        """Initialize MOSSE tracker and Kalman filter on a bounding box."""
        frame = self._camera.get_preview_frame()
        if frame is None:
            return

        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        w, h = x2 - x1, y2 - y1

        self._tracker = self._create_tracker()
        self._tracker.init(frame, (x1, y1, w, h))

        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        self.target_center = (cx, cy)
        self.target_bbox = (x1, y1, x2, y2)
        self.target_label = label
        self.target_confidence = conf
        self._tracking_confidence = 100

        # Initialize Kalman
        self._kalman = self._init_kalman()
        self._kalman.statePre = np.array(
            [[cx], [cy], [0], [0]], dtype=np.float32)
        self._kalman_initialized = True
        self._frames_since_detection = 0

    def _run_detection(self, frame):
        """Run YOLOv8 detection on a frame."""
        results = self._model(frame, verbose=False)[0]
        detections = []

        for box in results.boxes:
            cls_id = int(box.cls[0])
            label = self._model.names[cls_id]
            conf = float(box.conf[0])

            if label in config.TARGET_CLASSES and conf > config.CONFIDENCE_THRESHOLD:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                detections.append((float(x1), float(y1),
                                   float(x2), float(y2),
                                   label, conf))

        return detections

    def _tracking_loop(self):
        """Main tracking loop — runs in dedicated thread."""
        while not self._stop_event.is_set():
            frame = self._camera.get_preview_frame()
            if frame is None:
                time.sleep(0.01)
                continue

            self._frame_count += 1

            with self._lock:
                # --- ALWAYS run detection on schedule (for YOLO overlay display) ---
                detection_interval = config.DETECTION_INTERVAL
                if self.tracking_enabled and not self._custom_target and \
                        self._tracking_confidence < config.TRACKING_REACQUIRE_THRESHOLD:
                    detection_interval = config.TRACKING_REDETECT_INTERVAL

                should_detect = (self._frame_count % detection_interval == 0)

                if should_detect:
                    detections = self._run_detection(frame)
                    self._detections = detections

                    # If tracking is active and NOT a custom target, handle auto-track
                    if self.tracking_enabled and not self._custom_target:
                        if self.target_locked and detections:
                            self._revalidate_target(frame, detections)
                        elif not self.target_locked and detections:
                            best = max(detections, key=lambda d: d[5])
                            x1, y1, x2, y2, label, conf = best
                            self._init_tracker_on_box(x1, y1, x2, y2, label, conf)
                            self.status = self.TRACKING

                # --- Frame-to-frame tracking (only when tracking enabled) ---
                if self.tracking_enabled and self._tracker is not None:
                    success, box = self._tracker.update(frame)
                    if success:
                        x, y, w, h = [int(v) for v in box]
                        self.target_center = (x + w // 2, y + h // 2)
                        self.target_bbox = (x, y, x + w, y + h)
                        self._frames_since_detection = 0
                    else:
                        self._frames_since_detection += 1

                # --- Kalman smoothing ---
                if self.tracking_enabled and self.target_center and self._kalman_initialized:
                    measurement = np.array(
                        [[self.target_center[0]],
                         [self.target_center[1]]], dtype=np.float32)
                    self._kalman.correct(measurement)
                    prediction = self._kalman.predict()
                    px = int(prediction[0][0])
                    py = int(prediction[1][0])
                    self.target_center = (px, py)

                # --- Occlusion / confidence management ---
                if self.tracking_enabled and self._tracker is not None:
                    self._frames_since_detection += 1
                    if self._frames_since_detection > 3:
                        self._tracking_confidence -= config.TRACKING_CONFIDENCE_DECAY
                        self._tracking_confidence = max(0, self._tracking_confidence)

                    if self._tracking_confidence < config.TRACKING_LOST_THRESHOLD:
                        self.status = self.HOVER
                        if self._tracking_confidence <= 0:
                            self._tracker = None
                            self.target_locked = False
                            self._custom_target = False
                            self.status = self.SEARCHING
                    elif self.target_locked:
                        self.status = self.LOCKED
                    else:
                        self.status = self.TRACKING
                elif not self.tracking_enabled:
                    self.status = self.IDLE

            # Update annotated frame for streaming
            self._update_annotated_frame(frame)
            time.sleep(0.01)  # Small yield

    def _revalidate_target(self, frame, detections):
        """Re-validate locked target against new detections (non-custom only)."""
        if not self.target_center or self._custom_target:
            return

        # Find detection closest to current tracked position
        best_dist = float('inf')
        best_det = None

        for det in detections:
            x1, y1, x2, y2, label, conf = det
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            dist = ((cx - self.target_center[0]) ** 2 +
                    (cy - self.target_center[1]) ** 2) ** 0.5

            if dist < best_dist:
                best_dist = dist
                best_det = det

        if best_det and best_dist < 100:
            x1, y1, x2, y2, label, conf = best_det
            # Re-initialize tracker on validated detection
            self._init_tracker_on_box(x1, y1, x2, y2, label, conf)
            self._tracking_confidence = 100

    def _update_annotated_frame(self, frame):
        """Draw tracking overlays on frame for streaming."""
        display = frame.copy()
        h, w = display.shape[:2]

        # Center crosshair (thin, subtle)
        cv2.line(display, (w // 2 - 20, h // 2),
                 (w // 2 + 20, h // 2), (0, 255, 0), 1)
        cv2.line(display, (w // 2, h // 2 - 20),
                 (w // 2, h // 2 + 20), (0, 255, 0), 1)

        # --- Draw ALL detections with DJI corner-bracket style ---
        overlay = display.copy()
        for det in self._detections:
            x1, y1, x2, y2, label, conf = det
            ix1, iy1, ix2, iy2 = int(x1), int(y1), int(x2), int(y2)

            # Color by class
            if label == "person":
                color = (255, 200, 0)   # Amber/gold (BGR)
            elif label in ("dog", "cat", "bird", "cow", "horse", "sheep"):
                color = (0, 200, 255)   # Orange (BGR)
            else:
                color = (200, 200, 0)   # Teal

            bw = ix2 - ix1
            bh = iy2 - iy1
            c = max(10, min(20, bw // 5, bh // 5))  # Corner length

            # Top-left
            cv2.line(overlay, (ix1, iy1), (ix1 + c, iy1), color, 2)
            cv2.line(overlay, (ix1, iy1), (ix1, iy1 + c), color, 2)
            # Top-right
            cv2.line(overlay, (ix2, iy1), (ix2 - c, iy1), color, 2)
            cv2.line(overlay, (ix2, iy1), (ix2, iy1 + c), color, 2)
            # Bottom-left
            cv2.line(overlay, (ix1, iy2), (ix1 + c, iy2), color, 2)
            cv2.line(overlay, (ix1, iy2), (ix1, iy2 - c), color, 2)
            # Bottom-right
            cv2.line(overlay, (ix2, iy2), (ix2 - c, iy2), color, 2)
            cv2.line(overlay, (ix2, iy2), (ix2, iy2 - c), color, 2)

            # Thin dashed box fill (between corners)
            self._draw_dashed_line(overlay, (ix1, iy1), (ix2, iy1), color, dash=5, gap=5)
            self._draw_dashed_line(overlay, (ix2, iy1), (ix2, iy2), color, dash=5, gap=5)
            self._draw_dashed_line(overlay, (ix2, iy2), (ix1, iy2), color, dash=5, gap=5)
            self._draw_dashed_line(overlay, (ix1, iy2), (ix1, iy1), color, dash=5, gap=5)

        # Blend overlay at 70% opacity for detection boxes
        cv2.addWeighted(overlay, 0.7, display, 0.3, 0, display)

        # --- Draw tracked/locked target (full opacity, DJI-style brackets) ---
        if self.target_center and self.tracking_enabled:
            cx, cy = self.target_center

            if self.target_locked:
                color = (0, 255, 0)     # Green when locked
                if self.target_bbox:
                    x1, y1, x2, y2 = self.target_bbox
                    corner = max(12, min(24, (x2 - x1) // 4))
                    # Corner brackets (full opacity, DJI style)
                    cv2.line(display, (x1, y1), (x1 + corner, y1), color, 2)
                    cv2.line(display, (x1, y1), (x1, y1 + corner), color, 2)
                    cv2.line(display, (x2, y1), (x2 - corner, y1), color, 2)
                    cv2.line(display, (x2, y1), (x2, y1 + corner), color, 2)
                    cv2.line(display, (x1, y2), (x1 + corner, y2), color, 2)
                    cv2.line(display, (x1, y2), (x1, y2 - corner), color, 2)
                    cv2.line(display, (x2, y2), (x2 - corner, y2), color, 2)
                    cv2.line(display, (x2, y2), (x2, y2 - corner), color, 2)

                    # Dashed border between corners
                    self._draw_dashed_rect(display, x1, y1, x2, y2, color, dash=8, gap=6)

            else:
                color = (0, 200, 200)

            # Tracking circle at center
            cv2.circle(display, (cx, cy), 6, color, -1)
            cv2.circle(display, (cx, cy), 20, color, 2)

        with self._annotated_lock:
            self._annotated_frame = display

    def _draw_dashed_rect(self, img, x1, y1, x2, y2, color, dash=8, gap=6):
        """Draw a dashed rectangle border."""
        pts = [
            ((x1, y1), (x2, y1)),   # Top
            ((x2, y1), (x2, y2)),   # Right
            ((x2, y2), (x1, y2)),   # Bottom
            ((x1, y2), (x1, y1)),   # Left
        ]
        for (p1, p2) in pts:
            self._draw_dashed_line(img, p1, p2, color, dash, gap)

    def _draw_dashed_line(self, img, p1, p2, color, dash=8, gap=6):
        """Draw a dashed line between two points."""
        x1, y1 = p1
        x2, y2 = p2
        length = int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5)
        if length == 0:
            return
        dx = (x2 - x1) / length
        dy = (y2 - y1) / length
        pos = 0
        while pos < length:
            end = min(pos + dash, length)
            sx = int(x1 + dx * pos)
            sy = int(y1 + dy * pos)
            ex = int(x1 + dx * end)
            ey = int(y1 + dy * end)
            cv2.line(img, (sx, sy), (ex, ey), color, 1)
            pos += dash + gap

    def get_annotated_frame(self):
        """Get the latest annotated frame for streaming."""
        with self._annotated_lock:
            if self._annotated_frame is not None:
                return self._annotated_frame.copy()
            return None

    def get_tracking_state(self):
        """Get current tracking state for PID controller."""
        with self._lock:
            return {
                "status": self.status,
                "target_center": self.target_center,
                "target_bbox": self.target_bbox,
                "target_label": self.target_label,
                "confidence": self._tracking_confidence,
                "locked": self.target_locked,
                "custom_target": self._custom_target,
            }

    def stop(self):
        """Stop tracking thread."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        print("[TRACKER] Stopped.")
