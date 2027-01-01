/// Measurements taken from a pose. Ports `tracking/measurements.py` and the parts
/// of `core/geometry.py` it uses.
library;

import 'dart:math' as math;

import 'pose.dart';

const List<String> _sides = ['left', 'right'];

enum MeasurementKind {
  angle('angle', 3),
  tilt('tilt', 2),
  drop('drop', 2),
  across('across', 2),
  distance('distance', 2),
  lineOffset('line_offset', 3),
  x('x', 1),
  y('y', 1);

  const MeasurementKind(this.key, this.joints);

  /// Name in the exercise file.
  final String key;

  /// How many joints it needs.
  final int joints;

  bool get isDegrees => this == angle || this == tilt;

  /// Whether `relative_to` applies.
  bool get isScalable =>
      this == drop || this == across || this == distance || this == lineOffset;
}

/// One number measured from a pose.
class Measurement {
  const Measurement({
    required this.kind,
    required this.joints,
    this.side = 'auto',
    this.relativeTo = const [],
    this.minVisibility = 0.0,
  });

  final MeasurementKind kind;
  final List<String> joints;
  final String side;
  final List<String> relativeTo;
  final double minVisibility;

  /// The value for this pose, or null if it cannot be measured.
  double? measure(PoseFrame pose) {
    // Angles need real 3D positions; the rest need to know which way is down
    final landmarks = kind == MeasurementKind.angle
        ? pose.worldLandmarks
        : pose.landmarks;
    if (side == 'average') {
      var sum = 0.0;
      var known = 0;
      for (final each in _sides) {
        final value = _measureSide(landmarks, each, pose.aspectRatio);
        if (value != null) {
          sum += value;
          known++;
        }
      }
      return known == 0 ? null : sum / known;
    }
    final String? chosen = switch (side) {
      'auto' => _autoSide(landmarks),
      'lower' => lowerSide(pose, minVisibility),
      _ => side,
    };
    if (chosen == null) return null;
    return _measureSide(landmarks, chosen, pose.aspectRatio);
  }

  /// The side whose least visible joint is the more visible one.
  String _autoSide(Map<String, Landmark> landmarks) {
    final sideless = [
      for (final joint in [...joints, ...relativeTo])
        if (!_isOneSided(joint)) joint,
    ];
    if (sideless.isEmpty) return 'left';
    double visibility(String side) => sideless
        .map((joint) => landmarks['${side}_$joint']?.confidence ?? -1.0)
        .reduce(math.min);
    return visibility('left') > visibility('right') ? 'left' : 'right';
  }

  /// The named points on one side, or null unless all are seen clearly enough.
  List<Landmark>? _find(
    Map<String, Landmark> landmarks,
    List<String> names,
    String side,
  ) {
    final found = <Landmark>[];
    for (final name in names) {
      final point = landmarks[_isOneSided(name) ? name : '${side}_$name'];
      if (point == null || !(point.confidence >= minVisibility)) return null;
      found.add(point);
    }
    return found;
  }

  double? _measureSide(
    Map<String, Landmark> landmarks,
    String side,
    double aspectRatio,
  ) {
    final points = _find(landmarks, joints, side);
    if (points == null) return null;
    final double value;
    switch (kind) {
      case MeasurementKind.angle:
        // 0 means two joints are in the same place, so there is no angle to measure
        final angle = _jointAngle(points[0], points[1], points[2]);
        return angle == 0.0 ? null : angle;
      case MeasurementKind.tilt:
        return _tiltDegrees(points[0], points[1], aspectRatio);
      case MeasurementKind.x:
        return points[0].x;
      case MeasurementKind.y:
        return points[0].y;
      case MeasurementKind.lineOffset:
        value = _lineOffset(points[0], points[1], points[2]);
      case MeasurementKind.drop:
        value = points[1].y - points[0].y;
      case MeasurementKind.across:
        value = (points[1].x - points[0].x).abs() * aspectRatio;
      case MeasurementKind.distance:
        value = _imageDistance(points[0], points[1], aspectRatio);
    }
    if (relativeTo.isEmpty) return value;
    final chain = _find(landmarks, relativeTo, side);
    if (chain == null) return null;
    var length = 0.0;
    for (var i = 0; i + 1 < chain.length; i++) {
      length += _imageDistance(chain[i], chain[i + 1], aspectRatio);
    }
    return length > 1e-6 ? value / length : null;
  }
}

/// The person's own side whose shoulder is lower in the picture, or null if
/// either shoulder is seen less clearly than [minVisibility].
String? lowerSide(PoseFrame pose, double minVisibility) {
  final left = pose.landmarks['left_shoulder'];
  final right = pose.landmarks['right_shoulder'];
  if (left == null || right == null) return null;
  if (math.min(left.confidence, right.confidence) < minVisibility) return null;
  return left.y > right.y ? 'left' : 'right';
}

/// Whether the joint name already says left or right.
bool _isOneSided(String joint) =>
    joint.startsWith('left_') || joint.startsWith('right_');

const double _degreesPerRadian = 180.0 / math.pi;

/// Degrees at [b] formed by the points a-b-c, or 0 if two are in the same place.
double _jointAngle(Landmark a, Landmark b, Landmark c) {
  final bax = a.x - b.x, bay = a.y - b.y, baz = a.z - b.z;
  final bcx = c.x - b.x, bcy = c.y - b.y, bcz = c.z - b.z;
  final magnitudeBa = math.sqrt(bax * bax + bay * bay + baz * baz);
  final magnitudeBc = math.sqrt(bcx * bcx + bcy * bcy + bcz * bcz);
  if (magnitudeBa < 1e-6 || magnitudeBc < 1e-6) return 0.0;
  final dot = bax * bcx + bay * bcy + baz * bcz;
  final cosine = math.max(
    -1.0,
    math.min(1.0, dot / (magnitudeBa * magnitudeBc)),
  );
  return math.acos(cosine) * _degreesPerRadian;
}

/// Degrees between the line through two points and horizontal, in the picture.
double _tiltDegrees(Landmark first, Landmark last, double aspectRatio) {
  final dx = (last.x - first.x).abs() * aspectRatio;
  final dy = (last.y - first.y).abs();
  if (dx < 1e-6 && dy < 1e-6) return 90.0;
  return math.atan2(dy, dx) * _degreesPerRadian;
}

/// Distance in the picture, in picture heights.
double _imageDistance(Landmark a, Landmark b, double aspectRatio) {
  final dx = (b.x - a.x) * aspectRatio;
  final dy = b.y - a.y;
  return math.sqrt(dx * dx + dy * dy);
}

/// How far [middle] is below the line from [first] to [last].
double _lineOffset(Landmark first, Landmark middle, Landmark last) {
  final spanX = last.x - first.x;
  if (spanX.abs() < 1e-6) return 0.0;
  final t = (middle.x - first.x) / spanX;
  return middle.y - (first.y + t * (last.y - first.y));
}
