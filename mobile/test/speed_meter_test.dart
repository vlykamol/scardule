import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/speed_meter.dart';

/// Feeds results at [rate] a second from [from] to [to] seconds.
void feed(SpeedMeter meter, double from, double to, int rate, {bool person = true}) {
  for (var i = (from * rate).round(); i < (to * rate).round(); i++) {
    meter.add(i / rate, person: person);
  }
}

void main() {
  test('a steady rate reads the same everywhere', () {
    final meter = SpeedMeter();
    feed(meter, 0, 30, 20);
    expect(meter.now, closeTo(20, 1));
    expect(meter.average, closeTo(20, 0.1));
    expect(meter.lowest, closeTo(20, 0.2));
    expect(meter.seenPercent, 100);
  });

  test('a slow stretch of ten seconds shows wherever it falls', () {
    final meter = SpeedMeter();
    feed(meter, 0, 15, 20);
    feed(meter, 15, 25, 8);
    feed(meter, 25, 40, 20);
    expect(meter.lowest, closeTo(8, 0.5));
  });

  test('results without a person do not count', () {
    final meter = SpeedMeter();
    feed(meter, 0, 30, 30, person: false);
    expect(meter.lowest, isNull);
    expect(meter.average, 0);
    expect(meter.seenPercent, 0);
    feed(meter, 30, 60, 12);
    expect(meter.average, closeTo(12, 0.1));
    expect(meter.lowest, closeTo(12, 0.2));
  });

  test('a model that stops answering shows as slow', () {
    final meter = SpeedMeter();
    feed(meter, 0, 20, 20);
    meter.tick(25);
    expect(meter.now, 0);
    expect(meter.lowest, lessThan(11));
  });

  test('a pause is not counted as slowness', () {
    final meter = SpeedMeter();
    feed(meter, 0, 20, 20);
    meter.pause();
    for (var second = 21; second < 60; second++) {
      meter.tick(second.toDouble());
    }
    feed(meter, 60, 80, 20);
    expect(meter.lowest, closeTo(20, 0.2));
    expect(meter.average, closeTo(20, 0.1));
  });
}
