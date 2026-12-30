# Architecture Overview

## System Design

Activity Intelligence is a real-time push-up tracking system with modular separation of concerns:

```
┌──────────────────────────────────────────────────────────────┐
│                      Camera Loop (app/)                      │
│  Orchestrates pose estimation → tracking → overlay → display │
└──────────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
    ┌─────────┐          ┌──────────┐        ┌─────────┐
    │   Pose  │          │ Tracking │        │   UI    │
    │Estimation           │ (States +│        │Overlay  │
    │ (pose/) │          │ Posture) │        │ (ui/)   │
    └─────────┘          └──────────┘        └─────────┘
         │                    │
         │                    ▼
         │              ┌──────────────┐
         │              │  Metrics     │
         │              │ (Calories)   │
         │              └──────────────┘
         │                    │
         └────────┬───────────┘
                  ▼
            ┌──────────────┐
            │   Storage    │
            │  (SQLite DB) │
            └──────────────┘
```

## Data Flow

### Real-time Frame Processing

```
Video Frame
    ↓
[PoseEstimator] → PoseResult (landmarks + confidence)
    ↓
[Exercise] → (measurements compared with the exercise file)
    ├→ State change
    ├→ Rep event (if complete)
    └→ Storage persistence
    ↓
[OverlayRenderer] → (rep count + feedback + skeleton)
    ↓
Display
```

### Session Lifecycle

```
1. User starts CLI
   └→ CameraLoop initialized
   └→ New session_id created
   └→ SessionRepository.save_session()

2. For each frame:
   └→ Pose estimation
   └→ Exercise update
   └→ If rep complete: RepEvent created
   └→ SessionRepository.save_rep(rep_event)

3. User presses 'q' or max frames reached
   └→ SessionRepository.end_session()
   └→ Print summary (total reps, calories, etc.)
```

## Module Boundaries

### `core/types.py`
**Responsibility**: Define core data structures
- `Landmark`: 3D body joint (x, y, z, confidence)
- `PoseResult`: Pose for one frame, with image landmarks (for drawing) and world landmarks (for angles)
- `RepEvent`: Completed repetition metadata
- `JOINT_NAMES`: Joints every pose estimator must provide

**Dependencies**: None (pure data classes)

### `pose/` - Pose Estimation Layer
**Responsibility**: Estimate body pose from video frames
- `interface.py`: Abstract `PoseEstimator` base class
- `mediapipe_estimator.py`: MediaPipe implementation
- `angles.py`: Pure utility functions for computing joint angles

**Key Functions**:
- `estimate(frame) → PoseResult`
- `compute_joint_angle(a, b, c) → float` (angle in degrees)
- `compute_elbow_angle(landmarks)` and `compute_hip_angle(landmarks)`: use the more visible side of the body

**Assumptions**:
- Input: BGR frames from OpenCV
- Output: image landmarks, normalized to the frame (values can fall slightly outside 0–1), and world landmarks in metres, centred on the hips
- Measure joint angles from world landmarks only. The x, y and z of image landmarks have different scales, so angles from them are wrong
- Slopes and distances come from image landmarks. Multiply x by the aspect ratio first, because x and y are fractions of different lengths
- Do not average left and right: from the side or a diagonal, the far limbs are guesses
- MediaPipe handles internal coordinates and transformations

### `tracking/` - Rep Counting & Form Validation
**Responsibility**: Count reps and check form, for any exercise described by a file

**Components**:
1. **definition.py** - `load_definition(path) → ExerciseDefinition`
   - Reads a `.yaml` exercise file and checks all of it, so mistakes are reported at startup
   - The definition cannot be changed afterwards

2. **measurements.py** - `Measurement.measure(pose) → float | None`
   - Angles, slopes, distances and coordinates

3. **state_machine.py** - `RepStateMachine.update(pose) → RepResult | None`
   - Moves through the states in order, at most one per frame
   - Tracks time in each state, bad form and lost tracking, using pose timestamps
   - Returns a result when a rep or a failed rep ends

The state machine knows nothing about specific exercises.

### `exercises/` - Selectable Exercises
**Responsibility**: Turn poses into the counts, tips and summaries the app shows

- `base.py`: `Exercise`, the interface the camera loop uses
- `state_exercise.py`: `StateExercise`, which runs any exercise file
- `definitions/`: The built-in exercise files
- `hold_exercise.py`, `hold_timer.py`: Timed holds loaded from YAML (`definitions/plank.yaml`, `definitions/side-plank.yaml`)
- `registry.py`: Finds exercises by name, and loads folders of exercise files

### `metrics/` - Energy Expenditure
**Responsibility**: Calculate calorie burn

**Key Function**:
- `estimate_calories(weight_kg, duration_seconds, met_value) → kcal`

**Formula**: `Calories = METs × Weight (kg) × Duration (hours)`

**Assumptions**:
- Push-ups: 8 METs (vigorous intensity)
- Formula is population-average approximation
- Actual burn varies by individual factors (age, fitness, effort)

### `storage/` - Persistence Layer
**Responsibility**: Store and retrieve session data

**Components**:
1. **db.py** - Low-level SQLite operations
   - Schema: `sessions` table, `rep_events` table
   - CRUD operations on database

2. **repo.py** - High-level repository
   - Converts domain objects (RepEvent) ↔ database records
   - Provides clean API for app logic

**Schema**:
```sql
sessions:
  - session_id (TEXT PRIMARY KEY)
  - started_at, ended_at (TIMESTAMP)
  - user_weight_kg (REAL)
  - notes (TEXT)

rep_events:
  - id (INTEGER PRIMARY KEY)
  - session_id, rep_number, timestamp
  - duration_seconds
  - max_depth (smallest elbow angle in the rep, so lower means deeper)
  - posture_valid (INTEGER 0/1)
  - feedback (TEXT)
  - FOREIGN KEY (session_id) → sessions
```

### `app/` - Application Orchestration
**Responsibility**: Wire modules together and provide entry points

**Components**:
1. **cli.py** - Command-line interface
   - Argument parsing
   - Logging configuration
   - Entry point: `python -m activity_intelligence.app.cli --camera`

2. **camera_loop.py** - Main real-time loop
   - Initializes all components (pose estimator, rep counter, database, renderer)
   - Frame processing loop
   - User input handling (quit, reset)
   - Session summary calculation

**Flow**:
```
cli.py (argument parsing)
  ↓
CameraLoop.__init__ (receives injected parts from app/factory.py)
  ↓
CameraLoop.run() (main loop)
  ├→ frame acquisition (cv2.VideoCapture)
  ├→ pose_estimator.estimate(frame)
  ├→ rep_counter.process_frame(pose_result)
  ├→ overlay_renderer.render(...)
  ├→ cv2.imshow() + user input
  └→ repeat until 'q' pressed
  ↓
Print summary + cleanup
```

### `ui/` - Visualization
**Responsibility**: Render feedback on frames (NO BUSINESS LOGIC)

**Key Constraint**: 
- UI layer receives pre-computed values (rep_count, feedback, state)
- UI does NOT:
  - Count reps
  - Validate posture
  - Compute angles
  - Access database

**Functions**:
- `overlay_renderer.render(frame, pose_result, rep_count, feedback, state) → frame_with_overlay`
- Draws: skeleton, rep count, feedback text, FPS, state indicator

**Why**: Testable without OpenCV; can swap renderers (e.g., web dashboard)

## Design Principles

### Separation of Concerns
- **Pose**: Input from video, output normalized landmarks
- **Tracking**: Input landmarks, output rep events and posture feedback
- **Metrics**: Input session data, output energy metrics
- **Storage**: Persist/retrieve domain objects
- **App**: Orchestrate and wire everything
- **UI**: Display pre-computed results only

### Testability
- Pure functions (angle computation, calorie estimation)
- Mocked dependencies (test state machine without camera)
- No global state or singletons
- Type annotations for clarity

### Modularity
- Each module has clear API
- Interfaces abstract implementations (PoseEstimator, etc.)
- Low coupling between modules
- High cohesion within modules

### Extensibility
- PoseEstimator interface for alternative models (MoveNet, etc.)
- New rep-based exercises and form rules are files, not code: see [Creating an exercise](creating-exercises.md)
- UI renderer swappable

## Error Handling & Robustness

### Pose Estimation
- A measurement whose joints are missing is unknown: it matches no state and breaks no form rule
- Frames with low confidence are skipped. A rep is dropped after 1 second without a clear pose
- No crash on pose detection failure

### Rep Counting
- A rep needs every state in order. A skipped or too short state, or bad form, makes it a missed rep with a reason
- Short tracking dropouts and brief bad form are forgiven, as set in the exercise file
- A wrong exercise file stops the app at startup with a message that names the file and setting

### Storage
- SQLite timeout configured (30s)
- Database cleanup on normal exit
- Foreign keys are declared, but SQLite does not enforce them unless `PRAGMA foreign_keys` is on, and it is not

### Camera
- Graceful failure if camera unavailable
- Frame read errors logged without crashing
- The app exits if the camera cannot be opened

## Performance Considerations

### Real-time Requirements
- Frame processing must be <33ms for 30 FPS
- MediaPipe model complexity is set in `camera_loop.py` (0 = lite, 1 = default, 2 = heavy); there is no command-line option
- The camera frame rate varies, so measure time with the clock, not by counting frames

### Database
- SQLite sufficient for MVP (local file, no network)
- Indices on `session_id` for fast rep queries
- Batch inserts could optimize if needed

### Memory
- Single frame buffer (numpy array)
- MediaPipe manages pose history internally
- Database loaded incrementally (lazy load sessions)

## Future Extensibility

### Adding MoveNet Support
```python
class MoveNetPoseEstimator(PoseEstimator):
    def estimate(self, frame: np.ndarray) → PoseResult:
        # TensorFlow Lite inference
        pass
```

### Adding New Posture Checks
```python
# In posture.py
def check_shoulder_alignment(landmarks):
    # New check
    pass
```

### Adding Workout Programs
```python
class WorkoutProgram:
    target_reps: int
    rest_seconds: int
    # Use rep_counter feedback for pacing
```

### Adding Analytics Dashboard
```python
# REST API endpoint
@app.get("/sessions/{session_id}/summary")
def session_summary(session_id: str):
    return repo.load_session(session_id)
    # Render in web UI
```

## Deployment Considerations

### Packaging
- src-layout enables clean packaging
- pyproject.toml defines dependencies
- CLI entry point for easy invocation

### Configuration
- Command-line options only; `.env` files are not read yet
- `--verbose` turns on debug logging

### Monitoring
- All major operations logged
- Session summary printed on exit
- Database persists for post-analysis
- `--record DIR` saves raw video, so a session can be replayed

---

**Last Updated**: 2026-12-30
**Version**: 0.1.0 (in development)
