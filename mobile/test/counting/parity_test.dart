/// Compares the Dart counter with the Python app, frame for frame.
///
/// Skipped unless SCARDULE_PARITY_DIR names a folder of JSON files, made by
/// `tool/make_parity.py` from made-up poses, or from recordings. Recordings are
/// personal data: keep them out of the repository.
///
///     SCARDULE_PARITY_DIR=/path/to/folder flutter test test/counting
///
/// Each file is `{"poses": [...], "runs": [...]}`. A pose is as
/// `devtools/analyze.py` saves it: `t` seconds, `c` confidence, `a` aspect ratio,
/// `i` and `w` landmarks as `[x, y, z, visibility]`. A run is the exercise file
/// (`label`, `yaml`), what the Python app showed for each pose (`expected`) and
/// at the end of the session (`end`).
library;

import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';

Map<String, Landmark> _landmarks(Object? points) => {
  for (final MapEntry(:key, :value)
      in (points! as Map<String, dynamic>).entries)
    key: Landmark(
      (value[0] as num).toDouble(),
      (value[1] as num).toDouble(),
      (value[2] as num).toDouble(),
      (value[3] as num).toDouble(),
    ),
};

PoseFrame _frame(Map<String, dynamic> pose) => PoseFrame(
  seconds: (pose['t'] as num).toDouble(),
  landmarks: _landmarks(pose['i']),
  worldLandmarks: _landmarks(pose['w']),
  confidence: (pose['c'] as num).toDouble(),
  aspectRatio: (pose['a'] as num).toDouble(),
);

void main() {
  final folder = Platform.environment['SCARDULE_PARITY_DIR'];

  test(
    'matches the Python app frame for frame',
    () {
      final files =
          Directory(folder!)
              .listSync()
              .whereType<File>()
              .where((file) => file.path.endsWith('.json'))
              .toList()
            ..sort((a, b) => a.path.compareTo(b.path));
      expect(files, isNotEmpty);

      var frames = 0, results = 0, runs = 0, holds = 0;
      var largestDifference = 0.0;

      void same(double? actual, Object? expected, String where) {
        if (expected == null || actual == null) {
          expect(actual, expected, reason: where);
          return;
        }
        final difference = (actual - (expected as num)).abs();
        largestDifference = math.max(largestDifference, difference);
        if (difference > 1e-9) fail('$where: $actual, Python $expected');
      }

      for (final file in files) {
        final data = jsonDecode(file.readAsStringSync());
        final name = file.uri.pathSegments.last;
        final poses = [
          for (final pose in data['poses'])
            _frame(pose as Map<String, dynamic>),
        ];
        for (final run in data['runs']) {
          final definition = ExerciseDefinition.parse(run['yaml'] as String);
          final counter = ExerciseCounter(definition);
          final expected = run['expected'] as List;
          expect(expected, hasLength(poses.length));
          final times = <double>[];
          for (final (number, pose) in poses.indexed) {
            final want = expected[number] as Map<String, dynamic>;
            final where = '$name ${run['label']} frame $number';
            RepResult? result;
            if (counter is RepCounter) {
              result = counter.update(pose);
            } else {
              counter.update(pose);
            }

            final got = (counter.stateName, counter.feedback);
            final wanted = (want['state'], want['feedback']);
            if (got != wanted) fail('$where: $got, Python $wanted');
            expect(
              counter.doneRightPercent,
              want['percent'],
              reason: '$where percent',
            );

            final values = want['values'] as Map<String, dynamic>;
            expect(counter.values.keys, values.keys, reason: where);
            for (final MapEntry(:key, :value) in values.entries) {
              same(counter.values[key], value, '$where $key');
            }

            if (counter is HoldCounter) {
              expect(
                (counter.holds, counter.activeSide),
                (want['holds'], want['side']),
                reason: where,
              );
              same(counter.currentSeconds, want['current'], '$where current');
              same(counter.totalSeconds, want['total'], '$where total');
              same(counter.bestSeconds, want['best'], '$where best');
              same(counter.badFormSeconds, want['bad'], '$where bad');
              final bySide = want['bySide'] as Map<String, dynamic>;
              expect(counter.secondsBySide.keys, bySide.keys, reason: where);
              for (final MapEntry(:key, :value) in bySide.entries) {
                same(counter.secondsBySide[key], value, '$where $key side');
              }
              continue;
            }

            counter as RepCounter;
            expect(
              (counter.reps, counter.missed),
              (want['reps'], want['missed']),
              reason: where,
            );
            expect(counter.missedReasons, want['reasons'], reason: where);
            same(counter.activeSeconds, want['active'], '$where active');
            final wantResult = want['result'] as Map<String, dynamic>?;
            expect(result == null, wantResult == null, reason: where);
            if (result != null) {
              results++;
              expect(
                (result.counted, result.problem),
                (wantResult!['counted'], wantResult['problem']),
                reason: where,
              );
              same(result.seconds, wantResult['seconds'], where);
              same(result.durationSeconds, wantResult['duration'], where);
              same(result.depth, wantResult['depth'], where);
              if (result.counted) times.add(result.seconds);
            }
          }

          final end = run['end'] as Map<String, dynamic>?;
          if (end != null) {
            final where = '$name ${run['label']} end';
            counter.finish();
            same(counter.activeSeconds, end['active'], '$where active');
            expect(counter.doneRightPercent, end['percent'], reason: where);
            same(
              calories(definition, counter.activeSeconds, 70),
              end['calories'],
              '$where calories',
            );
            if (counter is HoldCounter) {
              final wantHolds = end['holds'] as List;
              expect(counter.holds, wantHolds.length, reason: where);
              holds += wantHolds.length;
            }
          }
          frames += poses.length;
          runs++;
          if (name.startsWith('rec-')) {
            debugPrint(
              '$name ${run['label']}: '
              '${counter is RepCounter ? 'reps=${counter.reps} missed=${counter.missed}' : ''} times='
              '${times.map((t) => t.toStringAsFixed(2)).toList()}',
            );
          }
        }

        // The app computes this itself; recordings store what Python computed
        if (!name.startsWith('fuzz-')) {
          for (final pose in poses) {
            if (pose.landmarks.isNotEmpty) {
              expect(
                poseConfidence(pose.landmarks),
                closeTo(pose.confidence, 1e-5),
              );
            }
          }
        }
      }
      debugPrint(
        'Parity: ${files.length} files, $runs runs, $frames frames, $results '
        'reps and missed reps, $holds holds, largest difference '
        '$largestDifference',
      );
    },
    skip: folder == null
        ? 'set SCARDULE_PARITY_DIR to compare with recordings'
        : false,
    timeout: const Timeout(Duration(minutes: 10)),
  );
}
