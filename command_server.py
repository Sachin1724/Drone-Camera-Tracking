"""
DJI-Style Drone Prototype — WebSocket Command Server
=====================================================
Receives commands from the smartphone controller via WebSocket.
Falls back from BLE to WebSocket for maximum compatibility.
"""

import asyncio
import threading
import json
import queue
import config


class CommandServer:
    """
    WebSocket command server.
    Receives command strings, parses them, and posts to the command queue.
    Also broadcasts status updates to connected clients.
    """

    def __init__(self):
        self.command_queue = queue.Queue()
        self._stop_event = threading.Event()
        self._thread = None
        self._clients = set()
        self._loop = None
        self._status_data = {}

    def start(self):
        """Start the WebSocket server in a daemon thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_server,
                                        name="CommandServer",
                                        daemon=True)
        self._thread.start()

    def _run_server(self):
        """Run asyncio event loop for WebSocket server."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._start_ws_server())
        except RuntimeError:
            pass  # Expected during shutdown

    async def _start_ws_server(self):
        """Start WebSocket server and run forever."""
        try:
            import websockets
            server = await websockets.serve(
                self._handle_client,
                config.WS_HOST,
                config.WS_PORT,
                ping_interval=20,
                ping_timeout=10
            )
            print(f"[COMMAND] WebSocket server at ws://0.0.0.0:{config.WS_PORT}")

            # Keep running until stop
            while not self._stop_event.is_set():
                await asyncio.sleep(0.5)

            server.close()
            await server.wait_closed()
        except Exception as e:
            print(f"[COMMAND] WebSocket server error: {e}")

    async def _handle_client(self, websocket, path=None):
        """Handle a single WebSocket client connection."""
        self._clients.add(websocket)
        remote = websocket.remote_address
        print(f"[COMMAND] Client connected: {remote}")

        try:
            async for message in websocket:
                message = message.strip()
                if not message:
                    continue

                cmd, payload = config.parse_command(message)
                if cmd:
                    self.command_queue.put((cmd, payload))
                    print(f"[COMMAND] Received: {cmd.value}"
                          f"{f' ({payload})' if payload else ''}")

                    # Acknowledge
                    await websocket.send(json.dumps({
                        "type": "ack",
                        "command": cmd.value,
                        "status": "ok"
                    }))
                else:
                    await websocket.send(json.dumps({
                        "type": "error",
                        "message": f"Unknown command: {message}"
                    }))

        except Exception:
            pass
        finally:
            self._clients.discard(websocket)
            print(f"[COMMAND] Client disconnected: {remote}")

    def broadcast_status(self, status_dict):
        """Broadcast status update to all connected clients."""
        self._status_data = status_dict

        if self._loop and self._clients:
            message = json.dumps({"type": "status", **status_dict})
            # Schedule broadcast in the event loop
            asyncio.run_coroutine_threadsafe(
                self._broadcast(message),
                self._loop
            )

    async def _broadcast(self, message):
        """Send message to all connected clients."""
        disconnected = set()
        for ws in self._clients:
            try:
                await ws.send(message)
            except Exception:
                disconnected.add(ws)
        self._clients -= disconnected

    def stop(self):
        """Stop the command server."""
        self._stop_event.set()
        if self._loop:
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout=3)
        print("[COMMAND] Stopped.")
