/// The pages behind the side menu.
library;

import 'dart:async';

import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'app_lock.dart';
import 'history.dart';
import 'menu.dart';
import 'settings.dart';
import 'streak.dart';

Route<void> pageRoute(BuildContext context, Widget page) => isApple(context)
    ? CupertinoPageRoute<void>(builder: (_) => SwipeBack(child: page))
    : MaterialPageRoute<void>(builder: (_) => page);

/// iOS's own back swipe starts only in a thin strip at the left edge. This also goes back
/// on a swipe to the right from anywhere, or inwards from the right edge.
class SwipeBack extends StatefulWidget {
  const SwipeBack({super.key, required this.child});

  final Widget child;

  @override
  State<SwipeBack> createState() => _SwipeBackState();
}

class _SwipeBackState extends State<SwipeBack> {
  double _from = 0, _moved = 0;

  @override
  Widget build(BuildContext context) => GestureDetector(
    behavior: HitTestBehavior.translucent,
    onHorizontalDragStart: (d) {
      _from = d.globalPosition.dx;
      _moved = 0;
    },
    onHorizontalDragUpdate: (d) => _moved += d.delta.dx,
    onHorizontalDragEnd: (_) {
      final fromRight = _from > MediaQuery.sizeOf(context).width - 48;
      if (_moved > 80 || (fromRight && _moved < -60)) Navigator.maybePop(context);
    },
    child: widget.child,
  );
}

String minutes(double seconds) =>
    '${seconds ~/ 60}:${(seconds % 60).floor().toString().padLeft(2, '0')}';

/// A saved workout in one line.
String summaryOf(WorkoutRecord r) => [
  holdExercises.contains(r.exercise) ? '${minutes(r.holdSeconds)} held' : '${r.reps} reps',
  if (r.doneRightPercent != null) '${r.doneRightPercent}% right',
  if (r.calories > 0) '${r.calories.toStringAsFixed(1)} kcal',
].join(' · ');

class HistoryPage extends StatefulWidget {
  const HistoryPage({super.key, required this.history});

  final History? history;

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  Future<void> _clear() async {
    final sure = await ask(context, 'Delete all saved workouts and totals?', yes: 'Delete', no: 'Keep');
    if (!sure) return;
    await widget.history?.clear();
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    final records = widget.history?.records ?? const <WorkoutRecord>[];
    return Scaffold(
      appBar: AppBar(
        title: const Text('History'),
        actions: [
          if (records.isNotEmpty) TextButton(onPressed: _clear, child: const Text('Clear')),
        ],
      ),
      body: records.isEmpty
          ? const Center(child: Text('No workouts saved yet'))
          : ListView.separated(
              itemCount: records.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (context, i) {
                final r = records[i];
                final d = r.when.toLocal();
                final time = '${d.hour}:${d.minute.toString().padLeft(2, '0')}';
                return ListTile(
                  title: Text(exerciseTitle(r.exercise)),
                  subtitle: Text('${MaterialLocalizations.of(context).formatMediumDate(d)}, $time'),
                  trailing: Text(summaryOf(r), style: const TextStyle(fontSize: 15)),
                );
              },
            ),
    );
  }
}

class SettingsPage extends StatefulWidget {
  const SettingsPage({
    super.key,
    required this.history,
    this.settings,
    required this.backCamera,
    required this.gpu,
    required this.details,
    required this.onBackCamera,
    required this.onGpu,
    required this.onDetails,
  });

  final History? history;
  final Settings? settings;
  final bool backCamera, gpu, details;
  final ValueChanged<bool> onBackCamera, onGpu, onDetails;

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late bool _back = widget.backCamera;
  late bool _gpu = widget.gpu;
  late bool _details = widget.details;
  late final _weight = TextEditingController(
    text: widget.history?.bodyWeightKg?.toStringAsFixed(0) ?? '',
  );

  @override
  void dispose() {
    final kg = double.tryParse(_weight.text);
    if (_weight.text.isEmpty) {
      widget.history?.bodyWeightKg = null;
    } else if (kg != null && kg >= 20 && kg <= 300) {
      widget.history?.bodyWeightKg = kg;
    }
    _weight.dispose();
    super.dispose();
  }

  Widget _switch(String label, bool value, ValueChanged<bool> change) => SwitchListTile.adaptive(
    title: Text(label),
    value: value,
    onChanged: (on) {
      setState(() => change(on));
    },
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Settings')),
    body: ListView(
      children: [
        _switch('Back camera', _back, (on) => widget.onBackCamera(_back = on)),
        if (widget.settings case final settings?)
          SwitchListTile.adaptive(
            title: const Text('Center Stage'),
            subtitle: const Text('The front camera follows you'),
            value: settings.centerStage,
            onChanged: (on) {
              setState(() => settings.centerStage = on);
              settings.save().ignore();
            },
          ),
        _switch('Use GPU', _gpu, (on) => widget.onGpu(_gpu = on)),
        _switch('Show details', _details, (on) => widget.onDetails(_details = on)),
        ListTile(
          title: const Text('Body weight (kg)'),
          subtitle: const Text('Used to estimate calories'),
          trailing: SizedBox(
            width: 80,
            child: TextField(
              controller: _weight,
              textAlign: TextAlign.end,
              keyboardType: TextInputType.number,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              decoration: const InputDecoration(hintText: 'Not set'),
            ),
          ),
        ),
        ListTile(
          title: const Text('Licences'),
          onTap: () => showLicensePage(context: context, applicationName: 'Scardule'),
        ),
      ],
    ),
  );
}

class AppLockPage extends StatefulWidget {
  const AppLockPage({super.key, required this.lock, required this.onChallenge});

  final AppLock lock;

  /// Starts the reps that unlock.
  final VoidCallback onChallenge;

  @override
  State<AppLockPage> createState() => _AppLockPageState();
}

class _AppLockPageState extends State<AppLockPage> {
  AppLock get _lock => widget.lock;

  /// Redraws the time left, once a second.
  late final Timer _clock = Timer.periodic(const Duration(seconds: 1), (_) {
    if (_lock.unlockedUntil != null && mounted) setState(() {});
  });

  @override
  void initState() {
    super.initState();
    _refresh(() => _lock.apply(DateTime.now()));
    _refresh(_lock.askToNotify);
    _clock; // starts it
  }

  @override
  void dispose() {
    _clock.cancel();
    super.dispose();
  }

  Future<void> _refresh(Future<void> Function() action) async {
    await action();
    if (mounted) setState(() {});
  }

  void _change(VoidCallback change) {
    setState(change);
    _lock.save();
  }

  Widget _choice<T>(String title, T value, Map<T, String> options, ValueChanged<T> change) =>
      ListTile(
        title: Text(title),
        trailing: DropdownButton<T>(
          value: options.containsKey(value) ? value : options.keys.first,
          underline: const SizedBox(),
          onChanged: (v) {
            if (v != null) _change(() => change(v));
          },
          items: [
            for (final MapEntry(:key, :value) in options.entries)
              DropdownMenuItem(value: key, child: Text(value)),
          ],
        ),
      );

  Widget _stepper(String title, int value, String shown, int max, ValueChanged<int> change) {
    Widget button(IconData icon, bool up) => IconButton(
      tooltip: '${up ? 'More' : 'Less'}: $title',
      onPressed: value == (up ? max : 1)
          ? null
          : () => _change(() => change(AppLock.step(value, up: up, max: max))),
      icon: Icon(icon),
    );
    return ListTile(
      title: Text(title),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          button(Icons.remove_circle_outline, false),
          SizedBox(
            width: 68,
            child: Text(
              shown,
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 17, fontFeatures: [FontFeature.tabularFigures()]),
            ),
          ),
          button(Icons.add_circle_outline, true),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final left = _lock.timeLeft(DateTime.now());
    return Scaffold(
      appBar: AppBar(title: const Text('App lock')),
      body: ListView(
        children: [
          const ListTile(
            leading: Icon(Icons.info_outline),
            title: Text('Set up once, in the Shortcuts app'),
            subtitle: Text(
              '1. Automation, then +, then App.\n'
              '2. Choose your apps, Is Opened, Run Immediately.\n'
              '3. New Blank Automation, add Check app lock.',
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: FilledButton.tonalIcon(
              onPressed: _lock.openShortcuts,
              icon: const Icon(Icons.open_in_new),
              label: const Text('Open Shortcuts'),
            ),
          ),
          if (_lock.canNotify == false)
            const ListTile(
              leading: Icon(Icons.notifications_off_outlined),
              title: Text('Notifications are off'),
              subtitle: Text('Allow them in Settings to be told when your time ends.'),
            ),
          _choice(
            'Exercise',
            _lock.exercise,
            {for (final name in exercises) name: exerciseTitle(name)},
            (v) => _lock.exercise = v,
          ),
          if (_lock.isHold)
            _stepper(
              'Hold to unlock',
              _lock.holdSeconds,
              '${_lock.holdSeconds} s',
              AppLock.maxHoldSeconds,
              (v) => _lock.holdSeconds = v,
            )
          else
            _stepper(
              'Reps to unlock',
              _lock.reps,
              '${_lock.reps}',
              AppLock.maxReps,
              (v) => _lock.reps = v,
            ),
          _stepper(
            'Unlocked for',
            _lock.minutes,
            '${_lock.minutes} min',
            AppLock.maxMinutes,
            (v) => _lock.minutes = v,
          ),
          if (left != null)
            ListTile(
              leading: const Icon(Icons.lock_open),
              title: const Text('Unlocked'),
              trailing: Text(
                left,
                style: const TextStyle(
                  fontSize: 28,
                  fontFeatures: [FontFeature.tabularFigures()],
                ),
              ),
            ),
          Padding(
            padding: const EdgeInsets.all(16),
            child: FilledButton(
              onPressed: () {
                Navigator.pop(context);
                widget.onChallenge();
              },
              child: Text('Do ${_lock.goal} to unlock', textAlign: TextAlign.center),
            ),
          ),
        ],
      ),
    );
  }
}

/// A month of days, the ones with a workout filled in.
class StreakPage extends StatefulWidget {
  const StreakPage({super.key, required this.history, this.today});

  final History? history;

  /// For tests.
  final DateTime? today;

  @override
  State<StreakPage> createState() => _StreakPageState();
}

class _StreakPageState extends State<StreakPage> {
  static const _flame = Color(0xFFFF9F0A);

  late final DateTime _today = dayOf(widget.today ?? DateTime.now());
  late DateTime _month = DateTime(_today.year, _today.month);

  void _turn(int months) => setState(() => _month = DateTime(_month.year, _month.month + months));

  @override
  Widget build(BuildContext context) {
    final words = MaterialLocalizations.of(context);
    final days = widget.history?.days ?? const <DateTime>{};
    final current = currentStreak(days, _today);
    final length = DateTime(_month.year, _month.month + 1, 0).day;
    // Blank cells before the 1st, in the week order of the phone's language.
    final lead = (_month.weekday % 7 - words.firstDayOfWeekIndex + 7) % 7;
    Widget figure(String value, String label) => Column(
      children: [
        Text(value, style: const TextStyle(fontSize: 44, fontWeight: FontWeight.bold)),
        Text(label, style: const TextStyle(color: Colors.white60)),
      ],
    );
    return Scaffold(
      appBar: AppBar(title: const Text('Streak')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Icon(Icons.local_fire_department, size: 72, color: current > 0 ? _flame : Colors.white24),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceEvenly,
            children: [
              figure('$current', 'day streak'),
              figure('${longestStreak(days)}', 'longest'),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            days.contains(_today)
                ? 'Done for today'
                : current > 0
                ? 'Work out today to keep it'
                : 'Work out today to start one',
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              IconButton(
                tooltip: 'Previous month',
                onPressed: () => _turn(-1),
                icon: const Icon(Icons.chevron_left),
              ),
              Expanded(
                child: Text(words.formatMonthYear(_month), textAlign: TextAlign.center),
              ),
              IconButton(
                tooltip: 'Next month',
                onPressed: _month.isBefore(DateTime(_today.year, _today.month))
                    ? () => _turn(1)
                    : null,
                icon: const Icon(Icons.chevron_right),
              ),
            ],
          ),
          GridView.count(
            crossAxisCount: 7,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            children: [
              for (var i = 0; i < 7; i++)
                Center(
                  child: Text(
                    words.narrowWeekdays[(words.firstDayOfWeekIndex + i) % 7],
                    style: const TextStyle(color: Colors.white54),
                  ),
                ),
              for (var i = 0; i < lead; i++) const SizedBox(),
              for (var d = 1; d <= length; d++)
                _day(DateTime(_month.year, _month.month, d), days),
            ],
          ),
        ],
      ),
    );
  }

  Widget _day(DateTime day, Set<DateTime> days) {
    final done = days.contains(day);
    return Semantics(
      label: done ? '${day.day}, worked out' : '${day.day}',
      excludeSemantics: true,
      child: Container(
        margin: const EdgeInsets.all(4),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: done ? _flame : null,
          border: day == _today ? Border.all(color: Colors.white, width: 2) : null,
        ),
        child: Text(
          '${day.day}',
          style: TextStyle(
            color: done
                ? Colors.black
                : day.isAfter(_today)
                ? Colors.white24
                : Colors.white,
            fontWeight: done ? FontWeight.bold : null,
          ),
        ),
      ),
    );
  }
}
