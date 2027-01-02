/// One pictogram for each exercise, drawn on a 24 by 24 grid with round 1.5 strokes.
///
/// Squat, push-up, plank and crunch are from Nodo Icons (Copyright (c) 2026 Nodo Icons),
/// pull-up is from Iconoven (Appic Marketing). Both are under the MIT licence, whose text
/// is in [iconLicense]. Side plank is drawn here in the same style.
library;

import 'package:material_ui/material_ui.dart';

class ExerciseIcon extends StatelessWidget {
  const ExerciseIcon(this.exercise, {super.key, required this.color, this.size = 48});

  final String exercise;
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) =>
      CustomPaint(size: Size.square(size), painter: _Pictogram(exercise, color));
}

class _Pictogram extends CustomPainter {
  _Pictogram(this.exercise, this.color);

  final String exercise;
  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 24);
    final pen = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    void head(double x, double y, [double r = 2]) => canvas.drawCircle(Offset(x, y), r, pen);
    // Each list is one unbroken line through x, y pairs.
    void lines(List<List<double>> all) {
      for (final points in all) {
        final path = Path()..moveTo(points[0], points[1]);
        for (var i = 2; i < points.length; i += 2) {
          path.lineTo(points[i], points[i + 1]);
        }
        canvas.drawPath(path, pen);
      }
    }

    const floor = [2.75, 20.5, 21.25, 20.5];
    switch (exercise) {
      case 'squat':
        head(10.3, 4.7);
        lines([
          [7, 15, 9, 8.75],
          [7, 15, 12.75, 15, 11.75, 20.75, 14.25, 20.75],
          [9, 9.25, 16, 9.25],
        ]);
      case 'push-up':
        head(18.5, 11.75);
        lines([
          [4, 19.75, 15, 13.75, 15, 20.5],
          floor,
        ]);
      case 'pull-up':
        head(12, 6.75, 1.25);
        lines([
          [2.75, 3, 21.25, 3],
          [5.5, 3, 9.5, 10.5, 14.5, 10.5, 18.5, 3],
          [12, 10.5, 12, 15, 10.75, 21.25],
          [12, 15, 13.25, 21.25],
        ]);
      case 'crunch':
        head(4.79, 10.12);
        lines([
          [10.5, 19.5, 7, 13.75],
          [10.5, 19.5, 15, 13.5, 19, 19.75],
          [7.25, 14, 12, 12.5],
          floor,
        ]);
      case 'plank':
        head(4.75, 11);
        lines([
          [8, 13.5, 21, 19],
          [8, 13.5, 8, 19, 4, 19],
        ]);
      case 'side-plank':
        head(18.5, 8);
        lines([
          [3.5, 19.75, 16, 11.5],
          [15, 12.25, 15, 20.5],
          [14, 12.75, 11.5, 5],
          floor,
        ]);
    }
  }

  @override
  bool shouldRepaint(_Pictogram old) => old.exercise != exercise || old.color != color;
}

const iconLicense = '''
MIT License

Copyright (c) 2026 Nodo Icons
Copyright (c) Appic Marketing (Iconoven)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
''';
