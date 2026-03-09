import 'package:flutter/material.dart';

class InteractiveStream extends StatefulWidget {
  final String serverIp;
  final Function(int x, int y) onTapTarget;
  final Function(int x1, int y1, int x2, int y2) onDrawRect;

  const InteractiveStream({
    super.key,
    required this.serverIp,
    required this.onTapTarget,
    required this.onDrawRect,
  });

  @override
  State<InteractiveStream> createState() => _InteractiveStreamState();
}

class _InteractiveStreamState extends State<InteractiveStream> {
  Offset? _startDraw;
  Offset? _currentDraw;
  
  // The MJPEG stream URL
  late String streamUrl;
  
  // The inherent size of the stream from the python backend is 640x480
  final double streamWidth = 640.0;
  final double streamHeight = 480.0;

  @override
  void initState() {
    super.initState();
    // Use timestamp in URL to prevent aggressive browser/framework caching
    streamUrl = 'http://${widget.serverIp}:8554/stream';
  }

  void _handleTapDown(TapDownDetails details, BoxConstraints constraints) {
    // Map UI tap coordinates to the 640x480 coordinate space of the backend
    final uiX = details.localPosition.dx;
    final uiY = details.localPosition.dy;
    
    final scaleX = streamWidth / constraints.maxWidth;
    final scaleY = streamHeight / constraints.maxHeight;
    
    final targetX = (uiX * scaleX).round();
    final targetY = (uiY * scaleY).round();
    
    widget.onTapTarget(targetX, targetY);
  }

  void _handlePanStart(DragStartDetails details) {
    setState(() {
      _startDraw = details.localPosition;
      _currentDraw = details.localPosition;
    });
  }

  void _handlePanUpdate(DragUpdateDetails details) {
    setState(() {
      _currentDraw = details.localPosition;
    });
  }

  void _handlePanEnd(DragEndDetails details, BoxConstraints constraints) {
    if (_startDraw != null && _currentDraw != null) {
      final scaleX = streamWidth / constraints.maxWidth;
      final scaleY = streamHeight / constraints.maxHeight;
      
      final x1 = (_startDraw!.dx * scaleX).round();
      final y1 = (_startDraw!.dy * scaleY).round();
      
      final x2 = (_currentDraw!.dx * scaleX).round();
      final y2 = (_currentDraw!.dy * scaleY).round();
      
      // Ensure x1,y1 is top-left and x2,y2 is bottom-right
      final minX = x1 < x2 ? x1 : x2;
      final maxX = x1 > x2 ? x1 : x2;
      final minY = y1 < y2 ? y1 : y2;
      final maxY = y1 > y2 ? y1 : y2;
      
      // Send only if box has actual size
      if (maxX - minX > 5 && maxY - minY > 5) {
         widget.onDrawRect(minX, minY, maxX, maxY);
      }
    }
    
    setState(() {
      _startDraw = null;
      _currentDraw = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        return Stack(
          fit: StackFit.expand,
          children: [
            // MJPEG Stream View
            Image.network(
              streamUrl,
              fit: BoxFit.fill,
              gaplessPlayback: true,
              errorBuilder: (context, error, stackTrace) {
                return Container(
                  color: Colors.black87,
                  child: const Center(
                    child: CircularProgressIndicator(color: Colors.white24),
                  ),
                );
              },
            ),
            
            // Interaction Layer
            GestureDetector(
              onTapDown: (details) => _handleTapDown(details, constraints),
              onPanStart: _handlePanStart,
              onPanUpdate: _handlePanUpdate,
              onPanEnd: (details) => _handlePanEnd(details, constraints),
              child: CustomPaint(
                painter: _SelectionPainter(
                  start: _startDraw,
                  current: _currentDraw,
                ),
                child: Container(
                  color: Colors.transparent,
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

class _SelectionPainter extends CustomPainter {
  final Offset? start;
  final Offset? current;

  _SelectionPainter({this.start, this.current});

  @override
  void paint(Canvas canvas, Size size) {
    if (start == null || current == null) return;
    
    final paintFill = Paint()
      ..color = Colors.cyan.withAlpha(51) // 0.2 * 255
      ..style = PaintingStyle.fill;
      
    final paintStroke = Paint()
      ..color = Colors.cyanAccent
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.0;

    final rect = Rect.fromPoints(start!, current!);
    
    canvas.drawRect(rect, paintFill);
    canvas.drawRect(rect, paintStroke);
    
    // Draw crosshair corners for DJI feel
    _drawCorners(canvas, rect, paintStroke);
  }

  void _drawCorners(Canvas canvas, Rect rect, Paint paint) {
    const double length = 10.0;
    
    // Top-Left
    canvas.drawLine(rect.topLeft, rect.topLeft + const Offset(length, 0), paint);
    canvas.drawLine(rect.topLeft, rect.topLeft + const Offset(0, length), paint);
    
    // Top-Right
    canvas.drawLine(rect.topRight, rect.topRight + const Offset(-length, 0), paint);
    canvas.drawLine(rect.topRight, rect.topRight + const Offset(0, length), paint);
    
    // Bottom-Left
    canvas.drawLine(rect.bottomLeft, rect.bottomLeft + const Offset(length, 0), paint);
    canvas.drawLine(rect.bottomLeft, rect.bottomLeft + const Offset(0, -length), paint);
    
    // Bottom-Right
    canvas.drawLine(rect.bottomRight, rect.bottomRight + const Offset(-length, 0), paint);
    canvas.drawLine(rect.bottomRight, rect.bottomRight + const Offset(0, -length), paint);
  }

  @override
  bool shouldRepaint(covariant _SelectionPainter oldDelegate) {
    return oldDelegate.start != start || oldDelegate.current != current;
  }
}
