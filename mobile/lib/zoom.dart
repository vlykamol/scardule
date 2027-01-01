/// The zoom steps this phone can offer, and which lens gives each.
library;

import 'package:camera/camera.dart';

/// 0.5 needs the ultra wide lens, which only the back of some phones has. 2 is the main
/// lens zoomed in, offered if the camera can go that far.
List<double> zoomSteps(List<CameraDescription> cameras, {required bool front, double? maxZoom}) => [
  if (!front && cameras.any(_isUltraWide)) 0.5,
  1,
  if (maxZoom != null && maxZoom >= 2) 2,
];

bool _isUltraWide(CameraDescription c) =>
    c.lensDirection == CameraLensDirection.back && c.lensType == CameraLensType.ultraWide;

/// The camera to open for a zoom step.
CameraDescription cameraFor(
  List<CameraDescription> cameras, {
  required bool front,
  required double zoom,
}) {
  final direction = front ? CameraLensDirection.front : CameraLensDirection.back;
  final facing = cameras.where((c) => c.lensDirection == direction).toList();
  if (facing.isEmpty) return cameras.first;
  if (front) return facing.first;
  final lens = zoom < 1 ? CameraLensType.ultraWide : CameraLensType.wide;
  return facing.firstWhere((c) => c.lensType == lens, orElse: () => facing.first);
}
