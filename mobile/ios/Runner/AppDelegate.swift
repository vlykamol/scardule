import AVFoundation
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
    if let id = response.notification.request.content.userInfo[routineKey] as? String {
      UserDefaults.standard.set(id, forKey: routineKey)
      lockMethods?.invokeMethod("routine", arguments: nil)
    }
    completionHandler()
  }

  /// Shows a roadmap's alert even while the app is in front.
  override func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    willPresent notification: UNNotification,
    withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
  ) {
    if notification.request.content.userInfo[routineKey] != nil {
      completionHandler([.banner, .sound])
      return
    }
    super.userNotificationCenter(
      center, willPresent: notification, withCompletionHandler: completionHandler)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    writeCameraFormats()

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
      if call.method == "centerStage" {
        result(setCenterStage(camera: call.arguments as? String))
        return
      }
      if call.method == "cameraState" {
        result(cameraState(call.arguments as? String))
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
      // Replaces every roadmap alert with these, one a week for each chosen day.
      if call.method == "schedule", let routines = call.arguments as? [[String: Any]] {
        scheduleRoutines(routines)
        result(nil)
        return
      }
      // The roadmap whose alert was tapped, told once.
      if call.method == "takeRoutine" {
        let defaults = UserDefaults.standard
        result(defaults.string(forKey: routineKey))
        defaults.removeObject(forKey: routineKey)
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

/// Turns Apple's Center Stage off, then on for the open front camera [id] if one is given
/// and it can. True if it is now on. It must be off while a camera is being set up, as
/// picture sizes that cannot do it would then stop the app.
private func setCenterStage(camera id: String?) -> Bool {
  guard #available(iOS 14.5, *) else { return false }
  AVCaptureDevice.centerStageControlMode = .app
  AVCaptureDevice.isCenterStageEnabled = false
  guard let id, let device = AVCaptureDevice(uniqueID: id), device.position == .front,
    device.activeFormat.isCenterStageSupported,
    let range = device.activeFormat.videoFrameRateRangeForCenterStage,
    (try? device.lockForConfiguration()) != nil
  else { return false }
  // Center Stage frames by itself, and allows only some frame rates.
  let rate = min(max(20, range.minFrameRate), range.maxFrameRate)
  let duration = CMTime(value: 1, timescale: CMTimeScale(rate))
  device.videoZoomFactor = 1
  device.activeVideoMinFrameDuration = duration
  device.activeVideoMaxFrameDuration = duration
  device.unlockForConfiguration()
  AVCaptureDevice.isCenterStageEnabled = true
  return true
}

/// Temporary: how the open camera has set itself, to find out why its picture is dark.
private func cameraState(_ id: String?) -> String {
  guard let id, let device = AVCaptureDevice(uniqueID: id) else { return "no camera" }
  let size = CMVideoFormatDescriptionGetDimensions(device.activeFormat.formatDescription)
  var stage = "-"
  if #available(iOS 14.5, *) {
    stage = "enabled \(AVCaptureDevice.isCenterStageEnabled) active \(device.isCenterStageActive)"
  }
  return "iso \(device.iso) of \(device.activeFormat.maxISO)"
    + " shutter \(CMTimeGetSeconds(device.exposureDuration))"
    + " offset \(device.exposureTargetOffset) bias \(device.exposureTargetBias)"
    + " mode \(device.exposureMode.rawValue) aperture \(device.lensAperture)"
    + " format \(size.width)x\(size.height)"
    + " frame \(CMTimeGetSeconds(device.activeVideoMinFrameDuration))"
    + " pressure \(device.systemPressureState.level.rawValue)"
    + " suspended \(device.isSuspended)"
    + " centerStage \(stage)"
}

/// Temporary: which front cameras and picture sizes this phone has, and which of them can do
/// Center Stage. Needs no camera permission, as nothing is opened.
private func writeCameraFormats() {
  let found = AVCaptureDevice.DiscoverySession(
    deviceTypes: [.builtInWideAngleCamera, .builtInUltraWideCamera, .builtInTrueDepthCamera],
    mediaType: .video, position: .front)
  var lines: [String] = []
  for device in found.devices {
    lines.append("device \(device.uniqueID) \(device.deviceType.rawValue)")
    for format in device.formats {
      let size = CMVideoFormatDescriptionGetDimensions(format.formatDescription)
      let rates = format.videoSupportedFrameRateRanges.map { "\($0.minFrameRate)-\($0.maxFrameRate)" }
      var stage = "no"
      if #available(iOS 14.5, *), format.isCenterStageSupported { stage = "yes" }
      lines.append(
        "  \(size.width)x\(size.height) fov \(format.videoFieldOfView) fps \(rates.joined(separator: ",")) centerStage \(stage)"
      )
    }
  }
  let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
  try? lines.joined(separator: "\n").write(
    to: folder.appendingPathComponent("camera_formats.txt"), atomically: true, encoding: .utf8)
}

private func scheduleRoutines(_ routines: [[String: Any]]) {
  let center = UNUserNotificationCenter.current()
  center.getPendingNotificationRequests { waiting in
    let old = waiting.map(\.identifier).filter { $0.hasPrefix(routineKey) }
    center.removePendingNotificationRequests(withIdentifiers: old)
    for routine in routines {
      guard let id = routine["id"] as? String, let title = routine["title"] as? String,
        let body = routine["body"] as? String, let days = routine["days"] as? [Int],
        let hour = routine["hour"] as? Int, let minute = routine["minute"] as? Int
      else { continue }
      let content = UNMutableNotificationContent()
      content.title = title
      content.body = body
      content.sound = .default
      content.userInfo = [routineKey: id]
      for day in days {
        // The app counts Monday as 1; the iPhone's calendar counts Sunday as 1.
        let when = DateComponents(hour: hour, minute: minute, weekday: day % 7 + 1)
        center.add(
          UNNotificationRequest(
            identifier: "\(routineKey).\(id).\(day)", content: content,
            trigger: UNCalendarNotificationTrigger(dateMatching: when, repeats: true)))
      }
    }
  }
}

private let routineKey = "routine"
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
