/// Days in a row with a workout, as the calendar shows them.
library;

/// A day without its time.
DateTime dayOf(DateTime when) {
  final local = when.toLocal();
  return DateTime(local.year, local.month, local.day);
}

Set<DateTime> workoutDays(Iterable<DateTime> workouts) => workouts.map(dayOf).toSet();

// Not a subtraction of 24 hours, which goes wrong when the clocks change.
DateTime _before(DateTime day) => DateTime(day.year, day.month, day.day - 1);

/// The run that is still alive: it ends today, or yesterday with today still to do.
int currentStreak(Set<DateTime> days, DateTime now) {
  var day = dayOf(now);
  if (!days.contains(day)) day = _before(day);
  var count = 0;
  while (days.contains(day)) {
    count++;
    day = _before(day);
  }
  return count;
}

int longestStreak(Set<DateTime> days) {
  var longest = 0;
  for (final day in days) {
    // Count only from the last day of each run.
    if (days.contains(DateTime(day.year, day.month, day.day + 1))) continue;
    var length = 0;
    for (var d = day; days.contains(d); d = _before(d)) {
      length++;
    }
    if (length > longest) longest = length;
  }
  return longest;
}
