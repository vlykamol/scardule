/// The Live Activity and the widgets. See LiveChannel.swift and ios/ScarduleWidgets.
library;

import 'package:flutter/services.dart';

class Live {
  static const _channel = MethodChannel('scardule/live');

  /// Call whenever streak or unlock state changes. [week] is Monday to Sunday of the
  /// current week, true if worked out.
  static Future<void> update({
    required int streak,
    required List<bool> week,
    DateTime? unlockedUntil,
  }) async {
    try {
      await _channel.invokeMethod<void>('update', {
        'streak': streak,
        'week': week,
        'unlockedUntilMs': unlockedUntil?.millisecondsSinceEpoch,
      });
    } on MissingPluginException {
      // No widgets on this platform.
    } on PlatformException {
      // Nothing in the app depends on them.
    }
  }
}
