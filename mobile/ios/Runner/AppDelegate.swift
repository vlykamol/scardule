import AppIntents
import Flutter
import UIKit
import UserNotifications

// Apple's app picker and real blocking, off until there is a paid developer account.
#if SCREEN_TIME
  import FamilyControls
  import ManagedSettings
  import SwiftUI
#endif

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  private var lockMethods: FlutterMethodChannel?

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    UNUserNotificationCenter.current().delegate = self
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  /// A tap on the "time's up" alert asks for the challenge.
  override func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    didReceive response: UNNotificationResponse,
    withCompletionHandler completionHandler: @escaping () -> Void
  ) {
    if response.notification.request.identifier == timeUpId {
      UserDefaults.standard.set(true, forKey: challengeKey)
      // The app may already be in front and have looked for the flag.
      lockMethods?.invokeMethod("challenge", arguments: nil)
    }
    completionHandler()
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)

    // A workout is watched from a distance, so the screen must not lock while one is on.
    // The app says when that is.
    let screen = FlutterMethodChannel(
      name: "scardule/screen",
      binaryMessenger: engineBridge.applicationRegistrar.messenger())
    screen.setMethodCallHandler { call, result in
      if call.method == "heat" {
        result(ProcessInfo.processInfo.thermalState.rawValue)
        return
      }
      guard call.method == "keepAwake", let on = call.arguments as? Bool else {
        result(FlutterMethodNotImplemented)
        return
      }
      UIApplication.shared.isIdleTimerDisabled = on
      result(nil)
    }

    LiveChannel.register(engineBridge.applicationRegistrar.messenger())

    let lock = FlutterMethodChannel(
      name: "scardule/lock",
      binaryMessenger: engineBridge.applicationRegistrar.messenger())
    lockMethods = lock
    lock.setMethodCallHandler { call, result in
      if call.method == "openShortcuts" {
        if let url = URL(string: "shortcuts://") { UIApplication.shared.open(url) }
        result(nil)
        return
      }
      if call.method == "askToNotify" {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) {
          granted, _ in
          DispatchQueue.main.async { result(granted) }
        }
        return
      }
      // Replaces any earlier alert, so only the latest unlock counts.
      if call.method == "remind", let arguments = call.arguments as? [String: Any],
        let seconds = arguments["seconds"] as? Int, let body = arguments["body"] as? String
      {
        let content = UNMutableNotificationContent()
        content.title = "Time's up"
        content.body = body
        content.sound = .default
        let trigger = UNTimeIntervalNotificationTrigger(
          timeInterval: TimeInterval(max(seconds, 1)), repeats: false)
        UNUserNotificationCenter.current().add(
          UNNotificationRequest(identifier: timeUpId, content: content, trigger: trigger))
        result(nil)
        return
      }
      // Whether the Shortcuts action opened the app to have the challenge done.
      if call.method == "takeChallenge" {
        let defaults = UserDefaults.standard
        result(defaults.bool(forKey: challengeKey))
        defaults.removeObject(forKey: challengeKey)
        return
      }
      #if SCREEN_TIME
        guard #available(iOS 16.0, *) else {
          result(FlutterError(code: "old", message: "App lock needs iOS 16 or later.", details: nil))
          return
        }
        LockChannel.handle(call, result)
      #else
        result(FlutterMethodNotImplemented)
      #endif
    }
  }
}

#if SCREEN_TIME

/// Blocks the apps picked in Apple's own picker. The app is given opaque tokens for them,
/// never their names. It works only when signed with the Family Controls capability, which
/// needs a paid Apple Developer account.
@available(iOS 16.0, *)
@MainActor
enum LockChannel {
  private static let store = ManagedSettingsStore()
  private static let key = "lockSelection"

  static func handle(_ call: FlutterMethodCall, _ result: @escaping FlutterResult) {
    switch call.method {
    case "choose":
      choose(result)
    case "lock", "unlock":
      guard AuthorizationCenter.shared.authorizationStatus == .approved else {
        result(refusal("Choose the apps to lock first."))
        return
      }
      let picked = selection()
      if call.method == "lock" {
        store.shield.applications = picked.applicationTokens
        store.shield.applicationCategories = .specific(picked.categoryTokens)
      } else {
        store.shield.applications = nil
        store.shield.applicationCategories = nil
      }
      result(count(picked))
    default:
      result(FlutterMethodNotImplemented)
    }
  }

  private static func choose(_ result: @escaping FlutterResult) {
    Task { @MainActor in
      do {
        try await AuthorizationCenter.shared.requestAuthorization(for: .individual)
      } catch {
        result(
          refusal("Screen Time access was not given. It needs a paid Apple Developer account."))
        return
      }
      let scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first
      guard let root = scene?.windows.first(where: \.isKeyWindow)?.rootViewController else {
        result(refusal("Could not show the app picker."))
        return
      }
      var host: UIViewController?
      let view = PickerSheet(selection: selection()) { picked in
        if let data = try? PropertyListEncoder().encode(picked) {
          UserDefaults.standard.set(data, forKey: key)
        }
        host?.dismiss(animated: true)
        result(count(picked))
      }
      let controller = UIHostingController(rootView: view)
      // Closed only by Done, so that the answer is always sent.
      controller.isModalInPresentation = true
      host = controller
      root.present(controller, animated: true)
    }
  }

  private static func selection() -> FamilyActivitySelection {
    guard let data = UserDefaults.standard.data(forKey: key),
      let saved = try? PropertyListDecoder().decode(FamilyActivitySelection.self, from: data)
    else { return FamilyActivitySelection() }
    return saved
  }

  private static func count(_ picked: FamilyActivitySelection) -> Int {
    picked.applicationTokens.count + picked.categoryTokens.count
  }

  private static func refusal(_ message: String) -> FlutterError {
    FlutterError(code: "lock", message: message, details: nil)
  }
}

@available(iOS 16.0, *)
private struct PickerSheet: View {
  @State var selection: FamilyActivitySelection
  let done: (FamilyActivitySelection) -> Void

  var body: some View {
    NavigationView {
      FamilyActivityPicker(selection: $selection)
        .navigationTitle("Apps to lock")
        .toolbar { Button("Done") { done(selection) } }
    }
  }
}

#endif

/// Lists the action under Scardule in Shortcuts without any setting up.
@available(iOS 26.0, *)
struct ScarduleShortcuts: AppShortcutsProvider {
  static var appShortcuts: [AppShortcut] {
    AppShortcut(
      intent: CheckAppLockIntent(),
      phrases: ["Check app lock in \(.applicationName)"],
      shortTitle: "Check app lock",
      systemImageName: "lock")
  }
}

private let challengeKey = "challengeWanted"
private let timeUpId = "timeUp"

/// The action a Shortcuts automation runs when a chosen app is opened. While locked it brings
/// this app forward for the challenge; otherwise it does nothing. It needs no paid account.
@available(iOS 26.0, *)
struct CheckAppLockIntent: AppIntent {
  static let title: LocalizedStringResource = "Check app lock"
  static let description = IntentDescription(
    "Opens Scardule to do your reps if your apps are still locked.")
  static let supportedModes: IntentModes = [.background, .foreground(.dynamic)]

  @MainActor
  func perform() async throws -> some IntentResult {
    if Self.isUnlocked() { return .result() }
    UserDefaults.standard.set(true, forKey: challengeKey)
    try await continueInForeground(alwaysConfirm: false)
    return .result()
  }

  /// Reads the file written by lib/app_lock.dart.
  private static func isUnlocked() -> Bool {
    let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
    guard let data = try? Data(contentsOf: folder.appendingPathComponent("app_lock.json")),
      let saved = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
      let until = saved["unlockedUntilMs"] as? Double
    else { return false }
    return Date().timeIntervalSince1970 * 1000 < until
  }
}
