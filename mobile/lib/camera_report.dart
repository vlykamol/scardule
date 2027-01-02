/// Temporary: what the camera is doing, in a small text file on the phone, to find out why
/// the picture can be blank. Numbers only, no pictures. Remove once that is understood.
library;

import 'dart:io';

import 'package:camera/camera.dart';
import 'package:path_provider/path_provider.dart';

class CameraReport {
  /// The newest lines, so that a run with Center Stage and one without can be compared.
  final List<String> _lines = [];
  static const _keep = 80;
  DateTime _last = DateTime.fromMillisecondsSinceEpoch(0);
  int _frames = 0;
  String _camera = '';

  void opened(List<CameraDescription> cameras, CameraController camera, {required bool staged}) {
    _frames = 0;
    _camera = camera.description.name;
    final size = camera.value.previewSize;
    _add(
      'opened ${DateTime.now().toIso8601String()} ${camera.description.lensDirection.name} '
      '${camera.description.lensType.name} $_camera preview ${size?.width}x${size?.height} '
      'centerStage $staged',
    );
  }

  /// Notes every two seconds how bright a frame is, 0 for black and 255 for white, and how
  /// the camera has set itself. [state] asks the iPhone for the latter.
  void frame(CameraImage image, Future<String?> Function(String camera) state) {
    _frames++;
    final now = DateTime.now();
    if (now.difference(_last).inSeconds < 2) return;
    _last = now;
    final bytes = image.planes.first.bytes;
    var sum = 0, count = 0, least = 255, most = 0;
    for (var i = 1; i < bytes.length; i += 4004) {
      final value = bytes[i]; // green, in BGRA
      sum += value;
      count++;
      if (value < least) least = value;
      if (value > most) most = value;
    }
    final line =
        'frame $_frames ${image.width}x${image.height} brightness '
        '${count == 0 ? '-' : sum ~/ count} from $least to $most';
    state(_camera).then((text) => _add('$line | $text'), onError: (Object e) => _add('$line | $e'));
  }

  void _add(String line) {
    _lines.add(line);
    if (_lines.length > _keep) _lines.removeAt(0);
    final text = '${_lines.join('\n')}\n';
    getApplicationDocumentsDirectory()
        .then((folder) => File('${folder.path}/camera_report.txt').writeAsString(text))
        .then<void>((_) {}, onError: (Object _) {});
  }
}
