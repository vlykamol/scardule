/// Whether the person fits the picture the way the exercise needs.
library;

import 'dart:ui';

import 'counting/counting.dart';

/// The part of the picture that shows when it fills the screen, as fractions of it.
/// [screen] and [picture] are width / height.
Rect shownPart(double screen, double picture) => screen < picture
    ? Rect.fromLTWH((1 - screen / picture) / 2, 0, screen / picture, 1)
    : Rect.fromLTWH(0, (1 - picture / screen) / 2, 1, picture / screen);

/// What to tell the user, or null if the person is framed well. Only the [shown] part of the
/// picture counts, so that what the user sees is what is judged.
String? framingProblem(
  CameraSetup? camera,
  Map<String, Landmark> landmarks, [
  Rect shown = const Rect.fromLTWH(0, 0, 1, 1),
]) {
  if (camera == null) return null;
  if (landmarks.isEmpty) return 'Nobody in view.\nStep into the picture.';
  final missing = <String>[];
  var highest = double.infinity;
  var highestName = '';
  for (final joint in camera.visible) {
    var inView = false;
    for (final side in const ['left', 'right']) {
      final point = landmarks['${side}_$joint'];
      if (point == null || point.confidence < 0.5) continue;
      if (!shown.contains(Offset(point.x, point.y))) continue;
      inView = true;
      final height = (point.y - shown.top) / shown.height;
      if (height < highest) {
        highest = height;
        highestName = joint;
      }
    }
    if (!inView) missing.add(joint);
  }
  if (missing.isNotEmpty) {
    return 'Move back.\nNot in view: ${missing.map((joint) => '${joint}s').join(', ')}.';
  }
  if (highest < camera.topMargin) {
    return 'Move the phone back or tilt it up.\nLeave more room above your ${highestName}s.';
  }
  return null;
}

/// Keeps a warning from flickering: a problem must last a moment to show, and so must its end.
class SteadyWarning {
  String? shown;
  String? _next;
  double _since = 0;

  String? add(double seconds, String? problem) {
    if (problem == shown) {
      _next = shown;
      return shown;
    }
    if ((problem == null) != (_next == null) || _next == shown) _since = seconds;
    _next = problem;
    if (seconds - _since >= (problem == null ? 0.5 : 1.0)) shown = problem;
    return shown;
  }
}
