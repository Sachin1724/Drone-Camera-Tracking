import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../widgets/interactive_stream.dart';

class ControllerScreen extends StatefulWidget {
  final String serverIp;

  const ControllerScreen({super.key, required this.serverIp});

  @override
  State<ControllerScreen> createState() => _ControllerScreenState();
}

class _ControllerScreenState extends State<ControllerScreen> {
  late WebSocketChannel _channel;
  bool _isConnected = false;
  bool _isRecording = false;
  
  // Telemetry state
  String _trackingStatus = "IDLE";
  int _confidence = 0;
  String _targetLabel = "None";
  int _battery = 100;
  int _fps = 0;

  @override
  void initState() {
    super.initState();
    _connectWebSocket();
  }

  void _connectWebSocket() {
    try {
      final wsUrl = Uri.parse('ws://${widget.serverIp}:8765');
      _channel = WebSocketChannel.connect(wsUrl);
      
      setState(() {
        _isConnected = true;
      });

      _channel.stream.listen(
        (message) {
          try {
            final data = jsonDecode(message);
            if (data['type'] == 'status') {
              setState(() {
                _trackingStatus = data['tracking']['status'] ?? "IDLE";
                _confidence = data['tracking']['confidence'] ?? 0;
                _targetLabel = data['tracking']['target_label'] ?? "None";
                _isRecording = data['recording'] ?? false;
                _battery = data['telemetry']['battery'] ?? 100;
                _fps = data['telemetry']['fps'] ?? 0;
              });
            }
          } catch (e) {
            debugPrint("Error parsing message: $e");
          }
        },
        onDone: () {
          setState(() {
            _isConnected = false;
          });
        },
        onError: (error) {
          setState(() {
            _isConnected = false;
          });
          debugPrint("WebSocket Error: $error");
        },
      );
    } catch (e) {
      debugPrint("Could not connect: $e");
      setState(() {
        _isConnected = false;
      });
    }
  }

  void _sendCommand(String command) {
    if (_isConnected) {
      _channel.sink.add(command);
    }
  }

  @override
  void dispose() {
    _channel.sink.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Stack(
        children: [
          // Background Video Stream
          Positioned.fill(
            child: InteractiveStream(
              serverIp: widget.serverIp,
              onTapTarget: (x, y) {
                _sendCommand('TARGET:$x,$y');
              },
              onDrawRect: (x1, y1, x2, y2) {
                _sendCommand('TARGET_RECT:$x1,$y1,$x2,$y2');
              },
            ),
          ),
          
          // HUD Overlay
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(16.0),
              child: Column(
                children: [
                  _buildTopBar(),
                  const Spacer(),
                  _buildBottomControls(),
                ],
              ),
            ),
          ),
          
          // Connection Lost Overlay
          if (!_isConnected)
            Container(
              color: Colors.black87,
              child: const Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(Icons.warning_amber_rounded, color: Colors.orange, size: 48),
                    SizedBox(height: 16),
                    Text(
                      "CONNECTION LOST",
                      style: TextStyle(color: Colors.red, fontSize: 24, fontWeight: FontWeight.bold),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _buildTopBar() {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        // Left - App Logo & Signal
        Row(
          children: [
            IconButton(
              icon: const Icon(Icons.arrow_back, color: Colors.white70),
              onPressed: () => Navigator.pop(context),
            ),
            const SizedBox(width: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.black54,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: _isConnected ? Colors.green : Colors.red),
              ),
              child: Row(
                children: [
                  Icon(
                    _isConnected ? Icons.signal_wifi_4_bar : Icons.signal_wifi_off,
                    color: _isConnected ? Colors.green : Colors.red,
                    size: 16,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    _isConnected ? "HD LINK" : "OFFLINE",
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 16),
            if (_isRecording)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(
                  color: Colors.red.withAlpha(204), // 0.8 * 255
                  borderRadius: BorderRadius.circular(20),
                ),
                child: const Row(
                  children: [
                    Icon(Icons.fiber_manual_record, color: Colors.white, size: 14),
                    SizedBox(width: 4),
                    Text("REC", style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                  ],
                ),
              ),
          ],
        ),

        // Center - Tracking Status
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
          decoration: BoxDecoration(
            color: Colors.black54,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(
              color: _trackingStatus == "LOCKED" || _trackingStatus == "TRACKING" 
                  ? Colors.green 
                  : Colors.grey,
            ),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                _trackingStatus,
                style: TextStyle(
                  color: _trackingStatus == "LOCKED" || _trackingStatus == "TRACKING" 
                      ? Colors.green 
                      : Colors.white,
                  fontWeight: FontWeight.bold,
                ),
              ),
              if (_targetLabel != "None")
                Text("$_targetLabel: $_confidence%", style: const TextStyle(fontSize: 10, color: Colors.white70)),
            ],
          ),
        ),

        // Right - Battery & Vision Data
        Row(
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.black54,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Row(
                children: [
                  const Icon(Icons.speed, color: Colors.white70, size: 16),
                  const SizedBox(width: 4),
                  Text("$_fps FPS", style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                ],
              ),
            ),
            const SizedBox(width: 16),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.black54,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Row(
                children: [
                  Icon(
                    _battery > 20 ? Icons.battery_full : Icons.battery_alert,
                    color: _battery > 20 ? Colors.green : Colors.red,
                    size: 16,
                  ),
                  const SizedBox(width: 4),
                  Text("$_battery%", style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                ],
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _buildBottomControls() {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        // Stop Tracking Button
        FloatingActionButton(
          heroTag: "stop_track",
          backgroundColor: Colors.redAccent,
          onPressed: () => _sendCommand('DISABLE_TRACKING'),
          child: const Icon(Icons.close),
        ),

        // Map / Radar Mini-map (Dummy placement)
        Container(
          width: 100,
          height: 100,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: Colors.black45,
            border: Border.all(color: Colors.white24, width: 2),
          ),
          child: const Center(
            child: Icon(Icons.radar, color: Colors.green, size: 48),
          ),
        ),

        // Record Button
        FloatingActionButton(
          heroTag: "record_btn",
          backgroundColor: _isRecording ? Colors.white : Colors.red,
          onPressed: () {
            if (_isRecording) {
              _sendCommand('STOP_RECORD');
            } else {
              _sendCommand('START_RECORD');
            }
          },
          child: Icon(
            _isRecording ? Icons.stop : Icons.videocam,
            color: _isRecording ? Colors.red : Colors.white,
          ),
        ),
      ],
    );
  }
}
