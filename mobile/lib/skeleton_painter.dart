/// Draws the body points over the camera picture, to show what the model sees.
library;

import 'package:material_ui/material_ui.dart';

import 'counting/counting.dart';

class SkeletonPainter extends CustomPainter {
  SkeletonPainter(this.landmarks);

  final Map<String, Landmark> landmarks;

  static const _bones = [
    ('shoulder', 'elbow'),
    ('elbow', 'wrist'),
    ('shoulder', 'hip'),
    ('hip', 'knee'),
    ('knee', 'ankle'),
  ];

  @override
  void paint(Canvas canvas, Size size) {
    final line = Paint()
      ..color = Colors.greenAccent
      ..strokeWidth = 3;
    Offset? at(String name) {
      final p = landmarks[name];
      if (p == null || p.confidence < 0.5) return null;
      return Offset(p.x * size.width, p.y * size.height);
    }

    void join(String a, String b) {
      final from = at(a);
      final to = at(b);
      if (from != null && to != null) canvas.drawLine(from, to, line);
    }

    for (final side in ['left', 'right']) {
      for (final (a, b) in _bones) {
        join('${side}_$a', '${side}_$b');
      }
    }
    join('left_shoulder', 'right_shoulder');
    join('left_hip', 'right_hip');
    for (final name in landmarks.keys) {
      final point = at(name);
      if (point != null) canvas.drawCircle(point, 4, line);
    }
  }

  @override
  bool shouldRepaint(SkeletonPainter old) => old.landmarks != landmarks;
}
