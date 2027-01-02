/// Timed holds, done-right share and calories. Frame-for-frame agreement with
/// Python is checked by `parity_test.dart`.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';

import 'poses.dart';

/// A forearm plank seen from the side, with the hips [sag] below the line.
PoseFrame plankPose(double seconds, {double sag = 0, bool flipped = false}) {
  final points = {
    'shoulder': (0.25, 0.50),
    'elbow': (0.25, 0.65),
    'hip': (0.55, 0.50 + sag),
    'knee': (0.70, 0.50),
    'ankle': (0.85, 0.50),
  };
  return frameOf(seconds, {
    for (final side in ['left', 'right'])
      for (final MapEntry(:key, :value) in points.entries)
        '${side}_$key': Landmark(value.$1, value.$2, 0, 0.95),
  });
}

/// A side plank facing the camera, resting on [side].
PoseFrame sidePlankPose(double seconds, String side) {
  const low = {
    'shoulder': (0.28, 0.52),
    'elbow': (0.28, 0.72),
    'hip': (0.55, 0.60),
    'knee': (0.69, 0.66),
    'ankle': (0.82, 0.72),
  };
  const top = {
    'shoulder': (0.28, 0.36),
    'elbow': (0.32, 0.44),
    'hip': (0.55, 0.48),
    'knee': (0.69, 0.56),
    'ankle': (0.82, 0.62),
  };
  final other = side == 'left' ? 'right' : 'left';
  Map<String, Landmark> marks(String side, Map<String, (double, double)> at) =>
      {
        for (final MapEntry(:key, :value) in at.entries)
          '${side}_$key': Landmark(value.$1, value.$2, 0, 0.95),
      };
  final image = {...marks(side, low), ...marks(other, top)};
  // The body in a straight line, for the 3D angles
  const straight = {
    'shoulder': -0.6,
    'elbow': -0.6,
    'hip': 0.0,
    'knee': 0.3,
    'ankle': 0.6,
  };
  return frameOf(
    seconds,
    image,
    world: {
      for (final name in image.keys)
        name: Landmark(straight[name.split('_')[1]]!, 0, 0, 0.95),
    },
  );
}

void main() {
  /// Feeds [count] seconds of poses, from [start].
  void feed(
    ExerciseCounter counter,
    int start,
    int count,
    PoseFrame Function(double) pose,
  ) {
    for (var i = start * fps; i < (start + count) * fps; i++) {
      counter.update(pose(i / fps));
    }
  }

  test('a plank is timed from when good form began', () {
    final counter = ExerciseCounter(asset('plank')) as HoldCounter;
    expect((counter.stateName, counter.doneRightPercent), ('idle', null));

    counter.update(plankPose(0));
    expect(
      (counter.stateName, counter.feedback),
      ('confirming', 'Starting hold...'),
    );
    feed(counter, 0, 10, plankPose);
    expect(counter.stateName, 'holding');
    expect(counter.currentSeconds, closeTo(10, 0.1));
    expect(counter.secondsBySide, isEmpty);

    feed(counter, 10, 1, (t) => plankPose(t, sag: 0.1));
    expect(
      (counter.stateName, counter.feedback),
      ('paused', 'Lift your hips'),
    );
    feed(counter, 11, 5, plankPose);
    counter.finish();
    expect(counter.holds, 1);
    expect(counter.totalSeconds, closeTo(15, 0.2));
    expect(counter.currentSeconds, 0);
    expect(counter.doneRightPercent, inInclusiveRange(92, 95));

    counter.reset();
    expect((counter.holds, counter.totalSeconds, counter.feedback), (0, 0, ''));
  });

  test('each side of a side plank is timed separately', () {
    final counter = ExerciseCounter(asset('side-plank')) as HoldCounter;
    expect(counter.secondsBySide, {'left': 0, 'right': 0});
    feed(counter, 0, 10, (t) => sidePlankPose(t, 'left'));
    feed(counter, 10, 12, (t) => sidePlankPose(t, 'right'));
    expect((counter.holds, counter.activeSide), (1, 'right'));
    counter.finish();
    expect(counter.secondsBySide['left'], closeTo(10, 0.2));
    expect(counter.secondsBySide['right'], closeTo(12, 0.2));
  });

  test('reasons for misses are tallied', () {
    final counter = RepCounter(asset('squat'));
    var frame = 0;
    for (final angle in angles(110, reps: 2)) {
      counter.update(squatPose(angle.toDouble(), frame++ / fps, 80));
    }
    expect(counter.missedReasons, {'go lower': 2});
    expect((counter.tip, counter.doneRightPercent), ('go lower', 0));
  });

  test('calories are MET times weight times hours', () {
    expect(calories(asset('plank'), 60, 70), closeTo(2.8 * 70 / 60, 1e-12));
    expect(() => calories(asset('plank'), 60, 0), throwsArgumentError);
    expect(() => calories(asset('plank'), -1, 70), throwsArgumentError);
  });
}
