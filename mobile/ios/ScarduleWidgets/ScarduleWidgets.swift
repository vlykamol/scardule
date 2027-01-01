import SwiftUI
import WidgetKit

@main
struct ScarduleWidgets: WidgetBundle {
  var body: some Widget {
    StreakWidget()
    WeekStreakWidget()
    LockLiveActivity()
  }
}

extension Color {
  static let card = Color(red: 0x1c / 255, green: 0x1c / 255, blue: 0x1e / 255)
  static let unlocked = Color(red: 0x30 / 255, green: 0xd1 / 255, blue: 0x58 / 255)
  static let streak = Color(red: 0xff / 255, green: 0x9f / 255, blue: 0x0a / 255)
}

/// Time left, ticking by itself without the extension running.
struct Countdown: View {
  let until: Date

  var body: some View {
    // A range that ends before it starts would crash.
    Text(timerInterval: min(Date(), until)...until, countsDown: true)
      .monospacedDigit()
  }
}
