/// Ports `tests/unit/test_rep_counting.py` and `test_quick_movements.py`.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';

import 'poses.dart';

/// Feeds squats to a counter at 20 frames per second.
class Squats {
  final RepCounter counter = RepCounter(asset('squat'));
  final List<RepResult> results = [];
  int frame = 0;

  double get seconds => frame / fps;

  void move(List<int> kneeAngles, {int lowestBack = 70}) {
    final deepest = kneeAngles.reduce((a, b) => a < b ? a : b);
    for (final angle in kneeAngles) {
      final done = deepest == 170 ? 0.0 : (170 - angle) / (170 - deepest);
      final pose = squatPose(
        angle.toDouble(),
        seconds,
        85 - done * (85 - lowestBack),
      );
      final result = counter.update(pose);
      if (result != null) results.add(result);
      frame++;
    }
  }

  void stand([double howLong = 0.5]) =>
      move(List.filled((howLong * fps).round(), 170));

  (int, int) get score => (counter.reps, counter.missed);
}

/// Halves of a squat, to stop in the middle of one.
final down = [for (var a = 170; a >= 70; a -= 5) a];
final up = [for (var a = 75; a <= 170; a += 5) a];

void main() {
  for (final (name, deepest, lowestBack, reps, missed) in [
    ('squat', 70, 70, 3, 0),
    ('too shallow', 115, 75, 0, 3),
    ('half squat', 100, 70, 0, 3),
    ('bending over to pick something up', 80, 35, 0, 0),
    ('walking', 145, 80, 0, 0),
  ]) {
    test('squats: $name', () {
      final squats = Squats()
        ..move(angles(deepest, reps: 3), lowestBack: lowestBack);
      expect(squats.score, (reps, missed));
      expect(
        squats.results.where((r) => !r.counted).map((r) => r.problem).toSet(),
        missed == 0 ? isEmpty : {'go lower'},
      );
    });
  }

  test('a result says when, how long and how deep', () {
    final squats = Squats()..move(angles(70));
    final result = squats.results.single;
    expect(result.counted, isTrue);
    expect(result.problem, '');
    expect(result.depth, closeTo(70, 1e-6));
    // Angles exactly on a limit come out a hair off, so the rep runs from the
    // frame at 135 degrees to the one at 160: frames 7 to 38
    expect(result.durationSeconds, closeTo(31 / fps, 1e-9));
    expect(result.seconds, closeTo(38 / fps, 1e-9));
  });

  test('state, feedback and values follow the Python app', () {
    final squats = Squats();
    final counter = squats.counter;
    expect((counter.stateName, counter.feedback), ('get ready', ''));
    expect(counter.values, {'knee': null, 'body_tilt': null, 'back': null});

    counter.update(frameOf(0, const {}, confidence: 0));
    expect(counter.stateName, 'get ready');
    expect(
      counter.feedback,
      'Low pose confidence: move closer or adjust lighting',
    );
    expect(counter.values.values, everyElement(isNull));

    counter.update(squatPose(100, 0.05, 80));
    expect(counter.feedback, 'Get into the standing position');
    expect(counter.values['knee'], closeTo(100, 1e-6));

    squats.frame = 2;
    squats.stand();
    expect(counter.stateName, 'standing');
    expect(counter.feedback, 'Reps: 0 | standing');

    squats.move(down);
    expect(counter.stateName, 'bottom');
    squats.move(up.sublist(0, up.length - 4));
    expect(counter.stateName, 'rising');
    while (counter.reps == 0) {
      squats.move([170]);
    }
    expect(counter.feedback, 'Rep #1 complete!');
    squats.stand();
    expect(counter.feedback, 'Reps: 1 | standing');
  });

  test('reset clears the counts and the rep in progress', () {
    final squats = Squats()..move(angles(70));
    squats
      ..move(angles(115))
      ..move(down);
    expect(squats.score, (1, 1));
    final counter = squats.counter..reset();

    expect((counter.reps, counter.missed), (0, 0));
    expect((counter.stateName, counter.feedback), ('get ready', ''));
    expect(counter.values.values, everyElement(isNull));
    squats.move(up);
    expect(squats.score, (0, 0));
    squats
      ..stand()
      ..move(angles(70));
    expect(squats.score, (1, 0));
    expect(counter.feedback, isNot(contains('#2')));
  });

  for (final (pause, reps) in [(0.8, 2), (3.0, 1)]) {
    test('a pause of ${pause}s in the middle of a rep', () {
      final squats = Squats()
        ..stand()
        ..move(angles(70))
        ..move(down);
      squats.frame += (pause * fps).round(); // update() is not called
      squats.move(up);

      // A long pause drops the rep without reporting it as missed
      expect(squats.score, (reps, 0));
      expect(squats.counter.stateName, 'standing');
      squats
        ..stand()
        ..move(angles(70));
      expect(squats.score, (reps + 1, 0));
    });
  }

  for (final (secondsDown, reps) in [(0.5, 0), (1.2, 1)]) {
    test('a squat lasting ${secondsDown}s', () {
      final counter = RepCounter(asset('squat'));
      final frames = [
        ...List.filled(fps, false),
        ...List.filled((secondsDown * fps).round(), true),
        ...List.filled(fps, false),
      ];
      for (final (number, down) in frames.indexed) {
        counter.update(_boxSquat(down, number / fps));
      }
      expect((counter.reps, counter.missed), (reps, 0));
    });
  }

  for (final (deepest, reps) in [(70, 10), (90, 10), (100, 10), (125, 0)]) {
    test('push-ups down to $deepest degrees', () {
      final counter = RepCounter(asset('push-up'));
      final results = <RepResult>[];
      var frame = 0;
      for (final angle in angles(deepest, reps: 10)) {
        final result = counter.update(pushUpPose(angle, frame++ / fps));
        if (result != null) results.add(result);
      }
      expect(counter.reps, reps);
      for (final result in results.where((r) => r.counted)) {
        expect(result.depth, closeTo(deepest, 1e-6));
      }
    });
  }

  test('moving the arms while standing is not a push-up', () {
    final counter = RepCounter(asset('push-up'));
    var frame = 0;
    for (final angle in angles(70, reps: 3)) {
      counter.update(pushUpPose(angle, frame++ / fps, standing: true));
    }
    expect((counter.reps, counter.missed), (0, 0));
    expect(counter.stateName, 'get ready');
  });

  test('pose confidence is the mean visibility of the body joints', () {
    final landmarks = {
      for (final name in mediapipeJoints.values)
        name: Landmark(0, 0, 0, name.endsWith('mouth') ? 0 : 0.8),
    };
    expect(mediapipeJoints, hasLength(14));
    expect(poseConfidence(landmarks), closeTo(0.8, 1e-12));
    expect(poseConfidence(const {}), 0);
  });
}

PoseFrame _boxSquat(bool down, double seconds) {
  final hip = down ? (0.35, 0.7) : (0.5, 0.5);
  final points = {
    'shoulder': (hip.$1 + (down ? 0.05 : 0), hip.$2 - 0.3),
    'hip': hip,
    'knee': (0.5, 0.7),
    'ankle': (0.5, 0.9),
  };
  return frameOf(seconds, {
    for (final MapEntry(:key, :value) in points.entries)
      'left_$key': Landmark(value.$1, value.$2, 0, 0.9),
  });
}
