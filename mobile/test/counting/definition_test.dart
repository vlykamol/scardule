/// Loading and checking exercise files.
library;

import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';

import 'poses.dart';

const curl = '''
name: curl
display_name: Biceps Curl
met: 3.5
measurements:
  elbow: {angle: [shoulder, elbow, wrist]}
depth: elbow
start: down
states:
  down: {pose: {elbow: {min: 150}}, previous: up, next: up}
  up: {pose: {elbow: {max: 60}}, previous: down, next: down}
''';

void main() {
  const python = '../src/activity_intelligence/exercises/definitions';
  for (final (name, displayName, orientation) in [
    ('squat', 'Squat', 'portrait'),
    ('push-up', 'Push-up', 'landscape'),
    ('pull-up', 'Pull-up', 'portrait'),
    ('crunch', 'Crunch', 'landscape'),
  ]) {
    test('$name.yaml is the same file as the Python app uses', () {
      expect(
        File('assets/exercises/$name.yaml').readAsBytesSync(),
        File('$python/$name.yaml').readAsBytesSync(),
        reason: 'copy $python/$name.yaml to mobile/assets/exercises/',
      );
    });

    test('$name.yaml loads', () {
      final definition = asset(name);
      expect(
        (definition.name, definition.displayName, definition.orientation),
        (name, displayName, orientation),
      );
    });
  }

  test('the phone is upright unless the file says otherwise', () {
    expect(ExerciseDefinition.parse(curl).orientation, 'portrait');
    expect(
      ExerciseDefinition.parse('${curl}orientation: landscape\n').orientation,
      'landscape',
    );
  });

  Matcher mistake(String message) => throwsA(
    isA<DefinitionError>().having(
      (error) => error.message,
      'message',
      contains(message),
    ),
  );

  test('the timed holds are read as Python reads them', () {
    for (final (name, perSide) in [('plank', false), ('side-plank', true)]) {
      final text = File('$python/$name.yaml').readAsStringSync();
      expect(File('assets/exercises/$name.yaml').readAsStringSync(), text);
      final definition = ExerciseDefinition.parse(text);
      expect((definition.kind, definition.orientation), ('hold', 'landscape'));
      expect(definition.hold!.perSide, perSide);
      expect(ExerciseCounter(definition), isA<HoldCounter>());
    }
  });

  for (final (find, replacement, message) in [
    ('met: 3.5', '', 'met: is missing'),
    ('met: 3.5', 'met: 0', 'met: must be above 0'),
    ('met: 3.5', 'met: true', 'met: must be a number'),
    ('met: 3.5', 'met: .nan', 'met: must be a number'),
    ('name: curl', 'name: Biceps Curl', 'name: use small letters'),
    ('met: 3.5', 'met: 3.5\ncolour: red', 'unknown setting(s): colour'),
    ('met: 3.5', 'met: 3.5\nmet: 9', 'cannot read exercise file'),
    ('met: 3.5', 'met: 3.5\norientation: sideways', 'orientation: must be'),
    ('met: 3.5', 'met: 3.5\norientation: 1', 'orientation: must be text'),
    ('depth: elbow', 'depth: knee', "depth: unknown measurement 'knee'"),
    ('start: down', 'start: middle', "start: unknown state 'middle'"),
    ('next: down}', 'next: top}', "states.up.next: unknown state 'top'"),
    ('previous: down, ', '', 'states.up.previous: is missing'),
    ('max: 60', 'maximum: 60', 'states.up.pose.elbow: unknown setting'),
    ('max: 60', 'min: 100', 'staying still would count reps'),
    ('max: 60', 'min: 60, max: 50', 'min is above max'),
    ('min: 150', 'min_change: 5', 'changes are measured from the start'),
    ('shoulder, elbow, wrist', 'shoulder, elbow', 'elbow.angle: needs 3'),
    ('shoulder, elbow, wrist', 'a, elbow, wrist', "unknown joint 'a'"),
    ('angle: [shoulder, elbow, wrist]', 'side: left', 'exactly one of: angle'),
    ('wrist]}', 'wrist], side: both}', 'side: must be auto'),
    ('wrist]}', 'wrist], relative_to: [hip, knee]}', 'only works with'),
    ('start: down', 'start: down\nform: {}', 'form: must be a list'),
    (
      'start: down',
      'start: down\nform: [{pose: {elbow: {min: 1}}}]',
      'form[1].message: is missing',
    ),
    ('start: down', 'start: down\nlost_seconds: 0', 'lost_seconds: must be'),
  ]) {
    test('a mistake is explained: $message', () {
      expect(curl, contains(find));
      expect(
        () => ExerciseDefinition.parse(curl.replaceFirst(find, replacement)),
        mistake(message),
      );
    });
  }

  test('an empty or broken file is explained', () {
    expect(() => ExerciseDefinition.parse(''), mistake('expected a group'));
    expect(() => ExerciseDefinition.parse('a: ['), mistake('cannot read'));
  });
}
