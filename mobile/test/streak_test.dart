import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/streak.dart';

void main() {
  final days = workoutDays([
    DateTime(2026, 12, 29, 8),
    DateTime(2026, 12, 30, 23, 59),
    DateTime(2026, 12, 31, 0, 1),
    DateTime(2026, 12, 31, 9),
    DateTime(2026, 12, 20),
  ]);

  test('a streak lasts through today until the day is over', () {
    expect(currentStreak(days, DateTime(2026, 12, 31, 20)), 3);
    expect(currentStreak(days, DateTime(2027, 1, 1, 20)), 3);
    expect(currentStreak(days, DateTime(2027, 1, 2)), 0);
    expect(currentStreak({}, DateTime(2027)), 0);
  });

  test('the longest run is kept after it breaks', () {
    expect(longestStreak(days), 3);
    expect(longestStreak({}), 0);
  });
}
