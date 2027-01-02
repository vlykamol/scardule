/// Runs the MediaPipe pose model on camera frames and turns results into [PoseFrame]s.
library;

import 'dart:async';
import 'dart:typed_data';

import 'package:camera/camera.dart';
import 'package:flutter/services.dart' show rootBundle;
import 'package:mediapipe_vision/mediapipe_vision.dart' as mp;

import 'counting/counting.dart';

/// The same file that was checked against the desktop model. See tool/get_model.sh.
const modelAsset = 'assets/models/pose_landmarker_full.task';

class PoseUpdate {
  PoseUpdate(
    this.frame, {
    required this.width,
    required this.height,
    required this.latencyMs,
    required this.modelMs,
    required this.hasVisibility,
  });

  final PoseFrame frame;

  /// Size of the picture the model was given.
  final int width;
  final int height;

  /// From the camera handing over the frame until its result arrived, waiting included.
  final int latencyMs;

  /// From the model starting on the frame: converting it and finding the pose.
  final int modelMs;

  /// False if the model left out the visibility scores the rules depend on.
  final bool hasVisibility;
}

class PoseService {
  PoseService._(this._task, this._clock, this.gpu, this._onUpdate, this._onError) {
    _results = _task.results.listen(_handle, onError: _fail);
  }

  /// [clock] must keep running for as long as the service does.
  static Future<PoseService> start({
    required Stopwatch clock,
    required bool gpu,
    required void Function(PoseUpdate) onUpdate,
    required void Function(String) onError,
  }) async {
    final data = await rootBundle.load(modelAsset);
    final task = await mp.PoseLandmarker.create(
      mp.PoseLandmarkerOptions(
        modelBytes: data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes),
        runningMode: mp.RunningMode.liveStream,
        delegate: gpu ? mp.Delegate.gpu : mp.Delegate.cpu,
      ),
    );
    return PoseService._(task, clock, gpu, onUpdate, onError);
  }

  final mp.PoseLandmarker _task;
  final Stopwatch _clock;
  final bool gpu;
  final void Function(PoseUpdate) _onUpdate;
  final void Function(String) _onError;
  late final StreamSubscription<mp.PoseLandmarkerResult> _results;

  /// Size and start time by timestamp, for frames the model has not answered yet.
  final Map<int, ({int width, int height, int started})> _pending = {};
  int _lastTimestamp = -1;
  bool _closed = false;

  /// A failed model never recovers, so it is reported once and fed no more.
  bool _failed = false;

  int get droppedFrames => _task.droppedFrames;

  void _fail(Object error) {
    if (_failed) return;
    _failed = true;
    _onError('Pose model stopped: $error. Switch CPU/GPU or camera to restart it.');
  }

  /// Takes one BGRA camera frame. iOS delivers them upright, so no rotation is passed.
  void add(CameraImage image) {
    if (_closed || _failed) return;
    final now = _clock.elapsedMilliseconds;
    final timestamp = now > _lastTimestamp ? now : _lastTimestamp + 1;
    _lastTimestamp = timestamp;
    try {
      // Deferred, so a frame that gets dropped for a newer one is never copied.
      _task.detectAsync(
        mp.VisionImage.deferred(() {
          _pending[timestamp] = (
            width: image.width,
            height: image.height,
            started: _clock.elapsedMilliseconds,
          );
          return _toVisionImage(image);
        }),
        timestampMilliseconds: timestamp,
      );
    } catch (e) {
      _fail(e);
    }
  }

  static mp.VisionImage _toVisionImage(CameraImage image) {
    final plane = image.planes.first;
    final size = plane.bytesPerRow * image.height;
    return mp.VisionImage.fromPixels(
      pixels: plane.bytes.length == size ? plane.bytes : Uint8List.sublistView(plane.bytes, 0, size),
      width: image.width,
      height: image.height,
      format: mp.VisionPixelFormat.bgra,
      bytesPerRow: plane.bytesPerRow,
    );
  }

  void _handle(mp.PoseLandmarkerResult result) {
    final timestamp = result.timestampMilliseconds;
    if (timestamp == null) return;
    final sent = _pending[timestamp];
    _pending.removeWhere((key, _) => key <= timestamp);
    if (sent == null) return;

    final image = <String, Landmark>{};
    final world = <String, Landmark>{};
    var hasVisibility = true;
    if (result.poseLandmarks.isNotEmpty && result.poseWorldLandmarks.isNotEmpty) {
      final points = result.poseLandmarks.first;
      final worldPoints = result.poseWorldLandmarks.first;
      hasVisibility = points.any((p) => p.visibility != null);
      mediapipeJoints.forEach((index, name) {
        final p = points[index];
        final w = worldPoints[index];
        image[name] = Landmark(p.x, p.y, p.z, _unit(p.visibility));
        world[name] = Landmark(w.x, w.y, w.z, _unit(w.visibility ?? p.visibility));
      });
    }
    _onUpdate(
      PoseUpdate(
        PoseFrame(
          seconds: timestamp / 1000,
          landmarks: image,
          worldLandmarks: world,
          confidence: poseConfidence(image),
          aspectRatio: sent.width / sent.height,
        ),
        width: sent.width,
        height: sent.height,
        latencyMs: _clock.elapsedMilliseconds - timestamp,
        modelMs: _clock.elapsedMilliseconds - sent.started,
        hasVisibility: hasVisibility,
      ),
    );
  }

  static double _unit(double? value) => (value ?? 0).clamp(0.0, 1.0);

  Future<void> close() async {
    _closed = true;
    await _results.cancel();
    await _task.dispose();
  }
}
