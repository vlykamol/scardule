/// How the phone is standing, read from gravity.
///
/// The motion sensor is used rather than the screen's orientation, which does not change
/// when the iPhone's rotation lock is on, and cannot tell a phone lying flat.
library;

enum PhonePose {
  portrait,
  upsideDown,

  /// On its side with the top of the phone to the left, or to the right.
  landscapeLeft,
  landscapeRight,

  /// Lying down, or leaning back too far to film a person.
  flat;

  bool get isLandscape => this == landscapeLeft || this == landscapeRight;
}

/// Turns gravity readings into a [PhonePose], ignoring shakes and staying put near 45 degrees.
class PhonePoseReader {
  double _x = 0, _y = 0, _z = 0;
  bool _started = false;
  PhonePose? pose;

  /// Takes one accelerometer reading as sensors_plus gives it: an upright phone reads +y,
  /// one with its top to the left reads +x, and one lying on its back reads +z.
  PhonePose add(double x, double y, double z) {
    final keep = _started ? 0.7 : 0.0;
    _started = true;
    _x = keep * _x + (1 - keep) * x;
    _y = keep * _y + (1 - keep) * y;
    _z = keep * _z + (1 - keep) * z;
    return pose = _classify();
  }

  PhonePose _classify() {
    final across = _x.abs();
    final along = _y.abs();
    final back = _z.abs();
    // More than about 50 degrees from upright.
    if (back * back > 0.6 * (across * across + along * along + back * back)) return PhonePose.flat;
    final was = pose;
    // Near the diagonal, keep the previous answer instead of flickering.
    if (was != null && was != PhonePose.flat && (across - along).abs() < 0.15 * (across + along)) {
      return was;
    }
    if (along >= across) return _y > 0 ? PhonePose.portrait : PhonePose.upsideDown;
    return _x > 0 ? PhonePose.landscapeLeft : PhonePose.landscapeRight;
  }
}

/// What to tell the user, or null if the phone is as the exercise needs it.
String? phoneProblem(PhonePose? pose, String orientation) {
  final landscape = orientation == 'landscape';
  return switch (pose) {
    null => 'Checking how the phone is standing…',
    PhonePose.flat => 'Stand the phone up.\nIt is lying too flat.',
    PhonePose.upsideDown when !landscape => 'The phone is upside down.\nTurn it the right way up.',
    PhonePose.portrait when !landscape => null,
    PhonePose.landscapeLeft || PhonePose.landscapeRight when landscape => null,
    _ => landscape ? 'Turn the phone sideways\n(landscape).' : 'Hold the phone upright\n(portrait).',
  };
}
