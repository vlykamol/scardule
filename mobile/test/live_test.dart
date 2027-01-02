import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/live.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('scardule/live');
  final messenger = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  final week = [true, false, false, false, false, false, false];

  tearDown(() => messenger.setMockMethodCallHandler(channel, null));

  test('sends the streak, week and unlock time', () async {
    final calls = <MethodCall>[];
    messenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call);
      return null;
    });
    final until = DateTime(2027, 1, 1, 12);
    await Live.update(streak: 3, week: week, unlockedUntil: until);
    await Live.update(streak: 3, week: week);
    expect(calls.first.method, 'update');
    expect(calls.first.arguments, {
      'streak': 3,
      'week': week,
      'unlockedUntilMs': until.millisecondsSinceEpoch,
    });
    expect((calls.last.arguments as Map)['unlockedUntilMs'], isNull);
  });

  test('does nothing without a native side', () async {
    await Live.update(streak: 0, week: week);
  });

  test('swallows a native error', () async {
    messenger.setMockMethodCallHandler(channel, (call) async {
      throw PlatformException(code: 'no');
    });
    await Live.update(streak: 0, week: week);
  });
}
