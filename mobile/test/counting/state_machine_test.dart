/// Ports `tests/unit/test_state_machine.py`.
library;

import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';

import 'poses.dart';

Map<String, Object> state(
  Map<String, Object> knee,
  String previous,
  String next, [
  Map<String, Object> settings = const {},
]) => {
  'pose': {'knee': knee},
  'previous': previous,
  'next': next,
  ...settings,
};

/// A made-up exercise with four states, using one knee angle and the ankle's height.
ExerciseDefinition definition({
  Map<String, Map<String, Object>> states = const {},
  Map<String, Object> changes = const {},
}) {
  final Map<String, Map<String, Object>> built = {
    'up': state({'min': 150}, 'rising', 'going down'),
    'going down': state({'max': 130}, 'up', 'down'),
    'down': state({'max': 90}, 'going down', 'rising', {'missed': 'go lower'}),
    'rising': state({'min': 110}, 'down', 'up'),
  };
  for (final MapEntry(:key, :value) in states.entries) {
    built[key]!.addAll(value);
  }
  // JSON is valid YAML
  return ExerciseDefinition.parse(
    jsonEncode({
      'name': 'sample',
      'display_name': 'Sample',
      'met': 5,
      'measurements': {
        'knee': {
          'angle': ['hip', 'knee', 'ankle'],
        },
        'ankle_y': {'y': 'ankle'},
      },
      'depth': 'knee',
      'start': 'up',
      'states': built,
      ...changes,
    }),
  );
}

/// Feeds a counter frames, with the knee at a given angle for a given time.
class Person {
  Person({
    this.rate = 20,
    Map<String, Map<String, Object>> states = const {},
    Map<String, Object> changes = const {},
  }) : counter = RepCounter(definition(states: states, changes: changes));

  final int rate;
  final RepCounter counter;
  final List<RepResult> results = [];
  int micros = 0;

  RepCounter hold(
    double angle, {
    double seconds = 0.2,
    double ankleY = 0.9,
    double confidence = 1.0,
  }) {
    final theta = angle * math.pi / 180;
    final world = {
      'left_hip': const Landmark(0, 0, 0, 1),
      'left_knee': const Landmark(0, 0.4, 0, 1),
      'left_ankle': Landmark(
        0.4 * math.sin(theta),
        0.4 - 0.4 * math.cos(theta),
        0,
        1,
      ),
    };
    final image = {'left_ankle': Landmark(0.5, ankleY, 0, 1)};
    for (var i = 0; i < (seconds * rate).round(); i++) {
      final result = counter.update(
        frameOf(micros / 1e6, image, world: world, confidence: confidence),
      );
      if (result != null) results.add(result);
      micros += (1e6 / rate).round();
    }
    return counter;
  }

  RepCounter rep([List<double> middle = const [80, 120]]) {
    for (final angle in [170.0, 120.0, ...middle]) {
      hold(angle);
    }
    return hold(170);
  }

  List<RepResult> get reps => [...results.where((r) => r.counted)];
}

List<Map<String, Object>> form([Map<String, Object> settings = const {}]) => [
  {
    'pose': {
      'ankle_y': {'min': 0.8},
    },
    'message': 'feet down',
    ...settings,
  },
];

void oneRepWithFeetUp(Person person, double seconds) {
  person
    ..hold(170)
    ..hold(120)
    ..hold(80, seconds: seconds, ankleY: 0.5)
    ..hold(80)
    ..hold(120)
    ..hold(170);
}

void main() {
  test('a rep counts once, after every state', () {
    final person = Person();
    final seen = [
      for (final angle in [170.0, 120.0, 80.0, 120.0])
        person.hold(angle).stateName,
    ];
    expect(seen, ['up', 'going down', 'down', 'rising']);
    expect(person.results, isEmpty);
    final counter = person.hold(170, seconds: 1);
    expect((counter.stateName, counter.reps), ('up', 1));
    expect(person.reps.single.durationSeconds, closeTo(0.6, 1e-9));
    expect(person.reps.single.depth, closeTo(80, 1e-6));
  });

  for (final rate in [8, 15, 30, 60]) {
    test('the count does not depend on the frame rate ($rate fps)', () {
      final person = Person(
        rate: rate,
        states: {
          'down': {'min_seconds': 0.1},
        },
      );
      for (var i = 0; i < 4; i++) {
        for (final angle in [170.0, 120.0, 80.0, 120.0]) {
          person.hold(angle, seconds: 0.5);
        }
      }
      person.hold(170);
      expect(person.reps, hasLength(4));
    });
  }

  test('skipping a state is a miss with its tip', () {
    final person = Person();
    person.rep([100, 120]);
    expect(person.reps, isEmpty);
    expect(person.results.single.problem, 'go lower');
    person.rep();
    expect((person.counter.reps, person.counter.missed), (1, 1));
  });

  test('a skipped state without a tip is named', () {
    final person = Person(
      states: {
        'down': {'missed': ''},
      },
    );
    person.rep([100, 120]);
    expect(person.results.single.problem, 'down not reached');
  });

  test('a rep must begin in the start state', () {
    final person = Person()..hold(80);
    expect(person.hold(120).stateName, 'get ready');
    person.hold(170);
    expect((person.counter.reps, person.counter.missed), (0, 0));
  });

  for (final (seconds, reps) in [(0.3, 0), (0.7, 1)]) {
    test('a state held for ${seconds}s when 0.5s is needed', () {
      final person =
          Person(
              states: {
                'down': {'min_seconds': 0.5},
              },
            )
            ..hold(170)
            ..hold(120)
            ..hold(80, seconds: seconds)
            ..hold(120, seconds: 1)
            ..hold(170);
      expect(person.reps, hasLength(reps));
      if (reps == 0) {
        expect(person.results.single.problem, 'go lower');
      }
    });
  }

  test('a tip is made up for a state held too briefly', () {
    final person =
        Person(
            states: {
              'down': {'min_seconds': 1, 'missed': ''},
            },
          )
          ..hold(170)
          ..hold(120)
          ..hold(80)
          ..hold(170);
    expect(person.results.single.problem, 'hold down for 1s');
  });

  test('one misread frame does not end a state early', () {
    final person =
        Person(
            states: {
              'down': {'min_seconds': 0.3},
            },
          )
          ..hold(170)
          ..hold(120)
          ..hold(80, seconds: 0.1)
          ..hold(140, seconds: 0.05);
    expect(person.hold(80, seconds: 0.5).stateName, 'down');
    person
      ..hold(120)
      ..hold(170);
    expect(person.reps, hasLength(1));
  });

  test('the start state can require being held', () {
    final person = Person(
      states: {
        'up': {'min_seconds': 1},
      },
    );
    person.rep();
    expect((person.counter.reps, person.counter.missed), (0, 0));
    person
      ..hold(170, seconds: 1.2)
      ..hold(120)
      ..hold(80)
      ..hold(120)
      ..hold(170);
    expect(person.reps, hasLength(1));
  });

  test('a state must not last longer than max_seconds', () {
    final person =
        Person(
            states: {
              'down': {'max_seconds': 1},
            },
          )
          ..hold(170)
          ..hold(120)
          ..hold(80, seconds: 2)
          ..hold(120)
          ..hold(170);
    expect(person.reps, isEmpty);
    expect(person.results.single.problem, 'down took too long');
  });

  test('bad form stops a rep counting', () {
    final person = Person(
      changes: {
        'form': form({'grace_seconds': 0.2}),
      },
    );
    person
      ..hold(170)
      ..hold(120)
      ..hold(80, seconds: 0.1, ankleY: 0.5);
    expect(person.counter.feedback, 'feet down');
    person
      ..hold(80)
      ..hold(120)
      ..hold(170);
    expect(person.reps, hasLength(1)); // Brief enough to forgive

    oneRepWithFeetUp(person, 0.5);
    expect(person.reps, hasLength(1));
    expect(person.results.last.problem, 'feet down');
  });

  test('an optional form rule counts the rep, with its message', () {
    final person = Person(
      changes: {
        'form': form({'required': false}),
      },
    );
    oneRepWithFeetUp(person, 0.5);
    expect(person.reps.single.problem, 'feet down');
  });

  test('changes are measured from the start state', () {
    final person = Person(
      states: {
        'down': {
          'pose': {
            'knee': {'max': 90},
            'ankle_y': {'max_change': -0.1},
          },
        },
      },
    );
    person.rep();
    expect(person.reps, isEmpty);
    person
      ..hold(120)
      ..hold(80, ankleY: 0.7)
      ..hold(120)
      ..hold(170);
    expect(person.reps, hasLength(1));
  });

  test('the start state can require coming back to the same place', () {
    final person = Person(
      states: {
        'up': {
          'pose': {
            'knee': {'min': 150},
            'ankle_y': {'min': 0.0, 'max_change': 0.05},
          },
        },
      },
    );
    for (final angle in [170.0, 120.0, 80.0, 120.0]) {
      person.hold(angle, ankleY: 0.5);
    }
    person.hold(170, ankleY: 0.7);
    expect(person.reps, isEmpty);
    person.hold(170, ankleY: 0.52);
    expect(person.reps, hasLength(1));
  });

  for (final (attempt, missed) in [
    (
      {
        'during': {
          'knee': {'max': 95},
        },
      },
      0,
    ),
    (
      {
        'during': {
          'knee': {'max': 105},
        },
      },
      1,
    ),
    (
      {
        'always': {
          'ankle_y': {'max': 0.8},
        },
      },
      0,
    ),
    (
      {
        'always': {
          'ankle_y': {'max': 1.0},
        },
      },
      1,
    ),
  ]) {
    test('other movements are not missed reps: $attempt', () {
      final person = Person(changes: {'attempt': attempt})..rep([100, 120]);
      expect(person.counter.missed, missed);
    });
  }

  for (final (seconds, reps) in [(0.5, 1), (2.0, 0)]) {
    test('tracking lost for ${seconds}s', () {
      final person = Person()
        ..hold(170)
        ..hold(120)
        ..hold(80);
      final counter = person.hold(80, seconds: seconds, confidence: 0.1);
      expect(counter.feedback, contains('Low pose confidence'));
      person
        ..hold(120)
        ..hold(170);
      expect((counter.reps, counter.missed), (reps, 0));
    });
  }

  test('no person and a clock going backwards are safe', () {
    final person = Person();
    person.counter.update(frameOf(0, const {}, confidence: 0));
    expect(person.counter.stateName, 'get ready');
    person.hold(170);
    person.micros -= 5000000;
    person.hold(120);
    expect(person.rep().reps, 1);
  });

  test('the hint of the state is shown', () {
    final person = Person(
      states: {
        'up': {'hint': 'stand tall'},
      },
    );
    expect(person.hold(100).feedback, 'stand tall');
    expect(person.hold(170).feedback, 'stand tall');
  });

  test('a rep starts only in good form, also after an ignored movement', () {
    final person = Person(
      changes: {
        'form': form({'grace_seconds': 9}),
        'attempt': {
          'during': {
            'knee': {'max': 50},
          },
        },
      },
    );
    expect(person.hold(170, ankleY: 0.5).stateName, 'get ready');
    person.rep([100, 120]);
    person
      ..hold(120)
      ..hold(100);
    expect(person.hold(170, ankleY: 0.5).stateName, 'get ready');
    expect(person.hold(170).stateName, 'up');
  });

  test('time when the person was not visible is not bad form', () {
    final person =
        Person(
            changes: {
              'form': form({'grace_seconds': 0.2}),
            },
          )
          ..hold(170)
          ..hold(120)
          ..hold(80, seconds: 0.05, ankleY: 0.5)
          ..hold(80, seconds: 0.6, confidence: 0.1)
          ..hold(80)
          ..hold(120)
          ..hold(170);
    expect(person.reps, hasLength(1));
  });
}
