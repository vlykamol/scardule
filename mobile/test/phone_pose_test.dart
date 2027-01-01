import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/phone_pose.dart';

PhonePose read(double x, double y, double z) => PhonePoseReader().add(x, y, z);

void main() {
  test('each way of holding the phone is told apart', () {
    expect(read(0, 9.8, 0), PhonePose.portrait);
    expect(read(0, -9.8, 0), PhonePose.upsideDown);
    expect(read(9.8, 0, 0), PhonePose.landscapeLeft);
    expect(read(-9.8, 0, 0), PhonePose.landscapeRight);
    expect(read(0, 0, 9.8), PhonePose.flat);
    expect(read(0, 0, -9.8), PhonePose.flat);
  });

  test('a phone leaning back against something still counts as standing', () {
    expect(read(0, 7.5, 6.3), PhonePose.portrait); // 40 degrees back
    expect(read(0, 4.2, 8.9), PhonePose.flat); // 65 degrees back
  });

  test('it does not flicker near the diagonal', () {
    final reader = PhonePoseReader()..add(0, 9.8, 0);
    for (var i = 0; i < 30; i++) {
      reader.add(7.2, 6.6, 0);
    }
    expect(reader.pose, PhonePose.portrait);
    for (var i = 0; i < 30; i++) {
      reader.add(9.8, 0, 0);
    }
    expect(reader.pose, PhonePose.landscapeLeft);
  });

  test('the user is asked for the way the exercise needs', () {
    expect(phoneProblem(PhonePose.portrait, 'portrait'), isNull);
    expect(phoneProblem(PhonePose.landscapeLeft, 'landscape'), isNull);
    expect(phoneProblem(PhonePose.landscapeRight, 'landscape'), isNull);
    expect(phoneProblem(PhonePose.portrait, 'landscape'), contains('sideways'));
    expect(phoneProblem(PhonePose.landscapeLeft, 'portrait'), contains('upright'));
    expect(phoneProblem(PhonePose.upsideDown, 'portrait'), contains('upside down'));
    expect(phoneProblem(PhonePose.flat, 'landscape'), contains('flat'));
    expect(phoneProblem(null, 'portrait'), isNotNull);
  });
}
