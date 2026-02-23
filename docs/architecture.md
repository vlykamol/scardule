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
    │Estimation           │  (FSM +  │        │Overlay  │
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
[RepCounter] → (elbow angle + posture validation)
    ├→ FSM state transition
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
   └→ Rep counting & FSM update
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
- `PoseResult`: Complete pose estimation
- `RepEvent`: Completed repetition metadata
- `TrackingState`: FSM state enum

**Dependencies**: None (pure data classes)

### `pose/` - Pose Estimation Layer
**Responsibility**: Estimate body pose from video frames
- `interface.py`: Abstract `PoseEstimator` base class
- `mediapipe_estimator.py`: MediaPipe implementation
- `angles.py`: Pure utility functions for computing joint angles

**Key Functions**:
- `estimate(frame) → PoseResult`
- `compute_joint_angle(a, b, c) → float` (angle in degrees)
- Helper functions for specific joints (elbow, hip, etc.)

**Assumptions**:
- Input: BGR frames from OpenCV
- Output: Normalized landmarks [0.0, 1.0] with confidence [0.0, 1.0]
- MediaPipe handles internal coordinates and transformations

### `tracking/` - Rep Counting & Form Validation
**Responsibility**: Count reps and validate posture

**Components**:
1. **fsm.py** - Finite State Machine
   - States: IDLE, LOWERING, BOTTOM, RISING, TOP, POSTURE_ERROR
   - Transitions based on elbow angle thresholds
   - Maintains rep count and metadata

2. **posture.py** - Posture Validation
   - Checks hip angle (sagging detection)
   - Returns boolean + feedback string
   - Pure logic, testable

3. **rep_counter.py** - Orchestrator
   - Combines FSM + posture checking
   - Produces `RepEvent` on completion
   - Maintains session state

**Key Methods**:
- `FSM.update(elbow_angle, posture_valid) → (state, reps_this_frame)`
- `PostureChecker.check(pose_result) → (valid, feedback)`
- `RepCounter.process_frame(pose_result) → (rep_count, feedback, state)`

### `metrics/` - Energy Expenditure
**Responsibility**: Calculate calorie burn

**Key Function**:
- `estimate_calories(weight_kg, duration_seconds, met_value) → kcal`

**Formula**: `Calories = METs × Weight (kg) × Duration (hours)`

**Assumptions**:
- Push-ups: 8 METs (moderate intensity)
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
  - duration_seconds, max_depth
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
CameraLoop.__init__ (initialize all subsystems)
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
- Mocked dependencies (test FSM without camera)
- No global state or singletons
- Type annotations for clarity

### Modularity
- Each module has clear API
- Interfaces abstract implementations (PoseEstimator, etc.)
- Low coupling between modules
- High cohesion within modules

### Extensibility
- PoseEstimator interface for alternative models (MoveNet, etc.)
- PostureChecker easily extended with new checks
- FSM state/threshold configuration
- UI renderer swappable

## Error Handling & Robustness

### Pose Estimation
- Missing landmarks handled gracefully (0.0 angle fallback)
- Low confidence detected and logged
- No crash on pose detection failure

### FSM
- Posture errors move to POSTURE_ERROR state
- Recovery automatic when posture valid again
- Frame-by-frame updates prevent state lockup

### Storage
- SQLite timeout configured (30s)
- Database cleanup on normal exit
- Foreign key constraints preserve data integrity

### Camera
- Graceful failure if camera unavailable
- Frame read errors logged without crashing
- User can recover with window close

## Performance Considerations

### Real-time Requirements
- Frame processing must be <33ms for 30 FPS
- MediaPipe model complexity configurable (0 = lite, 2 = heavy)
- Pose estimation dominates latency (~25-30ms on modern GPU)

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
- .env file for environment settings
- No hardcoded paths or secrets
- Logging configurable

### Monitoring
- All major operations logged
- Session summary printed on exit
- Database persists for post-analysis

---

**Last Updated**: 2026-02-24
**Version**: 0.1.0 (MVP)
