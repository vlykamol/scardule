/// The first screen: streak, app lock and the exercises. No camera and no sensor here.
library;

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'app_lock.dart';
import 'exercise_icons.dart';
import 'history.dart';
import 'live.dart';
import 'main.dart';
import 'menu.dart';
import 'pages.dart';
import 'progress_page.dart';
import 'routine_pages.dart';
import 'routines.dart';
import 'settings.dart';
import 'streak.dart';
import 'ui.dart';

/// What the screens share while the app runs.
class Session {
  History? history;
  AppLock? lock;
  Routines? routines;
  Settings? settings;
  bool front = true, gpu = false, details = false;

  /// Set by a workout screen: whether it is counting down or counting.
  bool Function()? busy;

  /// Camera starts and stops run one after another, across screens too.
  Future<void> queue = Future.value();

  /// Tells the widgets and the Lock Screen what has changed.
  Future<void> publish() async {
    final now = DateTime.now();
    final days = history?.days ?? const <DateTime>{};
    final today = dayOf(now);
    await Live.update(
      streak: currentStreak(days, now),
      week: [
        for (var i = 1; i <= 7; i++)
          days.contains(DateTime(today.year, today.month, today.day - today.weekday + i)),
      ],
      unlockedUntil: lock?.isUnlocked(now) ?? false ? lock!.unlockedUntil : null,
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.idleAfter, required this.onExit});

  final Duration idleAfter;
  final VoidCallback onExit;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with WidgetsBindingObserver {
  final _session = Session();
  /// Redraws the unlocked time, once a second.
  Timer? _clock;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
    SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
    _clock = Timer.periodic(const Duration(seconds: 1), (_) {
      if (_session.lock?.unlockedUntil != null && (ModalRoute.of(context)?.isCurrent ?? false)) {
        setState(() {});
      }
    });
    _open();
    // The iPhone side says when a tap on its alert asks for the challenge.
    lockChannel.setMethodCallHandler((call) async {
      if (call.method == 'challenge') await _takeChallenge();
      if (call.method == 'routine') await _takeRoutine();
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _clock?.cancel();
    lockChannel.setMethodCallHandler(null);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state != AppLifecycleState.resumed) return;
    // The unlocked time may have run out while away.
    _session.lock?.apply(DateTime.now());
    _changed();
    _takeChallenge();
    _takeRoutine();
  }

  Future<void> _open() async {
    try {
      _session.history = await History.open();
    } catch (e) {
      // Without storage the app still counts; it just keeps no history.
      debugPrint('No history: $e');
    }
    try {
      final lock = await AppLock.open();
      _session.lock = lock;
      await lock.apply(DateTime.now());
    } catch (e) {
      debugPrint('No app lock: $e');
    }
    try {
      _session.settings = await Settings.open();
      _session.routines = await Routines.open();
    } catch (e) {
      debugPrint('No roadmaps: $e');
    }
    _changed();
    await _remindRoutines();
    await _takeChallenge();
    await _takeRoutine();
  }

  /// Hands the phone the roadmap alerts, asking to send them the first time.
  Future<void> _remindRoutines() async {
    final routines = _session.routines;
    if (routines == null) return;
    final reminders = routines.reminders;
    try {
      if (reminders.isNotEmpty) await lockChannel.invokeMethod<bool>('askToNotify');
      await lockChannel.invokeMethod<void>('schedule', reminders);
    } on MissingPluginException {
      // No alerts on this phone.
    } on PlatformException catch (e) {
      debugPrint('No roadmap alerts: $e');
    }
  }

  /// Starts the roadmap whose alert was tapped.
  Future<void> _takeRoutine() async {
    String? id;
    try {
      id = await lockChannel.invokeMethod<String>('takeRoutine');
    } on MissingPluginException {
      return;
    }
    if (id == null || !mounted || (_session.busy?.call() ?? false)) return;
    final routine = _session.routines?.all.where((r) => r.id == id).firstOrNull;
    if (routine != null) await _playFromTop(routine);
  }

  /// Leaves whatever page is open, then runs the roadmap.
  Future<void> _playFromTop(Routine routine) async {
    Navigator.popUntil(context, (route) => route.isFirst);
    await _play(routine);
  }

  /// Runs today's remaining exercises of a roadmap, or all of them again.
  Future<void> _play(Routine routine) async {
    final routines = _session.routines;
    if (routines == null || routine.steps.isEmpty) return;
    final day = DateTime.now();
    var from = routines.doneSteps(routine.id, day);
    if (from >= routine.steps.length) from = 0;
    await _visit(
      WorkoutScreen(
        session: _session,
        steps: routine.steps,
        from: from,
        idleAfter: widget.idleAfter,
        onStepDone: (done) => routines
            .markDone(routine.id, day, done)
            .catchError((Object e) => debugPrint('Could not save: $e')),
      ),
    );
  }

  void _changed() {
    if (!mounted) return;
    setState(() {});
    _session.publish();
  }

  /// Goes to the challenge if the Shortcuts action asked for it.
  Future<void> _takeChallenge() async {
    final lock = _session.lock;
    if (lock == null || !await lock.takeChallenge() || !mounted) return;
    if (_session.busy?.call() ?? false) return;
    // Back from History, Settings, another exercise or the menu.
    Navigator.popUntil(context, (route) => route.isFirst);
    _challenge();
  }

  void _challenge() {
    final lock = _session.lock;
    if (lock != null) _workout(lock.exercise, challenge: true);
  }

  Future<void> _workout(String exercise, {bool challenge = false}) async {
    await _visit(
      WorkoutScreen(
        session: _session,
        exercise: exercise,
        challenge: challenge,
        idleAfter: widget.idleAfter,
      ),
    );
  }

  Future<void> _visit(Widget page) async {
    await Navigator.push(context, pageRoute(context, page));
    _changed();
  }

  Future<void> _confirmExit() async {
    if (await ask(context, 'Exit Scardule?', yes: 'Exit', no: 'Stay')) widget.onExit();
  }

  @override
  Widget build(BuildContext context) {
    final lock = _session.lock;
    final days = _session.history?.days ?? const <DateTime>{};
    return Scaffold(
      backgroundColor: Colors.black,
      drawer: SideMenu(
        onProgress: _progress,
        onRoadmap: _roadmap,
        onLock: () {
          if (lock != null) _visit(AppLockPage(lock: lock, onChallenge: _challenge));
        },
        onStreak: () => _visit(StreakPage(history: _session.history)),
        onHistory: () => _visit(HistoryPage(history: _session.history)),
        onSettings: () => _visit(
          SettingsPage(
            history: _session.history,
            settings: _session.settings,
            backCamera: !_session.front,
            gpu: _session.gpu,
            details: _session.details,
            onBackCamera: (on) => _session.front = !on,
            onGpu: (on) => _session.gpu = on,
            onDetails: (on) => _session.details = on,
          ),
        ),
        onExit: _confirmExit,
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          children: [
            Row(
              children: [
                const Expanded(
                  child: Text('Scardule', style: TextStyle(fontSize: 34, fontWeight: FontWeight.bold)),
                ),
                Builder(
                  builder: (context) => IconButton(
                    tooltip: 'Menu',
                    onPressed: () => Scaffold.of(context).openDrawer(),
                    icon: const Icon(Icons.menu),
                    style: IconButton.styleFrom(
                      backgroundColor: cardColor,
                      foregroundColor: Colors.white,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            _streak(days),
            const SizedBox(height: 12),
            _totals(),
            const SizedBox(height: 12),
            _todayPlan(),
            if (lock != null) ...[const SizedBox(height: 12), _lockCard(lock)],
            const SizedBox(height: 20),
            for (var i = 0; i < exercises.length; i += 2) ...[
              Row(
                children: [
                  Expanded(child: _exercise(exercises[i])),
                  const SizedBox(width: 12),
                  Expanded(child: _exercise(exercises[i + 1])),
                ],
              ),
              const SizedBox(height: 12),
            ],
          ],
        ),
      ),
    );
  }

  Widget _streak(Set<DateTime> days) {
    final today = dayOf(DateTime.now());
    final current = currentStreak(days, today);
    return Panel(
      onTap: () => _visit(StreakPage(history: _session.history)),
      child: Column(
        children: [
          Row(
            children: [
              Icon(
                Icons.local_fire_department,
                size: 40,
                color: current > 0 ? orange : Colors.white24,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  '$current day streak',
                  style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              for (var i = 1; i <= 7; i++)
                _weekDay(DateTime(today.year, today.month, today.day - today.weekday + i), days),
            ],
          ),
        ],
      ),
    );
  }

  void _progress() => _visit(ProgressPage(history: _session.history));

  void _roadmap() {
    final routines = _session.routines;
    if (routines == null) return;
    _visit(
      RoutinesPage(
        routines: routines,
        onStart: _playFromTop,
        onChanged: _remindRoutines,
      ),
    );
  }

  /// Reps and time held today, this week and since the start.
  Widget _totals() {
    final now = DateTime.now();
    Stat figure(Period period, String label) {
      var reps = 0;
      var held = 0.0;
      final totals = _session.history?.between(startOf(period, now), now) ?? const <String, Totals>{};
      for (final total in totals.values) {
        reps += total.reps;
        held += total.holdSeconds;
      }
      return Stat('$reps', held > 0 ? '$label · ${minutes(held)} held' : label, color: green, size: 34);
    }

    return Semantics(
      button: true,
      child: GestureDetector(
        onTap: _progress,
        child: StatRow([
          figure(Period.today, 'reps today'),
          figure(Period.week, 'this week'),
          figure(Period.all, 'all time'),
        ]),
      ),
    );
  }

  /// Today's roadmaps, or the way to make one.
  Widget _todayPlan() {
    final now = DateTime.now();
    final due = _session.routines?.on(now) ?? const <Routine>[];
    Widget row(IconData icon, Color color, String title, String detail, VoidCallback onTap) => Panel(
      onTap: onTap,
      child: Row(
        children: [
          Icon(icon, size: 32, color: color),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                Text(detail, style: const TextStyle(color: faint)),
              ],
            ),
          ),
          const Icon(Icons.chevron_right, color: faint),
        ],
      ),
    );
    if (due.isEmpty) {
      return row(Icons.map_outlined, faint, 'Roadmap', 'Nothing planned for today', _roadmap);
    }
    return Column(
      children: [
        for (final routine in due)
          Padding(
            padding: EdgeInsets.only(bottom: routine == due.last ? 0 : 12),
            child: Builder(
              builder: (context) {
                final done = _session.routines!.doneSteps(routine.id, now);
                final all = routine.steps.length;
                final next = done < all ? 'next ${routine.steps[done].label}' : 'done for today';
                return row(
                  done >= all ? Icons.check_circle : Icons.play_circle_fill,
                  done >= all ? green : orange,
                  '${routine.name}  ·  ${routine.time}',
                  '$done of $all, $next',
                  () => _play(routine),
                );
              },
            ),
          ),
      ],
    );
  }

  Widget _weekDay(DateTime day, Set<DateTime> days) {
    final done = days.contains(day);
    return Container(
      width: 36,
      height: 36,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: done ? orange : Colors.white10,
        border: day == dayOf(DateTime.now()) ? Border.all(color: Colors.white, width: 2) : null,
      ),
      child: Text(
        'MTWTFSS'[day.weekday - 1],
        style: TextStyle(fontWeight: FontWeight.w600, color: done ? Colors.black : faint),
      ),
    );
  }

  Widget _lockCard(AppLock lock) {
    final now = DateTime.now();
    final left = lock.timeLeft(now);
    if (left == null) {
      return Panel(
        onTap: _challenge,
        child: Row(
          children: [
            const Icon(Icons.lock, size: 32, color: faint),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Apps locked', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                  Text(
                    'Do ${lock.goal} to unlock',
                    style: const TextStyle(color: faint),
                  ),
                ],
              ),
            ),
            const Icon(Icons.chevron_right, color: faint),
          ],
        ),
      );
    }
    return Panel(
      onTap: () => _visit(AppLockPage(lock: lock, onChallenge: _challenge)),
      child: Row(
        children: [
          Ring(
            value: lock.unlockedUntil!.difference(now).inSeconds / (lock.minutes * 60),
            size: 104,
            width: 9,
            fill: Colors.transparent,
            child: Text(
              left,
              style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold, fontFeatures: figures),
            ),
          ),
          const SizedBox(width: 18),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Apps unlocked', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w600)),
                Text('Next: ${lock.goal}.', style: const TextStyle(color: faint)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  /// An exercise's card, with what has been done of it today and since the start.
  Widget _exercise(String name) {
    final hold = holdExercises.contains(name);
    final color = hold ? orange : green;
    final now = DateTime.now();
    String count(Period period) {
      final total = _session.history?.between(startOf(period, now), now)[name];
      return hold ? minutes(total?.holdSeconds ?? 0) : '${total?.reps ?? 0}';
    }

    return Panel(
      onTap: () => _workout(name),
      child: Column(
        children: [
          ExerciseIcon(name, color: color, size: 64),
          const SizedBox(height: 10),
          Text(exerciseTitle(name), style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
          const SizedBox(height: 6),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              '${count(Period.today)} today',
              style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: color, fontFeatures: figures),
            ),
          ),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text('${count(Period.all)} all time', style: const TextStyle(color: faint)),
          ),
        ],
      ),
    );
  }
}
