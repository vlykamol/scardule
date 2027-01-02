/// The roadmaps and the page that makes or changes one.
library;

import 'dart:math';

import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:material_ui/material_ui.dart';

import 'app_lock.dart';
import 'exercise_icons.dart';
import 'menu.dart';
import 'pages.dart';
import 'routines.dart';
import 'ui.dart';

class RoutinesPage extends StatefulWidget {
  const RoutinesPage({
    super.key,
    required this.routines,
    required this.onStart,
    required this.onChanged,
  });

  final Routines routines;
  final void Function(Routine) onStart;

  /// Called after every save or delete, to set the reminders again.
  final Future<void> Function() onChanged;

  @override
  State<RoutinesPage> createState() => _RoutinesPageState();
}

class _RoutinesPageState extends State<RoutinesPage> {
  Future<void> _edit([Routine? routine]) async {
    await Navigator.push(
      context,
      pageRoute(context, _Editor(widget.routines, widget.onChanged, routine)),
    );
    if (mounted) setState(() {});
  }

  Widget _card(Routine routine, DateTime now) {
    final steps = routine.steps.length;
    final done = min(widget.routines.doneSteps(routine.id, now), steps);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Panel(
        onTap: () => _edit(routine),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(routine.name, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold)),
            Text(
              routine.days.isEmpty ? routine.when : '${routine.when} at ${routine.time}',
              style: const TextStyle(color: faint),
            ),
            const SizedBox(height: 8),
            for (final (i, step) in routine.steps.indexed) Text('${i + 1}. ${step.label}'),
            if (routine.days.contains(now.weekday))
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  'Today: done $done of $steps',
                  style: TextStyle(color: done == steps ? green : orange),
                ),
              ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: steps == 0 ? null : () => widget.onStart(routine),
              child: const Text('Start'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    // Rebuilds on coming back from a workout, so that today's progress is current.
    ModalRoute.isCurrentOf(context);
    final all = widget.routines.all;
    final full = widget.routines.isFull;
    final now = DateTime.now();
    return Scaffold(
      appBar: AppBar(
        title: const Text('Roadmap'),
        actions: [
          IconButton(
            tooltip: 'New roadmap',
            onPressed: full ? null : _edit,
            icon: const Icon(Icons.add),
          ),
        ],
      ),
      body: all.isEmpty
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(32),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Text(
                      'Line up exercises and choose the days to do them.',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 16),
                    FilledButton(onPressed: _edit, child: const Text('Create a roadmap')),
                  ],
                ),
              ),
            )
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                for (final routine in all) _card(routine, now),
                if (full)
                  const Text(
                    'You have ${Routines.maxRoutines} roadmaps, the most there can be. '
                    'Delete one to add another.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: faint),
                  ),
              ],
            ),
    );
  }
}

class _Editor extends StatefulWidget {
  const _Editor(this.routines, this.onChanged, this.routine);

  final Routines routines;
  final Future<void> Function() onChanged;

  /// Null for a new one.
  final Routine? routine;

  @override
  State<_Editor> createState() => _EditorState();
}

class _EditorState extends State<_Editor> {
  late final _name = TextEditingController(text: widget.routine?.name ?? _freeName());
  late final List<RoutineStep> _steps = [...?widget.routine?.steps];
  late final Set<int> _days = {...?widget.routine?.days};
  late int _minute = widget.routine?.minuteOfDay ?? 9 * 60;
  late bool _remind = widget.routine?.remind ?? true;
  bool _busy = false;

  String _freeName() {
    final taken = {for (final routine in widget.routines.all) routine.name};
    var n = 1;
    while (taken.contains('Roadmap $n')) {
      n++;
    }
    return 'Roadmap $n';
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Routine get _routine => Routine(
    id: widget.routine?.id ?? DateTime.now().microsecondsSinceEpoch.toString(),
    name: _name.text.trim(),
    steps: List.of(_steps),
    days: Set.of(_days),
    minuteOfDay: _minute,
    remind: _remind,
  );

  /// Saves or deletes, tells the app, then goes back.
  Future<void> _commit(Future<void> Function() change) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await change();
      await widget.onChanged();
      // Not if a swipe has already taken this page away.
      if (mounted && ModalRoute.of(context)!.isCurrent) Navigator.pop(context);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _delete() async {
    final sure = await ask(context, 'Delete this roadmap?', yes: 'Delete', no: 'Keep');
    if (sure && mounted) await _commit(() => widget.routines.remove(widget.routine!.id));
  }

  Future<void> _pickTime() async {
    final time = TimeOfDay(hour: _minute ~/ 60, minute: _minute % 60);
    void set(int hour, int minute) {
      if (mounted) setState(() => _minute = hour * 60 + minute);
    }

    if (!isApple(context)) {
      final picked = await showTimePicker(context: context, initialTime: time);
      if (picked != null) set(picked.hour, picked.minute);
      return;
    }
    await showCupertinoModalPopup<void>(
      context: context,
      builder: (context) => Container(
        height: 280,
        color: cardColor,
        child: SafeArea(
          top: false,
          child: Column(
            children: [
              Align(
                alignment: Alignment.centerRight,
                child: CupertinoButton(
                  onPressed: () => Navigator.pop(context),
                  child: const Text('Done'),
                ),
              ),
              Expanded(
                child: CupertinoDatePicker(
                  mode: CupertinoDatePickerMode.time,
                  use24hFormat: MediaQuery.alwaysUse24HourFormatOf(context),
                  initialDateTime: DateTime(2000, 1, 1, time.hour, time.minute),
                  onDateTimeChanged: (at) => set(at.hour, at.minute),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _addStep() async {
    Widget choice(BuildContext sheet, String name) => isApple(context)
        ? CupertinoActionSheetAction(
            onPressed: () => Navigator.pop(sheet, name),
            child: Text(exerciseTitle(name)),
          )
        : ListTile(
            leading: ExerciseIcon(name, color: green, size: 32),
            title: Text(exerciseTitle(name)),
            onTap: () => Navigator.pop(sheet, name),
          );
    final name = isApple(context)
        ? await showCupertinoModalPopup<String>(
            context: context,
            builder: (sheet) => CupertinoActionSheet(
              title: const Text('Add an exercise'),
              actions: [for (final name in exercises) choice(sheet, name)],
              cancelButton: CupertinoActionSheetAction(
                onPressed: () => Navigator.pop(sheet),
                child: const Text('Cancel'),
              ),
            ),
          )
        : await showModalBottomSheet<String>(
            context: context,
            builder: (sheet) => SafeArea(
              child: ListView(
                shrinkWrap: true,
                children: [for (final name in exercises) choice(sheet, name)],
              ),
            ),
          );
    if (name == null || !mounted) return;
    setState(() => _steps.add(RoutineStep(name, holdExercises.contains(name) ? 60 : 10)));
  }

  Widget _button(String tip, IconData icon, VoidCallback? onPressed) =>
      IconButton(tooltip: tip, onPressed: onPressed, icon: Icon(icon));

  Widget _step(int i) {
    final step = _steps[i];
    final name = exerciseTitle(step.exercise);
    VoidCallback? change(bool up) => step.target == (up ? Routine.maxTarget : 1)
        ? null
        : () => setState(
            () => _steps[i] = RoutineStep(
              step.exercise,
              AppLock.step(step.target, up: up, max: Routine.maxTarget),
            ),
          );
    VoidCallback? move(int to) => to < 0 || to >= _steps.length
        ? null
        : () => setState(() => _steps.insert(to, _steps.removeAt(i)));
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Panel(
        padding: 10,
        child: Column(
          children: [
            Row(
              children: [
                ExerciseIcon(step.exercise, color: green, size: 32),
                const SizedBox(width: 8),
                Expanded(child: Text('${i + 1}. $name', style: const TextStyle(fontSize: 17))),
                _button('Move up: $name', Icons.arrow_upward, move(i - 1)),
                _button('Move down: $name', Icons.arrow_downward, move(i + 1)),
                _button('Remove: $name', Icons.close, () => setState(() => _steps.removeAt(i))),
              ],
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                _button('Less: $name', Icons.remove_circle_outline, change(false)),
                SizedBox(
                  width: 110,
                  child: Text(
                    '${step.target} ${step.isHold ? 'seconds' : 'reps'}',
                    textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 17, fontFeatures: figures),
                  ),
                ),
                _button('More: $name', Icons.add_circle_outline, change(true)),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _day(int day) {
    final on = _days.contains(day);
    final name = Routine.dayNames[day - 1];
    return Expanded(
      child: Semantics(
        button: true,
        selected: on,
        child: GestureDetector(
          onTap: () => setState(() => on ? _days.remove(day) : _days.add(day)),
          child: Container(
            height: 44,
            margin: const EdgeInsets.symmetric(horizontal: 2),
            padding: const EdgeInsets.all(4),
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: on ? green : cardColor,
              borderRadius: BorderRadius.circular(12),
            ),
            child: FittedBox(
              child: Text(name, style: TextStyle(color: on ? Colors.black : Colors.white)),
            ),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final ready = !_busy && _name.text.trim().isNotEmpty && _steps.isNotEmpty;
    return Scaffold(
      appBar: AppBar(title: Text(widget.routine == null ? 'New roadmap' : 'Edit roadmap')),
      // Not a lazy list: the name field must stay alive when scrolled away.
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            TextField(
              controller: _name,
              maxLength: 40,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(labelText: 'Name', counterText: ''),
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: 16),
            Row(children: [for (var day = 1; day <= 7; day++) _day(day)]),
            ListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Time'),
              trailing: Text(_routine.time, style: const TextStyle(fontSize: 22)),
              onTap: _pickTime,
            ),
            SwitchListTile.adaptive(
              contentPadding: EdgeInsets.zero,
              title: const Text('Remind me'),
              subtitle: _days.isEmpty ? const Text('Choose a day to be reminded') : null,
              value: _remind,
              onChanged: (on) => setState(() => _remind = on),
            ),
            for (var i = 0; i < _steps.length; i++) _step(i),
            OutlinedButton.icon(
              onPressed: _steps.length < Routines.maxSteps ? _addStep : null,
              icon: const Icon(Icons.add),
              label: Text(
                _steps.length < Routines.maxSteps
                    ? 'Add exercise'
                    : '${Routines.maxSteps} exercises is the most',
              ),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: ready ? () => _commit(() => widget.routines.put(_routine)) : null,
              child: const Text('Save'),
            ),
            if (widget.routine != null)
              TextButton(
                onPressed: _busy ? null : _delete,
                child: const Text('Delete', style: TextStyle(color: red)),
              ),
          ],
        ),
      ),
    );
  }
}
