/// The app, and the screen where the camera counts a workout.
library;

import 'dart:async';
import 'dart:io' show exit;

import 'package:camera/camera.dart';
import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:sensors_plus/sensors_plus.dart';

import 'counting/counting.dart';
import 'exercise_icons.dart';
import 'framing.dart';
import 'app_lock.dart';
import 'camera_report.dart';
import 'history.dart';
import 'home.dart';
import 'menu.dart';
import 'pages.dart';
import 'phone_pose.dart';
import 'pose_service.dart';
import 'routines.dart';
import 'session_log.dart';
import 'settings.dart';
import 'skeleton_painter.dart';
import 'speed_meter.dart';
import 'ui.dart';
import 'zoom.dart';

const _shadow = [Shadow(blurRadius: 12, color: Colors.black)];

/// Heavier, for large text over the picture with little tint behind it.
const _outline = [
  Shadow(blurRadius: 4, color: Colors.black),
  Shadow(blurRadius: 16, color: Colors.black),
];

void _quit() => exit(0);

/// The camera and model stop, and the screen may sleep, after this long with nobody in view.
const idleLimit = Duration(minutes: 3);

/// Frames a second asked of the camera. Counting needs 15; more only makes heat.
const cameraFps = 20;

/// Pictures a second given to the model before Start, enough for the framing check. This
/// keeps the phone cool while it is only being set up.
const setupFps = 5;

/// Stops the screen locking, or lets it lock again. See AppDelegate.swift.
const screenChannel = MethodChannel('scardule/screen');

void main() {
  LicenseRegistry.addLicense(
    () => Stream.value(const LicenseEntryWithLineBreaks(['Exercise icons'], iconLicense)),
  );
  runApp(const ScarduleApp());
}

class ScarduleApp extends StatelessWidget {
  const ScarduleApp({super.key, this.idleAfter = idleLimit, this.onExit = _quit});

  final Duration idleAfter;
  final VoidCallback onExit;

  @override
  Widget build(BuildContext context) => MaterialApp(
      title: 'Scardule',
      debugShowCheckedModeBanner: false,
      theme: ThemeData.dark(),
      home: HomeScreen(idleAfter: idleAfter, onExit: onExit),
    );
}

/// Opened for one exercise. The camera and model run only while this screen is up, and
/// not while it shows a result.
class WorkoutScreen extends StatefulWidget {
  const WorkoutScreen({
    super.key,
    required this.session,
    this.exercise = '',
    this.steps = const [],
    this.from = 0,
    this.onStepDone,
    this.challenge = false,
    this.idleAfter = idleLimit,
  });

  final Session session;
  final String exercise;

  /// A roadmap's exercises, done in order from [from]. Empty for a single exercise.
  final List<RoutineStep> steps;
  final int from;

  /// Told how many of the roadmap's steps are now finished.
  final ValueChanged<int>? onStepDone;

  /// This set unlocks the apps.
  final bool challenge;
  final Duration idleAfter;

  @override
  State<WorkoutScreen> createState() => _WorkoutScreenState();
}

class _WorkoutScreenState extends State<WorkoutScreen> with WidgetsBindingObserver {
  final _clock = Stopwatch()..start();
  late int _step = widget.from;
  RoutineStep? get _stepNow => _step < widget.steps.length ? widget.steps[_step] : null;
  String get _exercise => _stepNow?.exercise ?? widget.exercise;

  /// The running step has reached its target.
  bool _stepDone = false;

  /// What the countdown now running began at.
  int _countFrom = 1;
  ExerciseDefinition? _definition;
  ExerciseCounter? _counter;
  History? get _history => widget.session.history;
  AppLock? get _lock => widget.session.lock;
  double _lastFed = 0;

  /// The phone's own heat level: 0 normal, 1 warm, 2 hot, 3 critical.
  int _heat = 0;
  int _ticks = 0;

  /// The workout now set up or running is the one that unlocks.
  late bool _challenge = widget.challenge;

  /// Shown after a challenge is passed.
  String? _notice;
  final _phone = PhonePoseReader();
  StreamSubscription<AccelerometerEvent>? _sensor;
  DeviceOrientation? _captured;
  Timer? _ticker;

  /// When somebody was last in view, or the user last did something.
  double _lastActive = 0;

  /// Stopped to save the battery, until the user taps.
  bool _idle = false;
  CameraController? _camera;
  PoseService? _pose;
  SessionLog? _log;
  SpeedMeter _speed = SpeedMeter();
  final _report = CameraReport();

  /// Center Stage is on for the open camera.
  bool _staged = false;
  PoseUpdate? _last;
  String? _error;
  bool get _front => widget.session.front;
  bool get _gpu => widget.session.gpu;

  /// The zoom chosen, and the steps the open camera offers.
  double _zoom = 1;
  List<double> _zooms = const [];
  bool get _details => widget.session.details;

  /// What the last workout came to, as shown on the result card.
  WorkoutRecord? _result;

  /// Seconds left before counting starts, or null when no countdown is running.
  int? _countdown;
  Timer? _countdownTimer;
  bool _running = false;
  double _startedAt = 0;

  var _framing = SteadyWarning();
  Size _screen = const Size(390, 844);

  bool get _busy => _running || _countdown != null;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.session.busy = _isBusy;
    _sensor = accelerometerEventStream(samplingPeriod: SensorInterval.uiInterval).listen(
      (event) => _moved(event.x, event.y, event.z),
      onError: (Object e) => _fail('Motion sensor: $e'),
    );
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => _tick());
    _wake();
  }

  bool _isBusy() => _busy;

  /// The reps, or seconds of a hold, that end this set. Null if it runs until Stop.
  int? get _goal {
    final lock = _lock;
    // Not if the exercise was changed in the settings since this set began.
    if (_challenge && lock != null && lock.exercise == _exercise) {
      return lock.isHold ? lock.holdSeconds : lock.reps;
    }
    return _stepNow?.target;
  }

  /// Stops the set once its goal is counted, and unlocks or ticks off the step.
  void _checkGoal() {
    final counter = _counter;
    final goal = _goal;
    if (goal == null || counter == null) return;
    final done = switch (counter) {
      RepCounter() => counter.reps >= goal,
      HoldCounter() => counter.totalSeconds >= goal,
      _ => false,
    };
    if (!done) return;
    final step = _stepNow;
    if (step != null) _stepDone = true;
    _finish();
    if (step != null) {
      widget.onStepDone?.call(_step + 1);
      return;
    }
    final lock = _lock!;
    _challenge = false;
    _notice = 'Unlocked for ${lock.minutes} minutes.\nOpen your app again.';
    lock
        .earn(DateTime.now())
        .then((_) => widget.session.publish())
        .catchError((Object e) => _fail('$e'));
  }

  /// On to the roadmap's next exercise.
  void _next() {
    setState(() {
      _step++;
      _stepDone = false;
      _result = null;
      _definition = null;
      _counter = null;
      _framing = SteadyWarning();
    });
    _wake();
  }

  void _tick() {
    if (_idle) return;
    if (_seconds - _lastActive > widget.idleAfter.inMilliseconds / 1000) {
      _idle = true;
      _finish();
      _keepAwake(false);
      _run(_stop);
    } else if (_pose != null) {
      _speed.tick(_seconds);
      if (_ticks++ % 10 == 0) _checkHeat();
      setState(() {});
    }
  }

  int get _delay => widget.session.settings?.countdown ?? 5;

  void _setDelay(int seconds) {
    final settings = widget.session.settings;
    if (settings == null) return;
    setState(() => settings.countdown = seconds);
    settings.save().catchError((Object e) => _fail('Could not save: $e'));
  }

  void _startCountdown() {
    _lastActive = _seconds;
    _countdownTimer?.cancel();
    _countdownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      final left = _countdown! - 1;
      setState(() {
        _countdown = left > 0 ? left : null;
        if (left > 0) return;
        timer.cancel();
        _counter?.reset();
        _running = true;
        _startedAt = _seconds;
      });
      SystemSound.play(SystemSoundType.click);
    });
    setState(() {
      _result = null;
      _notice = null;
      _stepDone = false;
      _countFrom = _delay;
      _countdown = _delay;
    });
  }

  /// Ends the countdown or the workout.
  void _finish() {
    _countdownTimer?.cancel();
    // A hold still running is counted before the result is read.
    if (_running) _counter?.finish();
    final record = _running ? _record() : null;
    setState(() {
      if (record != null) _result = record;
      _running = false;
      _countdown = null;
    });
    if (record != null && (record.reps > 0 || record.missed > 0 || record.holdSeconds > 0)) {
      _history?.add(record).catchError((Object e) => _fail('Could not save: $e'));
    }
    // The result is read with the camera off.
    if (record != null) {
      _keepAwake(false);
      _run(_stop);
    }
  }

  /// What the workout now running has come to.
  WorkoutRecord? _record() {
    final counter = _counter;
    final definition = _definition;
    if (counter == null || definition == null) return null;
    final duration = _seconds - _startedAt;
    final held = counter is HoldCounter ? counter.totalSeconds : 0.0;
    final weight = _history?.bodyWeightKg;
    return WorkoutRecord(
      when: DateTime.now(),
      exercise: _exercise,
      reps: counter is RepCounter ? counter.reps : 0,
      missed: counter is RepCounter ? counter.missed : 0,
      holdSeconds: held,
      durationSeconds: duration,
      doneRightPercent: counter.doneRightPercent,
      calories: weight == null
          ? 0
          : calories(definition, counter is HoldCounter ? held : duration, weight),
    );
  }

  /// iOS slows itself down when hot; this also says so, and stops when it is critical.
  Future<void> _checkHeat() async {
    try {
      _heat = await screenChannel.invokeMethod<int>('heat') ?? 0;
    } on Object {
      return; // Only the iPhone app has the other end of this.
    }
    if (_heat >= 3 && mounted && !_idle) {
      _idle = true;
      _finish();
      _keepAwake(false);
      _run(_stop);
    }
  }

  /// Starts, or starts again after a pause.
  void _wake() {
    _idle = false;
    _lastActive = _seconds;
    _keepAwake(_result == null);
    _run(_start);
    if (mounted) setState(() {});
  }

  void _keepAwake(bool on) {
    // Only the iPhone app has the other end of this.
    screenChannel.invokeMethod<void>('keepAwake', on).catchError((Object _) {});
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    if (widget.session.busy == _isBusy) widget.session.busy = null;
    _sensor?.cancel();
    _ticker?.cancel();
    _countdownTimer?.cancel();
    _run(_stop);
    _keepAwake(false);
    SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused) {
      _finish();
      _run(_stop);
    }
    if (state == AppLifecycleState.resumed) _wake();
  }

  double get _seconds => _clock.elapsedMilliseconds / 1000;

  void _run(Future<void> Function() step) {
    final session = widget.session;
    session.queue = session.queue.then((_) => step()).catchError((Object e) => _fail('$e'));
  }

  void _fail(String message) {
    if (mounted) setState(() => _error = message);
  }

  Future<void> _start() async {
    try {
      await _open();
    } catch (_) {
      await _stop();
      rethrow;
    }
  }

  Future<void> _open() async {
    if (!mounted || _camera != null || _result != null) return;
    _error = null;
    if (_counter == null) await _load(_exercise);
    _speed = SpeedMeter();
    _log = await SessionLog.open();
    _pose = await PoseService.start(
      clock: _clock,
      gpu: _gpu,
      onUpdate: _update,
      onError: _fail,
    );

    final cameras = await availableCameras();
    // Not every side of every phone has an ultra wide lens.
    if (_zoom < 1 && !hasUltraWide(cameras, front: _front)) _zoom = 1;
    // Center Stage has the most room to follow in the widest front camera.
    final follow = _front && (widget.session.settings?.centerStage ?? false);
    if (follow) await _centerStage(null);
    final camera = CameraController(
      cameraFor(cameras, front: _front, zoom: follow ? 0.5 : _zoom),
      ResolutionPreset.medium, // 480p: enough for the model, and less to move around
      enableAudio: false,
      fps: cameraFps,
      imageFormatGroup: ImageFormatGroup.bgra8888,
    );
    try {
      await camera.initialize();
      final most = await camera.getMaxZoomLevel();
      _staged = follow && await _centerStage(camera.description.name);
      // It frames by itself, so no zoom is offered with it.
      _zooms = _staged ? const [] : zoomSteps(cameras, front: _front, maxZoom: most);
      if (!_staged && _zoom > 1) await camera.setZoomLevel(_zoom.clamp(1, most));
      _captured = null;
      await _orientCamera(camera);
      _report.opened(cameras, camera, staged: _staged);
      await camera.startImageStream((image) {
        _report.frame(image, (name) => screenChannel.invokeMethod<String>('cameraState', name));
        // No work for the model while the phone is the wrong way round.
        if (_phoneProblem != null) return;
        if (!_running) {
          if (_seconds - _lastFed < 1 / setupFps) return;
          _lastFed = _seconds;
        }
        _pose?.add(image);
      });
    } catch (_) {
      await camera.dispose();
      rethrow;
    }
    _lastActive = _seconds; // loading takes a while; time starts when the camera does
    // Kept even if the screen has gone, so that the stop which follows closes it.
    _camera = camera;
    if (mounted) setState(() {});
  }

  Future<bool> _centerStage(String? camera) async {
    try {
      return await screenChannel.invokeMethod<bool>('centerStage', camera) ?? false;
    } on Object {
      return false; // Only the iPhone app has the other end of this.
    }
  }

  Future<void> _load(String name) async {
    final definition = ExerciseDefinition.parse(
      await rootBundle.loadString('assets/exercises/$name.yaml'),
    );
    if (!mounted) return;
    setState(() {
      _definition = definition;
      _counter = ExerciseCounter(definition);
    });
  }

  /// Why counting is on hold, or null if the phone is standing as the exercise needs.
  String? get _phoneProblem =>
      phoneProblem(_phone.pose, _definition?.orientation ?? 'portrait');

  /// Keeps camera pictures upright: the person must not arrive lying on their side.
  Future<void> _orientCamera(CameraController camera) async {
    final landscape = _definition?.orientation == 'landscape';
    final wanted = !landscape
        ? DeviceOrientation.portraitUp
        : _phone.pose == PhonePose.landscapeRight
        ? DeviceOrientation.landscapeRight
        : DeviceOrientation.landscapeLeft;
    if (wanted == _captured) return;
    _captured = wanted;
    await camera.lockCaptureOrientation(wanted);
  }

  void _moved(double x, double y, double z) {
    final before = _phone.pose;
    final now = _phone.add(x, y, z);
    if (now == before || !mounted) return;
    if (_phoneProblem != null) {
      _speed.pause();
      _last = null;
    }
    setState(() {});
    // The screen follows the phone, so that the request to turn it reads the right way up.
    if (now != PhonePose.flat) {
      SystemChrome.setPreferredOrientations(
        now.isLandscape
            ? [DeviceOrientation.landscapeLeft, DeviceOrientation.landscapeRight]
            : [DeviceOrientation.portraitUp],
      );
    }
    _reorient();
  }

  void _reorient() {
    _run(() async {
      final camera = _camera;
      if (camera != null) await _orientCamera(camera);
    });
  }

  Future<void> _stop() async {
    final camera = _camera;
    final pose = _pose;
    _camera = null;
    _pose = null;
    _last = null;
    if (mounted) setState(() {});
    final log = _log;
    _log = null;
    for (final close in <Future<void> Function()>[
      () async {
        if (camera?.value.isStreamingImages ?? false) await camera!.stopImageStream();
      },
      () async {
        if (_staged) await _centerStage(null);
        _staged = false;
      },
      () async => camera?.dispose(),
      () async => pose?.close(),
      () async => log?.close(),
    ]) {
      try {
        await close();
      } catch (e) {
        _fail('$e');
      }
    }
  }

  void _restart(void Function() change) {
    _lastActive = _seconds;
    _run(() async {
      await _stop();
      change();
      await _start();
    });
  }

  /// Lets a test stand in for the camera and model.
  @visibleForTesting
  void seePose(PoseUpdate update) => _update(update);

  void _update(PoseUpdate update) {
    // Nothing is counted while the phone is the wrong way round.
    if (!mounted || _phoneProblem != null) return;
    // Only a workout keeps the camera on; standing in view does not.
    if (_running && update.frame.landmarks.isNotEmpty) _lastActive = _seconds;
    final shown = shownPart(_screen.aspectRatio, update.frame.aspectRatio);
    _framing.add(
      _seconds,
      framingProblem(_definition?.camera, update.frame.landmarks, shown),
    );
    if (_running) {
      _counter?.update(update.frame);
      _checkGoal();
      _log?.add(update.frame, {
        'e': _exercise,
        'cam': _front ? 'front' : 'back',
        'zoom': _zoom,
        'gpu': _gpu,
        'phone': _phone.pose?.name,
      });
    }
    _speed.add(_seconds, person: update.frame.landmarks.isNotEmpty);
    setState(() => _last = update);
  }

  /// Green when the person fits the picture, red when not, nothing while that is unknown.
  Color? get _frameColor {
    if (_pose == null || _last == null || _phoneProblem != null) return null;
    return _framing.shown == null ? green : red;
  }

  @override
  Widget build(BuildContext context) {
    final camera = _camera;
    final counter = _counter;
    final problem = _phoneProblem;
    final result = _result;
    _screen = MediaQuery.sizeOf(context);
    final wide = _screen.width > _screen.height;
    if (result != null) return Scaffold(backgroundColor: Colors.black, body: _done(result));
    return PopScope(
      // A set is ended with Stop, never by a stray swipe.
      canPop: !_busy,
      child: Scaffold(
        backgroundColor: Colors.black,
        body: Stack(
          fit: StackFit.expand,
          children: [
            if (camera != null && camera.value.isInitialized) _picture(camera),
            // Shading, so that text reads over any picture. It runs to the very edges.
            const IgnorePointer(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [Colors.black54, Colors.transparent, Colors.transparent, Colors.black54],
                    stops: [0, 0.18, 0.78, 1],
                  ),
                ),
              ),
            ),
            IgnorePointer(
              child: AnimatedContainer(
                key: const ValueKey('frame'),
                duration: const Duration(milliseconds: 250),
                decoration: BoxDecoration(
                  // Follows the rounded corners of the iPhone's screen.
                  borderRadius: BorderRadius.circular(52),
                  border: Border.all(color: _frameColor ?? Colors.transparent, width: 7),
                ),
              ),
            ),
            SafeArea(
              minimum: const EdgeInsets.all(16),
              child: counter == null
                  ? const Center(child: CircularProgressIndicator.adaptive())
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _header(),
                        Expanded(
                          child: wide
                              ? Row(
                                  children: [
                                    Expanded(child: _main(counter)),
                                    const SizedBox(width: 12),
                                    SizedBox(width: 260, child: _side(wide)),
                                  ],
                                )
                              : Column(
                                  crossAxisAlignment: CrossAxisAlignment.stretch,
                                  children: [
                                    Expanded(child: _main(counter)),
                                    _side(wide),
                                  ],
                                ),
                        ),
                      ],
                    ),
            ),
            if (problem != null && !_idle) _turnPrompt(problem),
            // The way out stays reachable above the request to turn the phone.
            if (problem != null && !_idle && !_busy)
              SafeArea(
                minimum: const EdgeInsets.all(16),
                child: Align(alignment: Alignment.topLeft, child: _back()),
              ),
            if (_idle) _pausedScreen(),
          ],
        ),
      ),
    );
  }

  Widget _back() => IconButton(
    tooltip: 'Back',
    onPressed: () => Navigator.maybePop(context),
    icon: const Icon(Icons.arrow_back_ios_new),
    style: IconButton.styleFrom(backgroundColor: Colors.black54, foregroundColor: Colors.white),
  );

  void _again() {
    setState(() {
      _result = null;
      _notice = null;
    });
    _counter?.reset();
    _wake();
  }

  /// What the set came to.
  Widget _done(WorkoutRecord r) {
    final now = DateTime.now();
    final left = _notice == null ? null : _lock?.timeLeft(now);
    final hold = holdExercises.contains(r.exercise);
    final next = _stepDone && _step + 1 < widget.steps.length ? widget.steps[_step + 1] : null;
    final complete = _stepDone && next == null;
    final today = _history?.on(now)[r.exercise];
    final ever = _history?.between(null, now)[r.exercise];
    return SafeArea(
      minimum: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            child: Center(
              child: FittedBox(
                fit: BoxFit.scaleDown,
                child: Column(
                  children: [
                    if (left != null)
                      Ring(
                        value: _lock!.unlockedUntil!.difference(now).inSeconds / (_lock!.minutes * 60),
                        size: 220,
                        fill: Colors.transparent,
                        child: Stat(left, 'left', size: 48),
                      )
                    else
                      const Icon(Icons.check_circle, size: 96, color: green),
                    const SizedBox(height: 16),
                    Text(
                      left != null
                          ? 'Apps unlocked'
                          : complete
                          ? 'Roadmap complete'
                          : '${exerciseTitle(r.exercise)} done',
                      style: const TextStyle(fontSize: 30, fontWeight: FontWeight.bold),
                    ),
                    if (today != null && ever != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 10),
                        child: Text(
                          hold
                              ? 'Today ${minutes(today.holdSeconds)}  ·  All time ${minutes(ever.holdSeconds)}'
                              : 'Today ${today.reps}  ·  All time ${ever.reps}',
                          style: const TextStyle(color: orange, fontSize: 22, fontWeight: FontWeight.w600),
                        ),
                      ),
                    if (_notice != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text(
                          _notice!,
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: faint, fontSize: 16),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ),
          StatRow([
            if (hold)
              Stat(minutes(r.holdSeconds), 'held', color: orange)
            else ...[
              Stat('${r.reps}', 'counted', color: green),
              Stat('${r.missed}', 'missed'),
            ],
            if (r.doneRightPercent != null) Stat('${r.doneRightPercent}%', 'right'),
            Stat(minutes(r.durationSeconds), 'time'),
            if (r.calories > 0) Stat(r.calories.toStringAsFixed(1), 'kcal'),
          ]),
          const SizedBox(height: 12),
          if (next != null)
            _button('Next: ${next.label}', _next, Colors.white)
          else
            _button('Done', () => Navigator.pop(context), Colors.white),
          TextButton(
            onPressed: next != null ? () => Navigator.pop(context) : _again,
            style: TextButton.styleFrom(foregroundColor: Colors.white),
            child: Text(next != null ? 'Stop here' : 'Again'),
          ),
        ],
      ),
    );
  }

  void _setZoom(double zoom) {
    if (zoom == _zoom) return;
    // 0.5 is another lens, so the camera is opened again; 1 and 2 share one.
    final sameLens = zoom >= 1 && _zoom >= 1;
    if (!sameLens) {
      _restart(() => _zoom = zoom);
      return;
    }
    _lastActive = _seconds;
    _run(() async {
      await _camera?.setZoomLevel(zoom);
      if (mounted) setState(() => _zoom = zoom);
    });
  }

  Widget _zoomPicker() => Row(
    mainAxisAlignment: MainAxisAlignment.center,
    children: [
      for (final step in _zooms)
        _choice(
          '${step == step.roundToDouble() ? step.toInt() : step}×',
          step == _zoom,
          () => _setZoom(step),
        ),
    ],
  );

  /// How long after Start before counting begins.
  Widget _delayPicker() => FittedBox(
    fit: BoxFit.scaleDown,
    child: Row(
      children: [
        const Icon(Icons.timer_outlined, size: 22, color: Colors.white70),
        const SizedBox(width: 6),
        for (final seconds in Settings.countdowns)
          _choice('${seconds}s', seconds == _delay, () => _setDelay(seconds)),
      ],
    ),
  );

  Widget _choice(String label, bool selected, VoidCallback onTap) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 3),
    child: Semantics(
      button: true,
      selected: selected,
      child: GestureDetector(
        onTap: onTap,
        child: Container(
          width: 44,
          height: 44,
          alignment: Alignment.center,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: selected ? Colors.white : Colors.black54,
          ),
          child: Text(
            label,
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w600,
              color: selected ? Colors.black : Colors.white,
            ),
          ),
        ),
      ),
    ),
  );

  /// The back button, and which exercise this is.
  Widget _header() {
    final camera = _definition?.camera;
    final view = switch (camera?.view) {
      'side' => 'Side view',
      'front' => 'Front view',
      _ => 'Any view',
    };
    return SizedBox(
      height: 52,
      child: Stack(
        alignment: Alignment.center,
        children: [
          if (!_busy) Align(alignment: Alignment.centerLeft, child: _back()),
          Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                _stepNow == null
                    ? exerciseTitle(_exercise)
                    : '${exerciseTitle(_exercise)}  ·  ${_step + 1} of ${widget.steps.length}',
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600, shadows: _shadow),
              ),
              Text(
                _running ? minutes(_seconds - _startedAt) : '$view · ${_definition?.orientation ?? ''}',
                style: const TextStyle(
                  fontSize: 13,
                  color: Colors.white70,
                  shadows: _shadow,
                  fontFeatures: figures,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  /// The camera picture filling the screen, with the body points on it.
  Widget _picture(CameraController camera) {
    final size = camera.value.previewSize ?? const Size(640, 480);
    final landscape = _captured != null && _captured != DeviceOrientation.portraitUp;
    return ClipRect(
      child: FittedBox(
        fit: BoxFit.cover,
        child: SizedBox(
          width: landscape ? size.longestSide : size.shortestSide,
          height: landscape ? size.shortestSide : size.longestSide,
          child: CameraPreview(
            camera,
            child: CustomPaint(painter: SkeletonPainter(_last?.frame.landmarks ?? const {})),
          ),
        ),
      ),
    );
  }

  /// The framing warning that is due, split into its short order and the rest.
  (String, String)? get _warning {
    final text = _framing.shown;
    if (_frameColor != red || text == null) return null;
    final [first, ...rest] = text.split('\n');
    return (first, rest.join(' '));
  }

  /// The middle: how to set up, the countdown, or the count.
  Widget _main(ExerciseCounter counter) {
    if (_running) return _score(counter);
    if (_countdown != null) return _counting();
    final hint = _definition?.camera?.hint ?? '';
    final step = _stepNow;
    final warning = _warning;
    return Column(
      children: [
        const SizedBox(height: 8),
        if (_challenge) _pill('Do ${_lock?.goal} to unlock', orange, 22),
        if (step != null) _pill('Goal: ${step.label}', orange, 22),
        Expanded(
          // The request to turn the phone covers this space by itself.
          child: _phoneProblem != null
              ? const SizedBox()
              : warning != null
              ? _billboard(warning.$1, warning.$2, red)
              : _frameColor == green
              ? _billboard('Ready', 'You fit the picture', green)
              : hint.isEmpty
              ? const SizedBox()
              : _billboard('', hint, Colors.white),
        ),
        const SizedBox(height: 8),
      ],
    );
  }

  /// A message that fills the space, to be read from across the room.
  Widget _billboard(String title, String detail, Color color) => LayoutBuilder(
    builder: (context, box) => Center(
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Container(
          width: box.maxWidth,
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: Colors.black.withValues(alpha: 0.28),
            borderRadius: BorderRadius.circular(28),
          ),
          child: Column(
            children: [
              if (title.isNotEmpty)
                Text(
                  title,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 56,
                    height: 1.1,
                    fontWeight: FontWeight.w800,
                    color: color,
                    shadows: _outline,
                  ),
                ),
              if (detail.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 10),
                  child: Text(
                    detail,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 30,
                      height: 1.2,
                      fontWeight: FontWeight.w600,
                      shadows: _outline,
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    ),
  );

  Widget _counting() {
    final warning = _warning;
    return Column(
      children: [
        Expanded(
          child: Center(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Ring(
                value: _countdown! / _countFrom,
                size: 260,
                color: orange,
                child: Text(
                  '$_countdown',
                  style: const TextStyle(fontSize: 130, fontWeight: FontWeight.w300, fontFeatures: figures),
                ),
              ),
            ),
          ),
        ),
        Expanded(
          child: warning != null
              ? _billboard(warning.$1, warning.$2, red)
              : _billboard('Get into place', '', Colors.white),
        ),
      ],
    );
  }

  /// Large enough to read from two or three metres. The ring fills towards the reps that
  /// unlock; for a hold it goes round once a minute.
  Widget _score(ExerciseCounter counter) {
    final goal = _goal;
    final (big, value) = switch (counter) {
      // Towards a goal it is all the holds together that count.
      HoldCounter() when goal != null => (
        minutes(counter.totalSeconds),
        counter.totalSeconds / goal,
      ),
      HoldCounter() => (minutes(counter.currentSeconds), counter.currentSeconds % 60 / 60),
      RepCounter() => (
        '${counter.reps}',
        goal != null ? counter.reps / goal : (counter.reps > 0 ? 1.0 : 0.0),
      ),
      _ => ('', 0.0),
    };
    final warning = _warning;
    return Column(
      children: [
        Expanded(
          child: Center(
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Ring(
                value: value,
                size: 280,
                width: 18,
                color: counter is HoldCounter ? orange : green,
                child: Column(
                  children: [
                    Text(
                      big,
                      style: const TextStyle(
                        fontSize: 120,
                        height: 1,
                        fontWeight: FontWeight.bold,
                        fontFeatures: figures,
                      ),
                    ),
                    if (goal != null)
                      Text(
                        counter is HoldCounter ? 'of ${minutes(goal.toDouble())}' : 'of $goal',
                        style: const TextStyle(fontSize: 26, color: faint),
                      ),
                  ],
                ),
              ),
            ),
          ),
        ),
        if (warning != null)
          _pill(warning.$1, red, 40)
        else if (counter.feedback.isNotEmpty)
          _pill(counter.feedback, orange, 36),
        const SizedBox(height: 10),
      ],
    );
  }

  /// The figures under the count.
  Widget _figures(ExerciseCounter counter) {
    final right = counter.doneRightPercent;
    return StatRow(color: Colors.black54, [
      if (counter is RepCounter) Stat('${counter.missed}', 'missed'),
      if (counter is HoldCounter) ...[
        Stat(minutes(counter.totalSeconds), 'total'),
        for (final side in counter.secondsBySide.entries) Stat(minutes(side.value), side.key),
      ],
      Stat(right == null ? '–' : '$right%', 'right'),
    ]);
  }

  Widget _pill(String text, Color color, double size) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 8),
    decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(28)),
    child: Text(
      text,
      textAlign: TextAlign.center,
      style: TextStyle(fontSize: size, color: color, fontWeight: FontWeight.w600),
    ),
  );

  /// The bottom, or the right side when wide: warnings and the one main button.
  Widget _side(bool wide) {
    final column = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_error != null) Center(child: _pill(_error!, Colors.orangeAccent, 14)),
        if (_heat >= 2)
          Center(child: _pill('Your phone is hot. Take a break.', Colors.orangeAccent, 22)),
        if (_running && _counter != null) _figures(_counter!),
        if (_details) _stats(),
        const SizedBox(height: 14),
        if (!_busy && _pose != null && _zooms.length > 1) _zoomPicker(),
        if (!_busy && widget.session.settings != null) ...[
          const SizedBox(height: 8),
          _delayPicker(),
        ],
        const SizedBox(height: 14),
        _mainButton(),
        const SizedBox(height: 8),
      ],
    );
    if (!wide) return column;
    return Align(
      alignment: Alignment.bottomCenter,
      // Scrolls rather than overflowing on a short screen.
      child: SingleChildScrollView(reverse: true, child: column),
    );
  }

  Widget _mainButton() => _busy
      ? _button('Stop', _finish, red)
      : _button('Start', _startCountdown, Colors.white);

  /// The one main button, as each platform draws it.
  Widget _button(String text, VoidCallback onPressed, Color background) {
    final foreground = background == red ? Colors.white : Colors.black;
    final label = Text(text, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w600));
    if (isApple(context)) {
      return CupertinoButton(
        onPressed: onPressed,
        color: background,
        foregroundColor: foreground,
        borderRadius: BorderRadius.circular(16),
        minimumSize: const Size.fromHeight(56),
        child: label,
      );
    }
    return FilledButton(
      onPressed: onPressed,
      style: FilledButton.styleFrom(
        backgroundColor: background,
        foregroundColor: foreground,
        minimumSize: const Size.fromHeight(56),
      ),
      child: label,
    );
  }

  Widget _pausedScreen() => GestureDetector(
    onTap: _wake,
    child: const ColoredBox(
      color: Colors.black,
      child: Center(
        child: Text(
          'Paused to save the battery.\nNo workout for a while.\n\nTap to resume.',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 20, color: Colors.white70),
        ),
      ),
    ),
  );

  /// Covers the middle, leaving the buttons free.
  Widget _turnPrompt(String problem) {
    final wide = _screen.width > _screen.height;
    return IgnorePointer(
      child: SafeArea(
        minimum: const EdgeInsets.all(16),
        child: Padding(
          padding: wide
              ? const EdgeInsets.only(top: 52, right: 272)
              : const EdgeInsets.only(top: 60, bottom: 190),
          child: _billboard(problem.replaceAll('\n', ' '), 'Counting is paused', Colors.white),
        ),
      ),
    );
  }

  Widget _stats() {
    final last = _last;
    final lowest = _speed.lowest;
    final minutes = _speed.elapsed ~/ 60;
    final seconds = (_speed.elapsed % 60).floor().toString().padLeft(2, '0');
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(16)),
      child: Text(
        [
          'state ${_counter?.stateName ?? '-'}',
          'poses/s  now ${_speed.now.toStringAsFixed(1)}  average ${_speed.average.toStringAsFixed(1)}'
              '  lowest 10 s ${lowest?.toStringAsFixed(1) ?? '-'}',
          'person seen ${_speed.seenPercent ?? '-'}%  running $minutes:$seconds'
              '  ${_gpu ? 'GPU' : 'CPU'}',
          'model ${last?.modelMs ?? '-'} ms  latency ${last?.latencyMs ?? '-'} ms'
              '  queue drops ${_pose?.droppedFrames ?? 0}',
          [
            for (final MapEntry(:key, :value) in (_counter?.values ?? {}).entries)
              '$key ${value?.toStringAsFixed(value.abs() < 5 ? 2 : 0) ?? '-'}',
          ].join('  '),
          'confidence ${last?.frame.confidence.toStringAsFixed(2) ?? '-'}'
              '  frame ${last == null ? '-' : '${last.width}x${last.height}'}'
              '  phone ${_phone.pose?.name ?? '-'}',
          if (last != null && !last.hasVisibility) 'WARNING: the model sent no visibility scores',
        ].join('\n'),
        style: const TextStyle(fontSize: 12),
      ),
    );
  }
}
