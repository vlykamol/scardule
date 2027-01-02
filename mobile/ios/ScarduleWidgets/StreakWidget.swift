import SwiftUI
import WidgetKit

struct StreakEntry: TimelineEntry {
  let date: Date
  let streak: Int
  /// Monday to Sunday of the week of `date`.
  let week: [Bool]
  /// Set only while still unlocked.
  let unlockedUntil: Date?
}

/// What the app last saved, read as of a given moment. The app may not have been opened since,
/// so a run can have ended and a new week can have begun.
struct Saved {
  var streak = 0
  var week = [Bool](repeating: false, count: 7)
  var savedAt = Date.distantPast
  var unlockedUntil: Date?

  static func load() -> Saved {
    var saved = Saved()
    guard let defaults = UserDefaults(suiteName: appGroup),
      let savedAt = defaults.object(forKey: "savedAt") as? Date
    else { return saved }
    saved.savedAt = savedAt
    saved.streak = defaults.integer(forKey: "streak")
    if let week = defaults.array(forKey: "week") as? [Bool], week.count == 7 {
      saved.week = week
    }
    saved.unlockedUntil = defaults.object(forKey: "unlockedUntil") as? Date
    return saved
  }

  func entry(at date: Date) -> StreakEntry {
    // Weeks from Monday, in this time zone.
    let calendar = Calendar(identifier: .iso8601)
    let savedDay = calendar.startOfDay(for: savedAt)
    let today = calendar.startOfDay(for: date)
    let days = calendar.dateComponents([.day], from: savedDay, to: today).day ?? 0
    // A run lasts through the day after its last workout.
    let grace = week[weekday(savedAt)] ? 1 : 0
    let sameWeek = calendar.isDate(savedAt, equalTo: date, toGranularity: .weekOfYear)
    return StreakEntry(
      date: date,
      streak: days <= grace ? streak : 0,
      week: sameWeek ? week : [Bool](repeating: false, count: 7),
      unlockedUntil: unlockedUntil.flatMap { $0 > date ? $0 : nil })
  }
}

/// 0 for Monday.
func weekday(_ date: Date) -> Int {
  (Calendar(identifier: .iso8601).component(.weekday, from: date) + 5) % 7
}

struct StreakProvider: TimelineProvider {
  func placeholder(in context: Context) -> StreakEntry {
    Saved().entry(at: Date())
  }

  func getSnapshot(in context: Context, completion: @escaping (StreakEntry) -> Void) {
    completion(Saved.load().entry(at: Date()))
  }

  func getTimeline(in context: Context, completion: @escaping (Timeline<StreakEntry>) -> Void) {
    let saved = Saved.load()
    let now = Date()
    let calendar = Calendar(identifier: .iso8601)
    var dates = [now]
    // The moments the picture changes: the lock closes, and the next two midnights.
    if let until = saved.unlockedUntil, until > now { dates.append(until) }
    for days in 1...2 {
      if let day = calendar.date(byAdding: .day, value: days, to: now) {
        dates.append(calendar.startOfDay(for: day))
      }
    }
    completion(Timeline(entries: dates.sorted().map { saved.entry(at: $0) }, policy: .atEnd))
  }
}

struct StreakWidget: Widget {
  var body: some WidgetConfiguration {
    StaticConfiguration(kind: "streak", provider: StreakProvider()) { entry in
      StreakView(entry: entry)
    }
    .configurationDisplayName("Streak")
    .description("Your streak and the unlocked time left.")
    .supportedFamilies([.systemSmall, .accessoryCircular, .accessoryRectangular])
  }
}

struct StreakView: View {
  @Environment(\.widgetFamily) private var family
  let entry: StreakEntry

  var body: some View {
    switch family {
    case .accessoryCircular:
      circular.containerBackground(for: .widget) { Color.clear }
    case .accessoryRectangular:
      rectangular.containerBackground(for: .widget) { Color.clear }
    default:
      small.containerBackground(for: .widget) { Color.card }
    }
  }

  private var small: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack(alignment: .firstTextBaseline, spacing: 4) {
        Image(systemName: "flame.fill").foregroundStyle(Color.streak)
        Text("\(entry.streak)")
          .font(.system(size: 34, weight: .bold, design: .rounded))
          .foregroundStyle(.white)
        Text(entry.streak == 1 ? "day" : "days")
          .font(.caption)
          .foregroundStyle(.gray)
      }
      HStack(spacing: 0) {
        ForEach(0..<7, id: \.self) { day in
          VStack(spacing: 3) {
            Text(["M", "T", "W", "T", "F", "S", "S"][day])
              .font(.system(size: 9, weight: .medium))
              .foregroundStyle(day == weekday(entry.date) ? .white : .gray)
            Circle()
              .fill(entry.week[day] ? Color.streak : Color.white.opacity(0.15))
              .frame(width: 11, height: 11)
          }
          .frame(maxWidth: .infinity)
        }
      }
      Spacer(minLength: 0)
      HStack(spacing: 6) {
        Image(systemName: entry.unlockedUntil == nil ? "lock.fill" : "lock.open.fill")
        if let until = entry.unlockedUntil {
          Countdown(until: until).font(.system(.headline, design: .rounded))
        } else {
          Text("Locked").font(.subheadline)
        }
        Spacer(minLength: 0)
      }
      .foregroundStyle(entry.unlockedUntil == nil ? Color.gray : Color.unlocked)
      .padding(8)
      .background(Color.white.opacity(0.08), in: RoundedRectangle(cornerRadius: 10))
    }
  }

  private var circular: some View {
    ZStack {
      AccessoryWidgetBackground()
      VStack(spacing: 0) {
        if let until = entry.unlockedUntil {
          Image(systemName: "lock.open.fill").font(.caption)
          Countdown(until: until)
            .font(.system(size: 13, weight: .semibold, design: .rounded))
            .minimumScaleFactor(0.6)
            .multilineTextAlignment(.center)
            .padding(.horizontal, 3)
        } else {
          Image(systemName: "flame.fill").font(.caption)
          Text("\(entry.streak)").font(.system(size: 20, weight: .bold, design: .rounded))
        }
      }
    }
    .widgetAccentable()
  }

  private var rectangular: some View {
    VStack(alignment: .leading, spacing: 2) {
      Label("\(entry.streak) day streak", systemImage: "flame.fill")
        .font(.headline)
        .widgetAccentable()
      if let until = entry.unlockedUntil {
        HStack(spacing: 4) {
          Image(systemName: "lock.open.fill")
          Countdown(until: until)
        }
      } else {
        Label("Apps locked", systemImage: "lock.fill")
      }
    }
    .frame(maxWidth: .infinity, alignment: .leading)
  }
}
