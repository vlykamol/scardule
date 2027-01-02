# Scardule rep counter prototype (iPhone)

Counts squats, push-ups, pull-ups and crunches on the phone to find out whether Flutter with MediaPipe is fast and accurate
enough. Video never leaves the phone and is not saved.

## Run it on your iPhone

Needs Flutter 3.47 or later, Xcode 26 or later, and an iPhone on iOS 15 or later.

1. `sh tool/get_model.sh` downloads the pose model (9.4 MB).
2. On the iPhone: connect it to the Mac, tap **Trust**, then turn on
   **Settings > Privacy & Security > Developer Mode**.
3. `open ios/Runner.xcworkspace`, select **Runner > Signing & Capabilities** and pick your
   team. A free Apple account works; the app then stops opening after 7 days. Do not commit
   the team setting.
4. `flutter run --release`. Debug builds are too slow to judge speed by.
5. The first time, allow the developer under **Settings > General > VPN & Device
   Management**, and allow the camera when the app asks.

With fvm, write `fvm spawn 3.50.2 run --release` for step 4.

## Which way to stand the phone

| Exercise | Phone |
|---|---|
| Squat, pull-up | Upright (portrait) |
| Push-up, crunch, plank, side plank | On its side (landscape) |

The rule is the `orientation` line in each exercise file. The app reads the motion sensor, so it
works with rotation lock on. It asks you to turn the phone, and counts nothing until you do.

## A workout

1. Choose the exercise and set the phone up as it says. Each exercise file has a `camera:`
   section, and the app warns when you do not fit the picture that way.
2. Tap **Start**. There are 5 seconds to get into place (3 to 20, chosen above Start), then
   counting begins.
3. Tap **Stop** for the result. Only the time between countdown and Stop is counted and
   logged.

The menu (top right) holds Roadmap, Progress, Streak, App lock, History, Settings and Exit. Planks are timed, and
left and right side planks separately. Above Start, pick the zoom the phone offers (0.5× needs the back ultra wide lens). On
iPhone, History and Settings close with a swipe. Finished workouts are kept on the phone (the last 500);
calories are estimated once a body weight is set. Controls are Apple's on iPhone and Material's
elsewhere. There is no Android project yet.

The picture fills the screen, which crops its edges: what you see is what is judged. The
**Exit** closes the app. The frame around the screen is green when you fit the picture
and red when you do not. Apple does not accept apps that close themselves, so take it
out before any App Store release. **Settings** holds the camera, GPU and
**Show details** (speed figures) switches, and **Center Stage**, which makes the front camera
follow you.

## Home screen

The app opens on the streak, the app lock and the exercises. The camera runs only after an
exercise is chosen, and goes off when the result shows.

## Roadmaps and progress

Menu > **Roadmap**: exercises done one after another, each ending at its goal, on chosen
weekdays with a reminder (up to 8 roadmaps). Menu > **Progress**: reps and time held by day,
week, month, year and since the start. Totals are kept by day and never trimmed.

## Streak

Menu > **Streak**: days in a row with a saved workout, on a calendar.

## Keeping your progress

Installing over the app (also after the free account's 7 days) keeps the workouts and settings.
Deleting the app from the phone loses them, so back up now and then:

    tool/phone.sh reinstall   # back up to ~/Scardule-backups, then install again
    tool/phone.sh backup
    tool/phone.sh restore

## App lock

Menu > **App lock** picks any of the exercises, the reps (or seconds held) and how long an unlock
lasts, from 1 minute to 4 hours.

Apple's own app picker and real blocking need a paid developer account. The code is left out of
builds unless both the Dart define and the Swift flag `SCREEN_TIME` are set.

The apps are chosen in Apple's Shortcuts app, which works with a free account (iOS 26 or
later): Automation > + > App, choose the apps, **Is Opened**, **Run Immediately**, then add the
action **Check app lock**. While locked, opening one of them brings Scardule forward for the
reps. It is a nudge, not a lock: the automation can be switched off. It runs only when an app
comes to the front, so a notification says when the time ends; tapping it starts the reps.

A real block needs the Family Controls capability and a paid Apple account. The picker and
shield code for it is in `AppDelegate.swift` and unused by the screens. It still needs the
entitlement, a shield extension and a Device Activity extension.

## Battery, heat and storage

- Before Start the model gets 5 pictures a second, against 20 while counting.
- The camera is off while History, Settings or App lock is open.
- It pauses after 3 minutes without a workout, or 3 minutes with nobody in view during one.
- It says when the phone is hot, and stops if iOS calls the heat critical.

- The camera runs at 20 frames a second. Counting needs 15.
- The model gets no frames while the phone is the wrong way round.
- After 3 minutes with nobody in view, the camera and model stop and the screen may lock.
  Tap to resume.
- Session logs keep the last 3 sessions, up to 50 MB (about 15 minutes) each.

## Test it

Stand 2-3 m away, side-on, with your head to your ankles in the picture. The front camera is
the default so that you can see the count.

| Check | Passes if |
|---|---|
| Speed | "poses/s" stays at 15 or more, including "lowest 10 s", over 15 minutes. Only time with you in view counts, so check that "person seen" is high |
| Counting | 5 full and 3 half squats give 5 counted and "go lower" for the half ones |
| Walking in | walking to your spot adds no count |
| Phone position | for squat, turning the phone sideways or laying it flat shows the request and pauses counting; for push-up, the opposite |
| Picture | in landscape the picture and green skeleton are upright with both cameras, with the phone turned either way |
| Pauses itself | leave the room: after 3 minutes it says it is paused, and the screen locks as usual |
| Heat and battery | acceptable after 15 minutes; note the battery before and after |

Try **Use GPU** as well: the counts should be the same.

## If a count is wrong

Each session's body points (no pictures) are saved on the phone. In the Files app open
**On My iPhone > Scardule** and send the `session-….jsonl` file to the Mac.

## Not included

Voice, accounts or sync, and Android.

`lib/camera_report.dart`, with `camera_formats.txt` written by `AppDelegate.swift`, is a
temporary diagnostic: camera settings and brightness figures kept on the phone, no pictures.
