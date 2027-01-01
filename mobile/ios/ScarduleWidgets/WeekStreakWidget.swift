import SwiftUI
import WidgetKit

struct WeekStreakWidget: Widget {
  var body: some WidgetConfiguration {
    // The same saved numbers and moments of change as the Streak widget.
    StaticConfiguration(kind: "WeekStreak", provider: StreakProvider()) { entry in
      WeekStreakFamily(entry: entry)
    }
    .configurationDisplayName("Week streak")
    .description("Your streak and this week's workouts.")
    .supportedFamilies([.systemSmall, .systemMedium])
  }
}

private struct WeekStreakFamily: View {
  @Environment(\.widgetFamily) private var family
  let entry: StreakEntry

  var body: some View {
    WeekStreakView(entry: entry, small: family == .systemSmall)
      .containerBackground(for: .widget) { Color.card }
  }
}

struct WeekStreakView: View {
  let entry: StreakEntry
  let small: Bool

  private var today: Int { weekday(entry.date) }

  private var line: String {
    if entry.week[today] { return "Done for today" }
    if entry.streak > 0 {
      return small ? "Work out to keep it" : "Work out today to keep your streak"
    }
    return "Start a streak today"
  }

  var body: some View {
    VStack(spacing: small ? 10 : 12) {
      HStack(spacing: 8) {
        Image(systemName: "flame.fill")
          .font(.system(size: small ? 34 : 40))
          .foregroundStyle(entry.streak > 0 ? Color.streak : Color.gray)
        Text("\(entry.streak)")
          .font(.system(size: small ? 38 : 46, weight: .heavy, design: .rounded))
          .foregroundStyle(.white)
          .minimumScaleFactor(0.6)
          .lineLimit(1)
        if !small {
          Text("day streak")
            .font(.system(.headline, design: .rounded))
            .foregroundStyle(entry.streak > 0 ? Color.streak : Color.gray)
        }
        if !small { Spacer(minLength: 0) }
      }
      HStack(spacing: 0) {
        ForEach(0..<7, id: \.self) { day in
          VStack(spacing: 4) {
            Text(["M", "T", "W", "T", "F", "S", "S"][day])
              .font(.system(size: small ? 9 : 11, weight: .bold, design: .rounded))
              .foregroundStyle(day == today ? Color.streak : Color.gray)
            circle(day)
          }
          .frame(maxWidth: .infinity)
        }
      }
      Text(line)
        .font(.system(size: small ? 11 : 13, weight: .medium, design: .rounded))
        .foregroundStyle(entry.week[today] ? Color.streak : Color.white.opacity(0.75))
        .lineLimit(1)
        .minimumScaleFactor(0.8)
    }
  }

  private func circle(_ day: Int) -> some View {
    let size: CGFloat = small ? 15 : 28
    return ZStack {
      Circle().fill(entry.week[day] ? Color.streak : Color.white.opacity(day > today ? 0.06 : 0.14))
      if entry.week[day] {
        Image(systemName: "checkmark")
          .font(.system(size: size * 0.5, weight: .heavy))
          .foregroundStyle(Color.card)
      }
    }
    .frame(width: size, height: size)
    // Today's ring, drawn outside so that it shows on a filled circle too.
    .overlay {
      if day == today {
        Circle().stroke(Color.streak, lineWidth: small ? 1.5 : 2).padding(small ? -2.5 : -3.5)
      }
    }
    .padding(small ? 2.5 : 3.5)
  }
}
