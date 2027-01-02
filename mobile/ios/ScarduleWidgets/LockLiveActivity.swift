import ActivityKit
import SwiftUI
import WidgetKit

struct LockLiveActivity: Widget {
  var body: some WidgetConfiguration {
    ActivityConfiguration(for: LockActivityAttributes.self) { context in
      HStack(spacing: 12) {
        LockIcon(locked: context.isStale).font(.title2)
        VStack(alignment: .leading, spacing: 2) {
          Text(context.isStale ? "Apps locked" : "Apps unlocked")
            .font(.headline)
            .foregroundStyle(.white)
          Text(context.isStale ? "Time's up" : "Time left")
            .font(.caption)
            .foregroundStyle(.secondary)
        }
        Spacer()
        if !context.isStale {
          Countdown(until: context.state.unlockedUntil)
            .font(.system(size: 34, weight: .semibold, design: .rounded))
            .foregroundStyle(Color.unlocked)
            .multilineTextAlignment(.trailing)
            .frame(maxWidth: 130)
        }
      }
      .padding(16)
      .activityBackgroundTint(Color.card)
      .activitySystemActionForegroundColor(.white)
      .environment(\.colorScheme, .dark)
    } dynamicIsland: { context in
      DynamicIsland {
        DynamicIslandExpandedRegion(.leading) {
          LockIcon(locked: context.isStale).font(.title2)
        }
        DynamicIslandExpandedRegion(.center) {
          Text(context.isStale ? "Apps locked" : "Apps unlocked").font(.headline)
        }
        DynamicIslandExpandedRegion(.bottom) {
          if context.isStale {
            Text("Time's up").foregroundStyle(.secondary)
          } else {
            Countdown(until: context.state.unlockedUntil)
              .font(.system(size: 34, weight: .semibold, design: .rounded))
              .foregroundStyle(Color.unlocked)
              .multilineTextAlignment(.center)
          }
        }
      } compactLeading: {
        LockIcon(locked: context.isStale)
      } compactTrailing: {
        if !context.isStale {
          Countdown(until: context.state.unlockedUntil)
            .foregroundStyle(Color.unlocked)
            .multilineTextAlignment(.trailing)
            // Otherwise the timer takes the whole width of the island.
            .frame(maxWidth: 56)
        }
      } minimal: {
        LockIcon(locked: context.isStale)
      }
    }
  }
}

private struct LockIcon: View {
  let locked: Bool

  var body: some View {
    Image(systemName: locked ? "lock.fill" : "lock.open.fill")
      .foregroundStyle(locked ? Color.secondary : Color.unlocked)
  }
}
