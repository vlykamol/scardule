// Compiled into both the app and the widget extension.
import ActivityKit
import Foundation

/// Where the app leaves the numbers the widgets show.
let appGroup = "group.com.vlykamol.scardule"

@available(iOS 16.1, *)
struct LockActivityAttributes: ActivityAttributes {
  struct ContentState: Codable, Hashable {
    var unlockedUntil: Date
  }
}
