/// One frame of pose data. Ports `core/types.py`.
library;

/// A single body keypoint. [confidence] is MediaPipe's visibility, 0 to 1.
class Landmark {
  const Landmark(this.x, this.y, this.z, this.confidence);

  final double x, y, z, confidence;
}

/// The pose seen in one camera frame.
class PoseFrame {
  const PoseFrame({
    required this.seconds,
    required this.landmarks,
    required this.worldLandmarks,
    required this.confidence,
    required this.aspectRatio,
  });

  /// Capture time on any monotonic clock.
  final double seconds;

  /// Joint name to position in the upright picture: x and y are fractions of its
  /// width and height. Empty when no person was found.
  final Map<String, Landmark> landmarks;

  /// Joint name to 3D position in meters, used for angles.
  final Map<String, Landmark> worldLandmarks;

  /// How clearly the pose was seen, 0 to 1. See [poseConfidence].
  final double confidence;

  /// Width / height of the upright picture.
  final double aspectRatio;
}

/// MediaPipe's 33-point index to our joint name.
const Map<int, String> mediapipeJoints = {
  9: 'left_mouth',
  10: 'right_mouth',
  11: 'left_shoulder',
  12: 'right_shoulder',
  13: 'left_elbow',
  14: 'right_elbow',
  15: 'left_wrist',
  16: 'right_wrist',
  23: 'left_hip',
  24: 'right_hip',
  25: 'left_knee',
  26: 'right_knee',
  27: 'left_ankle',
  28: 'right_ankle',
};

const List<String> _bodyJoints = [
  'left_shoulder',
  'right_shoulder',
  'left_elbow',
  'right_elbow',
  'left_wrist',
  'right_wrist',
  'left_hip',
  'right_hip',
  'left_knee',
  'right_knee',
  'left_ankle',
  'right_ankle',
];

/// Every joint name an exercise file may use, each with a left_ and right_ version.
final Set<String> jointNames = Set.unmodifiable(mediapipeJoints.values);

/// Mean visibility of the body joints. The face is left out, so a hidden face does
/// not make a clear pose unusable. A missing joint counts as not seen.
double poseConfidence(Map<String, Landmark> landmarks) {
  var sum = 0.0;
  for (final name in _bodyJoints) {
    sum += landmarks[name]?.confidence ?? 0.0;
  }
  return sum / _bodyJoints.length;
}
