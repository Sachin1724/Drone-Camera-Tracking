"""
DJI-Style Drone Prototype — Web Controller Server
===================================================
Serves the smartphone controller HTML/CSS/JS files via HTTP.
Accessible at http://<PC_IP>:8080 from any phone browser.
"""

import os
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import config


class ControllerServer:
    """Simple HTTP server that serves the web controller files."""

    def __init__(self):
        self._server = None
        self._thread = None
        self._stop_event = threading.Event()

        # Path to controller files
        self._web_dir = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "controller"
        )

    def start(self):
        """Start the HTTP server for the web controller."""
        web_dir = self._web_dir

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=web_dir, **kwargs)

            def log_message(self, format, *args):
                pass  # Suppress logs

            def end_headers(self):
                # CORS headers for cross-origin access
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Cache-Control', 'no-cache')
                super().end_headers()

        self._server = ThreadingHTTPServer(
            (config.CONTROLLER_HOST, config.CONTROLLER_PORT),
            Handler
        )
        self._server.timeout = 1

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._serve_loop,
                                        name="ControllerServer",
                                        daemon=True)
        self._thread.start()
        print(f"[CONTROLLER] Web UI at http://0.0.0.0:{config.CONTROLLER_PORT}")

    def _serve_loop(self):
        """Serve requests until stopped."""
        while not self._stop_event.is_set():
            self._server.handle_request()

    def stop(self):
        """Stop the server."""
        self._stop_event.set()
        if self._server:
            self._server.server_close()
        if self._thread:
            self._thread.join(timeout=3)
        print("[CONTROLLER] Stopped.")
