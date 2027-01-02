/// How much has been done: totals by day, week, month, year and all time.
library;

import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:material_ui/material_ui.dart';

import 'exercise_icons.dart';
import 'history.dart';
import 'menu.dart';
import 'pages.dart';
import 'streak.dart';
import 'ui.dart';

const _names = {
  Period.today: 'Today',
  Period.week: 'Week',
  Period.month: 'Month',
  Period.year: 'Year',
  Period.all: 'All time',
};

class ProgressPage extends StatefulWidget {
  const ProgressPage({super.key, required this.history, this.today});

  final History? history;

  /// For tests.
  final DateTime? today;

  @override
  State<ProgressPage> createState() => _ProgressPageState();
}

class _ProgressPageState extends State<ProgressPage> {
  Period _period = Period.today;

  DateTime get _today => dayOf(widget.today ?? DateTime.now());

  static Totals _sum(Map<String, Totals> all) => all.values.fold(Totals(), (sum, t) => sum..add(t));

  Widget _switcher() {
    void choose(Period? p) => setState(() => _period = p ?? _period);
    if (isApple(context)) {
      return CupertinoSlidingSegmentedControl<Period>(
        groupValue: _period,
        onValueChanged: choose,
        children: {
          for (final MapEntry(:key, :value) in _names.entries)
            key: FittedBox(fit: BoxFit.scaleDown, child: Text(value, style: const TextStyle(fontSize: 13))),
        },
      );
    }
    return Wrap(
      alignment: WrapAlignment.center,
      spacing: 6,
      children: [
        for (final MapEntry(:key, :value) in _names.entries)
          ChoiceChip(label: Text(value), selected: key == _period, onSelected: (_) => choose(key)),
      ],
    );
  }

  /// The chart's bars, oldest first: a name and the reps.
  List<(String, int)> _bars(History history) {
    final now = _today;
    final words = MaterialLocalizations.of(context);
    (String, int) bar(String name, DateTime from, DateTime to) =>
        (name, _sum(history.between(from, to)).reps);
    (String, int) day(DateTime d, String name) => bar(name, d, d);
    (String, int) month(int year, int m) =>
        bar('JFMAMJJASOND'[(m - 1) % 12], DateTime(year, m), DateTime(year, m + 1, 0));
    final first = history.days.fold(now, (a, b) => b.isBefore(a) ? b : a);
    final months = (now.year - first.year) * 12 + now.month - first.month + 1;
    return switch (_period) {
      Period.today || Period.week => [
        for (var i = 6; i >= 0; i--)
          day(
            DateTime(now.year, now.month, now.day - i),
            words.narrowWeekdays[DateTime(now.year, now.month, now.day - i).weekday % 7],
          ),
      ],
      Period.month => [
        for (var d = 1; d <= DateTime(now.year, now.month + 1, 0).day; d++)
          day(DateTime(now.year, now.month, d), '$d'),
      ],
      Period.year => [for (var m = 1; m <= 12; m++) month(now.year, m)],
      Period.all when months <= 12 => [
        for (var i = months - 1; i >= 0; i--) month(now.year, now.month - i),
      ],
      Period.all => [
        for (var y = first.year; y <= now.year; y++) bar('$y', DateTime(y), DateTime(y, 12, 31)),
      ],
    };
  }

  Widget _chart(List<(String, int)> bars) {
    final most = bars.fold(1, (a, b) => b.$2 > a ? b.$2 : a);
    const small = TextStyle(fontSize: 12, color: faint, fontFeatures: figures);
    // Too many bars for a name each: name the first, middle and last.
    final crowded = bars.length > 12;
    return Panel(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Reps over time · best ${bars.fold(0, (a, b) => b.$2 > a ? b.$2 : a)}', style: small),
          const SizedBox(height: 10),
          SizedBox(
            height: 110,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                for (final (name, reps) in bars)
                  Expanded(
                    child: Semantics(
                      label: '$name: $reps reps',
                      child: Container(
                        height: reps == 0 ? 3 : 8 + 102 * reps / most,
                        margin: EdgeInsets.symmetric(horizontal: crowded ? 1 : 4),
                        decoration: BoxDecoration(
                          color: reps == 0 ? Colors.white12 : green,
                          borderRadius: BorderRadius.circular(4),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 4),
          if (crowded)
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                for (final i in [0, bars.length ~/ 2, bars.length - 1]) Text(bars[i].$1, style: small),
              ],
            )
          else
            Row(
              children: [
                for (final (name, _) in bars)
                  Expanded(
                    child: FittedBox(fit: BoxFit.scaleDown, child: Text(name, style: small)),
                  ),
              ],
            ),
        ],
      ),
    );
  }

  Widget _card(String name, Totals t) {
    final hold = holdExercises.contains(name);
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Panel(
        child: Row(
          children: [
            ExerciseIcon(name, color: green),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(exerciseTitle(name), style: const TextStyle(fontSize: 18)),
                  Text('${t.sets} ${t.sets == 1 ? 'set' : 'sets'}', style: const TextStyle(color: faint)),
                ],
              ),
            ),
            SizedBox(
              width: 130,
              child: Stat(hold ? minutes(t.holdSeconds) : '${t.reps}', hold ? 'held' : 'reps', size: 34),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final history = widget.history;
    final days = history?.days ?? const <DateTime>{};
    final from = startOf(_period, _today);
    final done = history?.between(from, _today) ?? <String, Totals>{};
    final total = _sum(done);
    final everything = _sum(history?.between(null, _today) ?? {});
    final active = days.where((d) => !d.isAfter(_today) && (from == null || !d.isBefore(from))).length;
    return Scaffold(
      appBar: AppBar(title: const Text('Progress')),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          child: FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(
              'All time: ${everything.reps} reps · ${minutes(everything.holdSeconds)} held · '
              '${everything.sets} sets',
              style: const TextStyle(color: orange, fontWeight: FontWeight.bold, fontFeatures: figures),
            ),
          ),
        ),
      ),
      body: history == null || days.isEmpty
          ? const Center(
              child: Padding(
                padding: EdgeInsets.all(32),
                child: Text(
                  'Your first set starts the count.\nDo one today.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                ),
              ),
            )
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                _switcher(),
                const SizedBox(height: 16),
                Stat('${total.reps}', 'reps', color: green, size: 80),
                const SizedBox(height: 12),
                StatRow([
                  Stat(minutes(total.holdSeconds), 'held'),
                  Stat('${total.sets}', 'sets'),
                  Stat('$active', 'active days'),
                  if (total.calories > 0) Stat('${total.calories.round()}', 'kcal', color: orange),
                ]),
                const SizedBox(height: 10),
                _chart(_bars(history)),
                if (done.isEmpty)
                  const Padding(
                    padding: EdgeInsets.all(20),
                    child: Text('Nothing here yet. One set changes that.', textAlign: TextAlign.center),
                  ),
                for (final name in exercises)
                  if (done[name] case final totals?) _card(name, totals),
              ],
            ),
    );
  }
}
