"""
DJI-Style Drone Prototype — MJPEG Streaming Server
====================================================
Serves low-latency MJPEG video stream over HTTP.
Accessible from any browser at http://<IP>:8554/stream
"""

import threading
import time
import cv2
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import config


class StreamServer:
    """MJPEG-over-HTTP streaming server for live preview."""

    def __init__(self):
        self._frame = None
        self._frame_lock = threading.Lock()
        self._server = None
        self._thread = None
        self._stop_event = threading.Event()

    def update_frame(self, frame):
        """Update the latest frame to stream (thread-safe)."""
        if frame is None:
            return
        _, jpeg = cv2.imencode(
            '.jpg', frame,
            [cv2.IMWRITE_JPEG_QUALITY, config.STREAM_JPEG_QUALITY]
        )
        with self._frame_lock:
            self._frame = jpeg.tobytes()

    def get_jpeg(self):
        """Get latest JPEG bytes."""
        with self._frame_lock:
            return self._frame

    def start(self):
        """Start HTTP server in a daemon thread."""
        server_instance = self

        class MJPEGHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/stream' or self.path.startswith('/stream?'):
                    self.send_response(200)
                    self.send_header('Content-Type',
                                     'multipart/x-mixed-replace; boundary=frame')
                    self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, pre-check=0, post-check=0, max-age=0')
                    self.send_header('Pragma', 'no-cache')
                    self.send_header('Expires', '-1')
                    self.send_header('Connection', 'close')
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.end_headers()

                    while not server_instance._stop_event.is_set():
                        jpeg = server_instance.get_jpeg()
                        if jpeg:
                            try:
                                self.wfile.write(b'--frame\r\n')
                                self.wfile.write(b'Content-Type: image/jpeg\r\n')
                                self.wfile.write(
                                    f'Content-Length: {len(jpeg)}\r\n\r\n'.encode()
                                )
                                self.wfile.write(jpeg)
                                self.wfile.write(b'\r\n')
                            except (BrokenPipeError, ConnectionResetError,
                                    ConnectionAbortedError):
                                break
                        time.sleep(0.033)  # ~30 FPS cap

                elif self.path == '/snapshot' or self.path.startswith('/snapshot?'):
                    jpeg = server_instance.get_jpeg()
                    if jpeg:
                        self.send_response(200)
                        self.send_header('Content-Type', 'image/jpeg')
                        self.send_header('Content-Length', str(len(jpeg)))
                        self.send_header('Access-Control-Allow-Origin', '*')
                        self.end_headers()
                        self.wfile.write(jpeg)
                    else:
                        self.send_response(503)
                        self.end_headers()

                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, format, *args):
                pass  # Suppress HTTP logs

        self._server = ThreadingHTTPServer(
            (config.STREAM_HOST, config.STREAM_PORT),
            MJPEGHandler
        )
        self._server.timeout = 1

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._serve_loop,
                                        name="StreamServer",
                                        daemon=True)
        self._thread.start()
        print(f"[STREAM] MJPEG server at http://0.0.0.0:{config.STREAM_PORT}/stream")

    def _serve_loop(self):
        """Serve HTTP requests until stopped."""
        while not self._stop_event.is_set():
            self._server.handle_request()

    def stop(self):
        """Stop the streaming server."""
        self._stop_event.set()
        if self._server:
            self._server.server_close()
        if self._thread:
            self._thread.join(timeout=3)
        print("[STREAM] Stopped.")
