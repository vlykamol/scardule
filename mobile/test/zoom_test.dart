import 'package:camera/camera.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/zoom.dart';

CameraDescription camera(String name, CameraLensDirection direction, CameraLensType lens) =>
    CameraDescription(name: name, lensDirection: direction, sensorOrientation: 90, lensType: lens);

final phone = [
  camera('tele', CameraLensDirection.back, CameraLensType.telephoto),
  camera('wide', CameraLensDirection.back, CameraLensType.wide),
  camera('ultra', CameraLensDirection.back, CameraLensType.ultraWide),
  camera('front', CameraLensDirection.front, CameraLensType.wide),
];

void main() {
  test('only what the phone can do is offered', () {
    expect(zoomSteps(phone, front: false, maxZoom: 16), [0.5, 1, 2]);
    expect(zoomSteps(phone, front: true, maxZoom: 16), [1, 2]);
    expect(zoomSteps(phone.sublist(1, 2), front: false, maxZoom: 1), [1]);
  });

  test('each step opens the right lens', () {
    expect(cameraFor(phone, front: false, zoom: 0.5).name, 'ultra');
    expect(cameraFor(phone, front: false, zoom: 1).name, 'wide');
    expect(cameraFor(phone, front: false, zoom: 2).name, 'wide');
    expect(cameraFor(phone, front: true, zoom: 2).name, 'front');
  });

  test('a front ultra wide, as on the iPhone 17, gives the front its own 0.5', () {
    final both = [camera('front ultra', CameraLensDirection.front, CameraLensType.ultraWide), ...phone];
    expect(zoomSteps(both, front: true, maxZoom: 16), [0.5, 1, 2]);
    expect(cameraFor(both, front: true, zoom: 0.5).name, 'front ultra');
    expect(cameraFor(both, front: true, zoom: 1).name, 'front');
  });
}
