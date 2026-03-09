"""
DJI-Style Drone Prototype — Camera Capture Thread
===================================================
Captures frames from USB camera and distributes to both pipelines:
  • Full-resolution → Recording queue
  • Downscaled     → Tracking + Streaming queue
"""

import cv2
import threading
import time
import queue
import sys
import config


class CameraCapture:
    """Thread-safe camera capture with dual-output frame distribution."""

    def __init__(self):
        self.cap = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None

        # Camera management
        self.current_camera = config.CAMERA_INDEX
        self.available_cameras = []
        self._switching = threading.Event()  # Set during camera switch

        # Latest frames (thread-safe access)
        self._full_frame = None
        self._preview_frame = None
        self._frame_lock = threading.Lock()

        # Queues for consumers
        self.recording_queue = queue.Queue(maxsize=60)   # ~2 sec buffer
        self.preview_queue = queue.Queue(maxsize=10)      # Low-latency

        # Metrics
        self.fps = 0
        self.frame_count = 0
        self._fps_time = time.time()

    @staticmethod
    def list_cameras(max_index=None):
        """Enumerate available camera devices."""
        if max_index is None:
            max_index = config.MAX_CAMERAS
        cams = []
        backend = cv2.CAP_DSHOW if sys.platform == 'win32' else cv2.CAP_ANY
        for i in range(max_index):
            cap = cv2.VideoCapture(i, backend)
            if cap.isOpened():
                ret, _ = cap.read()
                if ret:
                    cams.append(i)
            cap.release()
            time.sleep(0.1)  # Let backend fully release
        return cams

    def start(self):
        """Open camera and start capture thread."""
        # Discover available cameras
        print("[CAMERA] Scanning for cameras...")
        self.available_cameras = self.list_cameras()
        print(f"[CAMERA] Available cameras: {self.available_cameras}")

        if not self.available_cameras:
            raise RuntimeError("No cameras found!")

        # Use configured camera or first available
        if self.current_camera not in self.available_cameras:
            self.current_camera = self.available_cameras[0]

        self._open_camera(self.current_camera)

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._capture_loop,
                                        name="CameraCapture",
                                        daemon=True)
        self._thread.start()

    def _open_camera(self, index):
        """Open a specific camera device."""
        if self.cap and self.cap.isOpened():
            self.cap.release()
            time.sleep(0.2)  # Let backend fully release

        # Use DirectShow on Windows (more reliable than MSMF)
        backend = cv2.CAP_DSHOW if sys.platform == 'win32' else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(index, backend)

        # Try to set desired resolution, but don't fail if camera can't do it
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.RECORDING_RES[0])
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.RECORDING_RES[1])
        self.cap.set(cv2.CAP_PROP_FPS, config.CAMERA_FPS)

        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open camera {index}")

        # Read the actual resolution the camera is using
        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.actual_res = (actual_w, actual_h)
        self.current_camera = index
        print(f"[CAMERA] Opened camera {index} at {actual_w}x{actual_h}")

    def switch_camera(self, index):
        """Switch to a specific camera by index (thread-safe)."""
        if index not in self.available_cameras:
            print(f"[CAMERA] Camera {index} not available. "
                  f"Available: {self.available_cameras}")
            return False

        if index == self.current_camera:
            print(f"[CAMERA] Already on camera {index}")
            return True

        print(f"[CAMERA] Switching to camera {index}...")
        self._switching.set()       # Pause capture loop
        time.sleep(0.1)             # Let current frame finish

        with self._lock:
            try:
                self._open_camera(index)
                self._switching.clear()  # Resume capture
                return True
            except Exception as e:
                print(f"[CAMERA] Switch failed: {e}")
                # Try to reopen previous camera
                try:
                    self._open_camera(self.current_camera)
                except Exception:
                    pass
                self._switching.clear()
                return False

    def next_camera(self):
        """Cycle to the next available camera."""
        if len(self.available_cameras) <= 1:
            print("[CAMERA] Only one camera available")
            return False

        current_idx = self.available_cameras.index(self.current_camera)
        next_idx = (current_idx + 1) % len(self.available_cameras)
        next_cam = self.available_cameras[next_idx]
        return self.switch_camera(next_cam)

    def _capture_loop(self):
        """Main capture loop — runs in dedicated thread."""
        while not self._stop_event.is_set():
            # Pause during camera switch
            if self._switching.is_set():
                time.sleep(0.05)
                continue

            with self._lock:
                if self.cap is None or not self.cap.isOpened():
                    time.sleep(0.01)
                    continue
                ret, frame = self.cap.read()

            if not ret:
                time.sleep(0.01)
                continue

            # Full-resolution frame
            full_frame = frame.copy()

            # Downscaled preview frame
            preview_frame = cv2.resize(frame, config.PREVIEW_RES)

            # Update latest frames (thread-safe)
            with self._frame_lock:
                self._full_frame = full_frame
                self._preview_frame = preview_frame

            # Push to recording queue (non-blocking, drop oldest if full)
            try:
                self.recording_queue.put_nowait(full_frame)
            except queue.Full:
                try:
                    self.recording_queue.get_nowait()
                except queue.Empty:
                    pass
                self.recording_queue.put_nowait(full_frame)

            # Push to preview queue (non-blocking, drop oldest if full)
            try:
                self.preview_queue.put_nowait(preview_frame)
            except queue.Full:
                try:
                    self.preview_queue.get_nowait()
                except queue.Empty:
                    pass
                self.preview_queue.put_nowait(preview_frame)

            # FPS calculation
            self.frame_count += 1
            elapsed = time.time() - self._fps_time
            if elapsed >= 1.0:
                self.fps = self.frame_count / elapsed
                self.frame_count = 0
                self._fps_time = time.time()

    def get_full_frame(self):
        """Get the latest full-resolution frame (thread-safe)."""
        with self._frame_lock:
            return self._full_frame.copy() if self._full_frame is not None else None

    def get_preview_frame(self):
        """Get the latest downscaled preview frame (thread-safe)."""
        with self._frame_lock:
            return self._preview_frame.copy() if self._preview_frame is not None else None

    def stop(self):
        """Stop capture and release camera."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        if self.cap:
            self.cap.release()
        print("[CAMERA] Stopped.")

    @property
    def is_running(self):
        return self._thread is not None and self._thread.is_alive()
