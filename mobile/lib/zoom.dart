/// The zoom steps this phone can offer, and which lens gives each.
library;

import 'package:camera/camera.dart';

/// 0.5 needs an ultra wide lens: on the back of many phones, and on the front of a few, such
/// as the iPhone 17, where it lets the phone stand lower or nearer. 2 is the main
/// lens zoomed in, offered if the camera can go that far.
List<double> zoomSteps(List<CameraDescription> cameras, {required bool front, double? maxZoom}) => [
  if (hasUltraWide(cameras, front: front)) 0.5,
  1,
  if (maxZoom != null && maxZoom >= 2) 2,
];

bool hasUltraWide(List<CameraDescription> cameras, {required bool front}) => cameras.any(
  (c) =>
      c.lensDirection == (front ? CameraLensDirection.front : CameraLensDirection.back) &&
      c.lensType == CameraLensType.ultraWide,
);

/// The camera to open for a zoom step.
CameraDescription cameraFor(
  List<CameraDescription> cameras, {
  required bool front,
  required double zoom,
}) {
  final direction = front ? CameraLensDirection.front : CameraLensDirection.back;
  final facing = cameras.where((c) => c.lensDirection == direction).toList();
  if (facing.isEmpty) return cameras.first;
  // A front camera's usual lens is not always told apart, so it is taken as it comes.
  if (front && zoom >= 1) {
    return facing.firstWhere((c) => c.lensType != CameraLensType.ultraWide, orElse: () => facing.first);
  }
  final lens = zoom < 1 ? CameraLensType.ultraWide : CameraLensType.wide;
  return facing.firstWhere((c) => c.lensType == lens, orElse: () => facing.first);
}
