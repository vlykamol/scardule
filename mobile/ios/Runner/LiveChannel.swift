import ActivityKit
import Flutter
import Foundation
import WidgetKit

/// The iPhone side of lib/live.dart: leaves the numbers for the widgets and keeps the Live
/// Activity in step with the lock.
@MainActor
enum LiveChannel {
  private static var last: Task<Void, Never>?

  static func register(_ messenger: FlutterBinaryMessenger) {
    let channel = FlutterMethodChannel(name: "scardule/live", binaryMessenger: messenger)
    channel.setMethodCallHandler { call, result in
      guard call.method == "update", let arguments = call.arguments as? [String: Any],
        let streak = arguments["streak"] as? Int, let week = arguments["week"] as? [Bool]
      else {
        result(FlutterMethodNotImplemented)
        return
      }
      let until = (arguments["unlockedUntilMs"] as? NSNumber).map {
        Date(timeIntervalSince1970: $0.doubleValue / 1000)
      }
      save(streak: streak, week: week, until: until)
      if #available(iOS 16.2, *) {
        // One after another, so that two quick calls cannot start two activities.
        let previous = last
        last = Task {
          await previous?.value
          await show(until)
        }
      }
      result(nil)
    }
  }

  private static func save(streak: Int, week: [Bool], until: Date?) {
    guard let defaults = UserDefaults(suiteName: appGroup) else { return }
    defaults.set(streak, forKey: "streak")
    defaults.set(week, forKey: "week")
    defaults.set(Date(), forKey: "savedAt")
    defaults.set(until, forKey: "unlockedUntil")
    WidgetCenter.shared.reloadAllTimelines()
  }

  @available(iOS 16.2, *)
  private static func show(_ until: Date?) async {
    var running = false
    for activity in Activity<LockActivityAttributes>.activities {
      // Dates lose a little in the round trip, hence the margin.
      if let until, until > Date(), !running, activity.activityState == .active,
        abs(activity.content.state.unlockedUntil.timeIntervalSince(until)) < 1
      {
        running = true
      } else {
        await activity.end(nil, dismissalPolicy: .immediate)
      }
    }
    guard !running, let until, until > Date(),
      ActivityAuthorizationInfo().areActivitiesEnabled
    else { return }
    // Stale from the moment the time is up: the app may not be running to end it then.
    let content = ActivityContent(
      state: LockActivityAttributes.ContentState(unlockedUntil: until), staleDate: until)
    // Refused if the app is not in front; the next update tries again.
    _ = try? Activity.request(attributes: LockActivityAttributes(), content: content)
  }
}
