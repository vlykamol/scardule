# Creating an exercise

Every rep-based or timed hold exercise is one `.yaml` file. The file says what each state or held pose looks like, and the app does the rest: counting or timing, tips, the "done right" score, saving and calories. No Python is needed.

The built-in files are in [`src/activity_intelligence/exercises/definitions/`](../src/activity_intelligence/exercises/definitions/): `push-up.yaml`, `squat.yaml`, `pull-up.yaml`, `crunch.yaml`, `plank.yaml` and `side-plank.yaml`.

## Quick start

Save this as `my-exercises/curl.yaml`:

```yaml
name: curl
display_name: Biceps curl
met: 3.5

measurements:
  elbow: {angle: [shoulder, elbow, wrist]}

depth: elbow

start: down
states:
  down:
    pose:
      elbow: {min: 150}
    previous: lowering
    next: raising
  raising:
    pose:
      elbow: {max: 130}
    previous: down
    next: up
  up:
    pose:
      elbow: {max: 60}
    min_seconds: 0.2
    previous: raising
    next: lowering
    missed: bring your hands higher
  lowering:
    pose:
      elbow: {min: 80}
    previous: up
    next: down
```

Then run:

```bash
activity-intelligence --camera --exercise-dir my-exercises --exercise curl
```

The limits above are a starting point and have not been tested on video. See [Choosing the limits](#choosing-the-limits).

To change a built-in exercise, copy its file into your folder, keep the same `name`, and edit it. Your version is used instead, and a warning in the log says so. To add an exercise for everyone, put its file in the `definitions` folder.

## How a rep is counted

1. The person gets into the **start** state, in good form.
2. They pass through every state in order. Only the next state can follow, at most one per frame.
3. When they are back in the start state, the rep counts.

A rep does **not** count, and is shown as missed with a tip, if a state was skipped, was not held for `min_seconds`, lasted longer than `max_seconds`, or if the form was bad.

If the person cannot be seen clearly for up to `lost_seconds`, the rep carries on. After that it is dropped, and is not reported as missed.

Time comes from the video, so the result does not depend on the frame rate.

## Settings

| Setting | Needed | Meaning |
|---|---|---|
| `name` | yes | Used with `--exercise`. Small letters, digits and hyphens |
| `display_name` | yes | Shown on screen |
| `met` | yes | Energy use, for the calorie estimate ([Compendium of Physical Activities](https://pacompendium.com/)) |
| `orientation` | no | How to stand a phone to film it: `portrait` (upright, for standing or hanging) or `landscape` (on its side, for exercises along the floor). Default `portrait`. The phone app asks for it and checks it |
| `camera` | no | How the camera and picture should be. See [Camera and frame](#camera-and-frame) |
| `measurements` | yes | What to measure |
| `depth` | yes | An `angle` or `tilt` measurement. Its smallest value is saved with each rep |
| `start` | yes | State where a rep begins and ends |
| `states` | yes | At least two, forming one loop |
| `form` | no | Rules for the whole rep |
| `attempt` | no | Which failed movements to report as missed |
| `min_confidence` | no | Skip frames where the pose is less clear than this, 0 to 1 (0.5) |
| `lost_seconds` | no | Drop the rep if the person is not clear for longer than this (1.0) |
| `min_rep_seconds` | no | Do not count a rep quicker than this (0). `squat.yaml` uses it against false reps made while getting into place |

### Camera and frame

```yaml
camera:
  view: side        # side | front | either
  hint: Side-on, head to ankles in view
  visible: [shoulder, hip, knee, ankle]
  top_margin: 0.25
```

| Setting | Needed | Meaning |
|---|---|---|
| `view` | yes | Where the camera looks from: `side`, `front`, or `either` (front or back) |
| `hint` | yes | How to set up the camera, in a few plain words |
| `visible` | yes | Joints that must all be in view, with the names measurements use but without `left_` or `right_`. At least one |
| `top_margin` | no | No listed joint may be higher than this fraction of the picture height, 0 to 0.5 (0). Use it when the body rises during a rep: in a pull-up the head goes above the hands |

A joint is in view if the left or the right one has a confidence of 0.5 or more and is inside the picture. The phone app checks this live. `view` is not checked from the picture in the tester.

The tester has a **Camera and frame** step that fills in these settings and `orientation`, writes them into the file, and shows whether the current video frame passes.

### Measurements

Give each measurement a name and exactly one of these:

| Kind | Joints | Value |
|---|---|---|
| `angle` | 3 | Degrees at the middle joint. 180 is straight |
| `tilt` | 2 | Slope of the line between two joints. 0 is level, 90 is upright |
| `drop` | 2 | How far the second joint is **below** the first. Negative means above |
| `across` | 2 | Sideways distance between two joints |
| `distance` | 2 | Straight-line distance between two joints |
| `line_offset` | 3 | How far the middle joint is **below** the line between the first and third. Negative means above |
| `x` | 1 | Position across the picture: 0 is the left edge, 1 the right |
| `y` | 1 | Position **down** the picture: 0 is the top edge, 1 the bottom |

Joints: `mouth`, `shoulder`, `elbow`, `wrist`, `hip`, `knee`, `ankle`. Add `left_` or `right_` to always use that side, for example `across: [left_ankle, right_ankle]`.

Options:

- `side`: `auto` (the side seen more clearly, the default), `left`, `right`, `average`, or `lower` (the side whose shoulder is lower in the picture, such as the supporting side in a side plank). From the side, the far arm and leg are guesses, so avoid `average` there.
- `relative_to`: for `drop`, `across`, `distance` and `line_offset`. A chain of joints whose length counts as 1, such as `[shoulder, elbow, wrist]` for the length of the arm. **Use it:** without it, the value changes with the distance to the camera.
- `min_visibility`: ignore joints seen less clearly than this, 0 to 1 (0).

Prefer angles and `relative_to` over `x` and `y`, which only work if the camera and the person stay in the same place.

### States

| Setting | Needed | Meaning |
|---|---|---|
| `pose` | yes | Limits that must **all** hold to enter the state |
| `previous`, `next` | yes | The states on either side. They must agree with each other |
| `min_seconds` | no | The pose must be held this long before moving on. Also stops one misread frame from skipping a state |
| `max_seconds` | no | Longest time in the state. Not allowed on the start state |
| `hint` | no | What to do in this state, shown on screen |
| `missed` | no | Tip shown when a rep fails because of this state |

Limits for a measurement are `min` and `max`, or `min_change` and `max_change`. A change is compared with the last second in the start state, so `shoulder_height: {min_change: 0.1}` means "0.1 more than when resting". That suits exercises like crunches, where everyone starts from a different pose.

The start state needs a `min` or `max`. It can also have a change limit, which only applies when coming back to it: `back: {max: 22, max_change: 7}` means "lying down, and back to within 7 of where you started".

### Form rules

```yaml
form:
  - pose:
      hip: {min: 140}
    message: keep your body straight
    grace_seconds: 0.3   # Forgive this much bad form in a rep (0)
    required: true       # false = the rep counts, but not as done right (true)
```

### Attempts

Getting into position also bends arms and legs. `attempt` stops that from being reported as missed reps. It never stops a good rep from counting.

```yaml
attempt:
  during:                # Each must be seen at least once
    body_tilt: {max_change: -4}
  always:                # Each must hold the whole time
    body_tilt: {max: 30}
```

## Choosing the limits

1. Record yourself with `--record DIR`, and count the reps by eye.
2. Run with `--verbose`. The log shows every measurement each time the state changes, for example `State bottom: elbow=98.21, hip=171.40`.
3. Put each limit in the gap between "doing it" and "not doing it", not right at the edge.
4. Leave a gap between a state and the one after it, so that a shaky measurement does not flick between them. Push-ups enter `bottom` below 110° and leave it above 120°.
5. Also record things that should **not** count: walking into view, lying down, stopping halfway.

Write down where a limit comes from in a comment, as the built-in files do.

## Mistakes in a file

Files are checked completely when the app starts, and the message says where the problem is:

```
Error: my-exercises/curl.yaml: states.up.next: unknown state 'top'
```

Among other things, the check catches spelling mistakes in settings, settings given twice, states that do not form a loop, limits that can never be met, and exercises that would count reps while standing still.

## Timed holds (`kind: hold`)

Set `kind: hold` to describe an isometric hold such as a plank or wall sit. The app reuses `HoldTimer`: the timer starts after `min_seconds` of good form, ignores breaks shorter than `grace_seconds`, pauses and resumes on longer breaks, and ends the hold after `end_seconds`.

| Setting | Needed | Meaning |
|---|---|---|
| `kind` | yes | `hold` (omitting `kind` defaults to `reps`) |
| `hold.rules` | yes | List of `{pose, message}` rules (with optional `when` guard limits) checked in order; the first failing rule supplies the live tip |
| `hold.min_seconds` | no | Seconds of good form before the hold begins (1.0) |
| `hold.grace_seconds` | no | Ignore breaks shorter than this (0.5) |
| `hold.end_seconds` | no | End the hold after this much broken form or lost pose (3.0) |
| `hold.per_side` | no | `true` times the left and right sides as separate holds (`false`). The side is the one whose shoulder is lower. A new side must be seen for 1 second, so that a brief mix-up of left and right does not split a hold |
| `hold.hint` | no | Message while holding good form (`Hold steady!`) |
| `hold.start_hint` | no | Message before the hold begins |

Full example (`my-exercises/wall-sit.yaml`):

```yaml
name: wall-sit
display_name: Wall sit
kind: hold
met: 3.0

measurements:
  knee: {angle: [hip, knee, ankle]}
  back: {tilt: [shoulder, hip]}

hold:
  min_seconds: 1.0
  grace_seconds: 0.5
  end_seconds: 3.0
  hint: Hold steady!
  start_hint: Slide down into a wall sit to start
  rules:
    - pose:
        back: {min: 70}
      message: Keep your back flat against the wall
    - pose:
        knee: {min: 75, max: 115}
      message: Bend your knees to about 90 degrees
```

`when` makes a rule apply only in some poses. `side-plank.yaml` uses it because either shoulder may be the lower one:

```yaml
    - pose:
        shoulder_stack: {min: 0.15}
      when:
        shoulder_stack: {min: 0}
      message: Stack your shoulders
```

## Limits of this format

- Rep states form one loop. Exercises where each rep can go a different way are not supported.
- Only the 12 joints above. More can be added in `core/types.py` and `pose/mediapipe_estimator.py`.
