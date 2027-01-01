import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/counting/counting.dart';
import 'package:scardule/session_log.dart';

PoseFrame frame(double seconds) => PoseFrame(
  seconds: seconds,
  landmarks: const {'nose': Landmark(0.123456789, 0.5, -0.25, 1)},
  worldLandmarks: const {},
  confidence: 1,
  aspectRatio: 0.75,
);

void main() {
  late Directory folder;

  setUp(() async => folder = await Directory.systemTemp.createTemp('scardule'));
  tearDown(() => folder.delete(recursive: true));

  List<String> files() => [for (final f in folder.listSync()) f.uri.pathSegments.last]..sort();

  void write(String name, String text) => File('${folder.path}/$name').writeAsStringSync(text);

  test('a frame is saved with shortened numbers', () async {
    final log = await SessionLog.openIn(folder);
    log.add(frame(1), {'e': 'squat'});
    await log.close();
    final saved = jsonDecode(File('${folder.path}/${log.name}').readAsStringSync()) as Map;
    expect(saved['e'], 'squat');
    expect((saved['i'] as Map)['nose'], [0.12346, 0.5, -0.25, 1]);
  });

  test('a session stops growing at the limit', () async {
    final log = await SessionLog.openIn(folder, maxBytes: 1000);
    for (var i = 0; i < 500; i++) {
      log.add(frame(i.toDouble()), const {});
    }
    await log.close();
    expect(File('${folder.path}/${log.name}').lengthSync(), inInclusiveRange(1000, 1200));
  });

  test('only the newest sessions are kept, and nothing else is touched', () async {
    for (var day = 1; day <= 5; day++) {
      write('session-2020-01-0${day}T00-00-00.jsonl', 'x');
    }
    write('session-2020-01-06T00-00-00.jsonl', '');
    write('notes.txt', 'x');
    final log = await SessionLog.openIn(folder);
    await log.close();
    expect(files(), [
      'notes.txt',
      'session-2020-01-04T00-00-00.jsonl',
      'session-2020-01-05T00-00-00.jsonl',
      log.name,
    ]);
  });
}
