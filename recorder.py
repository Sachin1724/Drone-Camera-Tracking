"""
DJI-Style Drone Prototype — High-Quality Recorder
===================================================
Consumes full-resolution frames and records to disk independently
of the streaming/tracking pipeline.
"""

import cv2
import threading
import time
import os
import config


class Recorder:
    """Independent high-quality video recorder thread."""

    def __init__(self, camera_capture):
        self._camera = camera_capture
        self._writer = None
        self._stop_event = threading.Event()
        self._thread = None
        self._recording = False
        self._lock = threading.Lock()
        self._current_file = None
        self._frame_count = 0
        self._start_time = 0

    @property
    def is_recording(self):
        return self._recording

    @property
    def current_file(self):
        return self._current_file

    @property
    def duration(self):
        if self._recording and self._start_time:
            return time.time() - self._start_time
        return 0

    def start_recording(self):
        """Begin recording to a new timestamped file."""
        with self._lock:
            if self._recording:
                print("[RECORDER] Already recording.")
                return

            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"recording_{timestamp}.avi"
            filepath = os.path.join(config.RECORDINGS_DIR, filename)

            # Use camera's actual resolution if available
            rec_res = getattr(self._camera, 'actual_res', config.RECORDING_RES)

            fourcc = cv2.VideoWriter_fourcc(*config.RECORDING_CODEC)
            self._writer = cv2.VideoWriter(
                filepath,
                fourcc,
                config.RECORDING_FPS,
                rec_res
            )

            if not self._writer.isOpened():
                print(f"[RECORDER] ERROR: Cannot open writer for {filepath}")
                return

            self._current_file = filepath
            self._frame_count = 0
            self._start_time = time.time()
            self._recording = True
            print(f"[RECORDER] ● REC Started → {filename}")

    def stop_recording(self):
        """Stop recording and finalize the video file."""
        with self._lock:
            if not self._recording:
                print("[RECORDER] Not recording.")
                return

            self._recording = False
            if self._writer:
                self._writer.release()
                self._writer = None

            duration = time.time() - self._start_time
            print(f"[RECORDER] ■ STOP — {self._frame_count} frames, "
                  f"{duration:.1f}s → {os.path.basename(self._current_file)}")

    def start(self):
        """Start the recorder consumer thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._record_loop,
                                        name="Recorder",
                                        daemon=True)
        self._thread.start()

    def _record_loop(self):
        """Consumer loop — writes frames from recording queue to disk."""
        while not self._stop_event.is_set():
            try:
                frame = self._camera.recording_queue.get(timeout=0.1)
            except Exception:
                continue

            with self._lock:
                if self._recording and self._writer:
                    # Ensure frame matches recording resolution
                    rec_res = getattr(self._camera, 'actual_res', config.RECORDING_RES)
                    h, w = frame.shape[:2]
                    if (w, h) != rec_res:
                        frame = cv2.resize(frame, rec_res)
                    self._writer.write(frame)
                    self._frame_count += 1

    def stop(self):
        """Stop recording and shut down thread."""
        self.stop_recording()
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        print("[RECORDER] Stopped.")
