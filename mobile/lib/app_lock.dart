/// The app lock: chosen apps stay blocked until enough reps are done.
library;

import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

import 'menu.dart';

/// The iPhone side of the lock. See LockChannel in AppDelegate.swift.
const lockChannel = MethodChannel('scardule/lock');

class AppLock {
  AppLock._(this._file);

  final File _file;

  /// What the challenge asks for.
  String exercise = 'push-up';
  /// What unlocks: [reps] for a rep exercise, [holdSeconds] for a hold.
  int reps = 10;
  int holdSeconds = 30;
  int minutes = 15;
  DateTime? unlockedUntil;

  /// How many apps and categories are picked. Their names are never known.
  int chosen = 0;

  /// Why nothing is really being blocked, or null if it is.
  String? unavailable = 'Blocking is not set up yet.';

  static const maxReps = 100, maxHoldSeconds = 600, maxMinutes = 240;

  bool get isHold => holdExercises.contains(exercise);

  /// As shown: "10 push-ups" or "30 seconds of plank".
  String get goal => isHold
      ? '$holdSeconds seconds of ${exerciseTitle(exercise).toLowerCase()}'
      : '$reps ${exercise == 'crunch' ? (reps == 1 ? 'crunch' : 'crunches') : '$exercise${reps == 1 ? '' : 's'}'}';

  /// One press of plus or minus: single steps when small, larger ones further up.
  static int step(int value, {required bool up, required int max}) {
    final size = value + (up ? 0 : -1);
    final by = size < 15 ? 1 : (size < 60 ? 5 : 15);
    return (value + (up ? by : -by)).clamp(1, max);
  }

  static Future<AppLock> open([String? folder]) async {
    final dir = folder ?? (await getApplicationDocumentsDirectory()).path;
    final lock = AppLock._(File('$dir/app_lock.json'));
    try {
      final data = jsonDecode(await lock._file.readAsString()) as Map<String, dynamic>;
      if (exercises.contains(data['exercise'])) lock.exercise = data['exercise'] as String;
      lock.reps = (data['reps'] as int).clamp(1, maxReps);
      lock.holdSeconds = (data['holdSeconds'] as int? ?? 30).clamp(1, maxHoldSeconds);
      lock.minutes = (data['minutes'] as int).clamp(1, maxMinutes);
      lock.unlockedUntil = DateTime.tryParse(data['unlockedUntil'] as String? ?? '');
    } on Object {
      // No file yet, or a damaged one: the defaults stand.
    }
    return lock;
  }

  Future<void> save() => _file.writeAsString(
    jsonEncode({
      'exercise': exercise,
      'reps': reps,
      'holdSeconds': holdSeconds,
      'minutes': minutes,
      'unlockedUntil': unlockedUntil?.toIso8601String(),
      // For the Shortcuts action, in AppDelegate.swift.
      'unlockedUntilMs': unlockedUntil?.millisecondsSinceEpoch,
    }),
  );

  bool isUnlocked(DateTime now) => unlockedUntil != null && now.isBefore(unlockedUntil!);

  /// Whether the "time's up" alert is allowed, asking the first time. Null until known.
  bool? canNotify;

  Future<void> askToNotify() async {
    try {
      canNotify = await lockChannel.invokeMethod<bool>('askToNotify');
    } on MissingPluginException {
      canNotify = null;
    }
  }

  /// Opens Apple's Shortcuts app, where the automation is made. No app can make it.
  Future<void> openShortcuts() async {
    try {
      await lockChannel.invokeMethod<void>('openShortcuts');
    } on MissingPluginException {
      // No Shortcuts app here.
    }
  }

  /// True, once, if the Shortcuts action has opened the app for the challenge.
  Future<bool> takeChallenge() async {
    try {
      return await lockChannel.invokeMethod<bool>('takeChallenge') ?? false;
    } on MissingPluginException {
      return false;
    }
  }

  /// Unlocked time still to run, as 14:05 or 1:02:09, or null when locked.
  String? timeLeft(DateTime now) {
    if (!isUnlocked(now)) return null;
    final seconds = (unlockedUntil!.difference(now).inMilliseconds / 1000).ceil();
    String two(int n) => n.toString().padLeft(2, '0');
    final hours = seconds ~/ 3600;
    final minutes = seconds ~/ 60 % 60;
    return hours > 0
        ? '$hours:${two(minutes)}:${two(seconds % 60)}'
        : '$minutes:${two(seconds % 60)}';
  }

  /// Apple's app picker and real blocking. Off, as they need a paid developer account;
  /// build with --dart-define=SCREEN_TIME=true and the Swift flag SCREEN_TIME to have them.
  bool blocking = const bool.fromEnvironment('SCREEN_TIME');

  /// Asks for the Screen Time permission, then shows Apple's picker.
  Future<void> chooseApps() async {
    if (!blocking) return;
    await _call(() async {
      chosen = await lockChannel.invokeMethod<int>('choose') ?? 0;
    });
    await apply(DateTime.now());
  }

  /// Blocks or frees the chosen apps, as the time says.
  Future<void> apply(DateTime now) async {
    if (!blocking) return;
    await _call(() async {
      chosen = await lockChannel.invokeMethod<int>(isUnlocked(now) ? 'unlock' : 'lock') ?? 0;
    });
  }

  /// The challenge was done.
  Future<void> earn(DateTime now) async {
    unlockedUntil = now.add(Duration(minutes: minutes));
    await save();
    await _remind();
    await apply(now);
  }

  /// An alert for when the unlocked time ends.
  Future<void> _remind() async {
    try {
      await lockChannel.invokeMethod<void>('remind', {
        'seconds': minutes * 60,
        'body': 'Tap to do $goal.',
      });
    } on MissingPluginException {
      // No alerts on this phone.
    }
  }

  Future<void> _call(Future<void> Function() action) async {
    try {
      await action();
      unavailable = null;
    } on MissingPluginException {
      unavailable = 'This phone cannot block apps yet.';
    } on PlatformException catch (e) {
      unavailable = e.message ?? e.code;
    }
  }
}
