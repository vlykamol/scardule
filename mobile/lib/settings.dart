/// Choices that are kept between runs.
library;

import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

class Settings {
  Settings._(this._file);

  /// Seconds offered between Start and counting.
  static const countdowns = [3, 5, 10, 15, 20];

  static Future<Settings> open([String? folder]) async {
    final path = folder ?? (await getApplicationDocumentsDirectory()).path;
    final settings = Settings._(File('$path/settings.json'));
    try {
      final data = jsonDecode(await settings._file.readAsString()) as Map<String, dynamic>;
      if (countdowns.contains(data['countdown'])) settings.countdown = data['countdown'] as int;
      settings.centerStage = data['centerStage'] == true;
    } on Object {
      // No file yet, or a damaged one: the defaults stand.
    }
    return settings;
  }

  final File _file;
  int countdown = 5;

  /// Whether the front camera follows the person. Off unless asked for.
  bool centerStage = false;

  Future<void> save() => _file.writeAsString(jsonEncode({'countdown': countdown, 'centerStage': centerStage}));
}
