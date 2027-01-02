import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/app_lock.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  late Directory folder;
  final calls = <String>[];

  setUp(() {
    folder = Directory.systemTemp.createTempSync();
    calls.clear();
    messenger.setMockMethodCallHandler(lockChannel, (call) async {
      calls.add(call.method);
      return 2;
    });
  });
  tearDown(() {
    messenger.setMockMethodCallHandler(lockChannel, null);
    folder.deleteSync(recursive: true);
  });

  test('locked until earned, then locked again after the time', () async {
    final lock = await AppLock.open(folder.path);
    final now = DateTime(2027, 1, 1, 12);
    expect(lock.isUnlocked(now), isFalse);
    lock.blocking = true;
    await lock.earn(now);
    expect(lock.isUnlocked(now.add(const Duration(minutes: 14))), isTrue);
    expect(lock.isUnlocked(now.add(const Duration(minutes: 15))), isFalse);
    await lock.apply(now.add(const Duration(minutes: 20)));
    expect(calls, ['remind', 'unlock', 'lock']);
    expect(lock.unavailable, isNull);
  });

  test('settings are kept, and a damaged file is ignored', () async {
    final lock = await AppLock.open(folder.path)
      ..reps = 20;
    await lock.save();
    expect((await AppLock.open(folder.path)).reps, 20);
    File('${folder.path}/app_lock.json').writeAsStringSync('{oops');
    expect((await AppLock.open(folder.path)).reps, 10);
  });

  test('any exercise, amount and time can be chosen and kept', () async {
    final lock = await AppLock.open(folder.path)
      ..exercise = 'plank'
      ..holdSeconds = 45
      ..reps = 7
      ..minutes = 3;
    await lock.save();
    final again = await AppLock.open(folder.path);
    expect(
      [again.exercise, again.holdSeconds, again.reps, again.minutes],
      ['plank', 45, 7, 3],
    );
    expect(again.goal, '45 seconds of plank');
    again.exercise = 'crunch';
    expect(again.goal, '7 crunches');
    expect(AppLock.step(15, up: true, max: 240), 20);
    expect(AppLock.step(15, up: false, max: 240), 14);
    expect(AppLock.step(1, up: false, max: 240), 1);
    expect(AppLock.step(238, up: true, max: 240), 240);
  });

  test('without the flag nothing is asked of Screen Time', () async {
    final lock = await AppLock.open(folder.path);
    await lock.chooseApps();
    await lock.apply(DateTime(2027));
    expect(calls, isEmpty);
  });

  test('the time left counts down', () async {
    final lock = await AppLock.open(folder.path)
      ..minutes = 120;
    final now = DateTime(2027, 1, 1, 12);
    expect(lock.timeLeft(now), isNull);
    await lock.earn(now);
    expect(lock.timeLeft(now), '2:00:00');
    expect(lock.timeLeft(now.add(const Duration(minutes: 106))), '14:00');
    expect(lock.timeLeft(now.add(const Duration(minutes: 119, seconds: 55))), '0:05');
    expect(lock.timeLeft(now.add(const Duration(hours: 2))), isNull);
  });

  test('the time is saved as the Shortcuts action reads it', () async {
    final lock = await AppLock.open(folder.path);
    final now = DateTime(2027, 1, 1, 12);
    await lock.earn(now);
    final saved = jsonDecode(File('${folder.path}/app_lock.json').readAsStringSync()) as Map;
    expect(saved['unlockedUntilMs'], now.add(const Duration(minutes: 15)).millisecondsSinceEpoch);
  });

  test('a refusal is shown, not thrown', () async {
    messenger.setMockMethodCallHandler(lockChannel, (call) async {
      throw PlatformException(code: 'denied', message: 'Needs a paid account');
    });
    final lock = await AppLock.open(folder.path)
      ..blocking = true;
    await lock.chooseApps();
    expect(lock.unavailable, 'Needs a paid account');
  });
}
