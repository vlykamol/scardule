import 'dart:ui';

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';
import 'package:scardule/framing.dart';

const pull = CameraSetup(
  view: 'either',
  hint: 'hang',
  visible: ['wrist', 'hip'],
  topMargin: 0.25,
);

Map<String, Landmark> at(double wrists, {double x = 0.5, double sure = 1}) => {
  'left_wrist': Landmark(x, wrists, 0, sure),
  'left_hip': const Landmark(0.5, 0.7, 0, 1),
};

void main() {
  test('one side of each joint is enough', () {
    expect(framingProblem(pull, at(0.3)), isNull);
  });

  test('hands at the top edge leave no room for the head', () {
    expect(framingProblem(pull, at(0.02)), contains('room above your wrists'));
  });

  test('a joint that is unclear, outside or cropped off is not in view', () {
    expect(framingProblem(pull, at(0.3, sure: 0.2)), contains('wrists'));
    expect(framingProblem(pull, at(-0.1)), contains('wrists'));
    final shown = shownPart(0.46, 0.75);
    expect(framingProblem(pull, at(0.3, x: 0.1), shown), contains('wrists'));
    expect(framingProblem(pull, at(0.3, x: 0.3), shown), isNull);
  });

  test('nobody, and exercises that ask nothing', () {
    expect(framingProblem(pull, const {}), contains('Nobody'));
    expect(framingProblem(null, const {}), isNull);
  });

  test('filling the screen crops the sides or the top and bottom', () {
    expect(shownPart(0.375, 0.75), const Rect.fromLTWH(0.25, 0, 0.5, 1));
    expect(shownPart(2, 1), const Rect.fromLTWH(0, 0.25, 1, 0.5));
  });

  test('a warning does not flicker', () {
    final warning = SteadyWarning();
    expect(warning.add(0, 'a'), isNull);
    expect(warning.add(0.5, null), isNull);
    expect(warning.add(0.6, 'a'), isNull);
    expect(warning.add(1.7, 'a'), 'a');
    expect(warning.add(1.8, null), 'a');
    expect(warning.add(2.4, null), isNull);
  });
}
