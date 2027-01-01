/// Made-up poses, like the ones in the Python tests. No recordings of people.
library;

import 'dart:io';
import 'dart:math' as math;

import 'package:scardule/counting/counting.dart';

const int fps = 20;

/// The exercise as shipped with the app. Tests run from the `mobile` folder.
ExerciseDefinition asset(String name) => ExerciseDefinition.parse(
  File('assets/exercises/$name.yaml').readAsStringSync(),
);

PoseFrame frameOf(
  double seconds,
  Map<String, Landmark> landmarks, {
  Map<String, Landmark>? world,
  double confidence = 0.9,
  double aspectRatio = 1.0,
}) => PoseFrame(
  seconds: seconds,
  landmarks: landmarks,
  worldLandmarks: world ?? landmarks,
  confidence: confidence,
  aspectRatio: aspectRatio,
);

Map<String, Landmark> _marks(
  Map<String, (double, double)> points,
  List<String> sides,
  double confidence,
) => {
  for (final side in sides)
    for (final MapEntry(:key, :value) in points.entries)
      '${side}_$key': Landmark(value.$1, value.$2, 0, confidence),
};

/// A side view of someone bending their knees, with their back at the given slope.
PoseFrame squatPose(double kneeAngle, double seconds, double backTilt) {
  final bend = (180 - kneeAngle) * math.pi / 180 / 2;
  final knee = (0.5 + 0.2 * math.sin(bend), 0.9 - 0.2 * math.cos(bend));
  final hip = (knee.$1 - 0.2 * math.sin(bend), knee.$2 - 0.2 * math.cos(bend));
  final lean = backTilt * math.pi / 180;
  return frameOf(
    seconds,
    _marks(
      {
        'shoulder': (
          hip.$1 + 0.3 * math.cos(lean),
          hip.$2 - 0.3 * math.sin(lean),
        ),
        'hip': hip,
        'knee': knee,
        'ankle': (0.5, 0.9),
      },
      ['left'],
      0.9,
    ),
  );
}

/// Knee angles for squats from standing (170) down to [deepest] and back.
List<int> angles(int deepest, {int reps = 1}) => [
  for (var i = 0; i < reps; i++) ...[
    for (var a = 170; a > deepest; a -= 5) a,
    for (var a = deepest; a <= 170; a += 5) a,
  ],
];

/// A 16:9 side view. The shoulders come down as the elbows bend.
PoseFrame pushUpPose(int elbowAngle, double seconds, {bool standing = false}) {
  final bend = (170 - elbowAngle) / 90;
  final theta = elbowAngle * math.pi / 180;
  final shoulderY = 0.45 + 0.30 * bend;
  final points = standing
      ? {
          'shoulder': (0.5, 0.2),
          'elbow': (0.5, 0.35),
          'wrist': (0.5, elbowAngle > 120 ? 0.5 : 0.25),
          'hip': (0.5, 0.5),
          'knee': (0.5, 0.7),
          'ankle': (0.5, 0.9),
        }
      : {
          'shoulder': (0.30, shoulderY),
          'elbow': (0.30 + 0.15 * bend, (shoulderY + 0.8) / 2),
          'wrist': (0.30, 0.80),
          'hip': (0.48, (shoulderY + 0.80) / 2),
          'knee': (0.60, 0.75),
          'ankle': (0.75, 0.80),
        };
  final world = {
    'shoulder': (0.0, 0.0),
    'elbow': (0.0, 0.3),
    'wrist': (0.3 * math.sin(theta), 0.3 - 0.3 * math.cos(theta)),
    'hip': (0.6, 0.0),
    'knee': (1.0, 0.0),
    'ankle': (1.4, 0.0),
  };
  return frameOf(
    seconds,
    _marks(points, ['left', 'right'], 0.9),
    world: _marks(world, ['left', 'right'], 0.9),
    aspectRatio: 16 / 9,
  );
}
