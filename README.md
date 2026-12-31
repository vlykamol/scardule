# Activity Intelligence

**Camera-based push-up tracking using pose estimation**

An early-stage app that counts push-ups from a webcam using MediaPipe pose estimation. It works on the recordings tested so far, but testing is limited: see [Project Status](docs/PROJECT_STATUS.md).

> 📚 **Documentation Hub**: Start at [`docs/INDEX.md`](docs/INDEX.md) for complete documentation and guides  
> 📊 **Project Status**: See [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) for current status and roadmap  
> 🏗️ **Architecture**: Review [`docs/architecture.md`](docs/architecture.md) for system design

## Features

- 📹 **Real-time Pose Estimation**: Uses MediaPipe for efficient body pose detection
- 🔄 **Rep Counting**: Counts a rep only after every state of the exercise was passed in order
- 🧩 **Exercises as Files**: Push-ups, squats, pull-ups and crunches are described in `.yaml` files, and you can [add your own](docs/creating-exercises.md)
- ⏱️ **Plank and side plank**: Times how long you hold it, with left and right timed separately for side planks
- 💪 **Done Right Score**: Shows the share of attempts done right, and why the others were missed
- 📊 **Calorie Estimation**: MET-based energy expenditure calculation
- 💾 **Session Persistence**: SQLite database for storing sessions and rep events
- 🎨 **Real-time Overlay**: OpenCV-based visualization with rep count, feedback, and skeleton
- 🎥 **Session Recording**: Optional local video (`--record`) for replaying and debugging a session

## Architecture

```
src/activity_intelligence/
├── core/              # Shared types (Landmark, PoseResult, RepEvent)
├── pose/              # Pose estimation (MediaPipe interface + implementation)
├── tracking/          # Rep counting (exercise files, measurements, state machine)
├── exercises/         # Exercises, and the .yaml files that describe them
├── metrics/           # Energy expenditure (MET-based calorie estimation)
├── storage/           # Persistence (SQLite DB + repository pattern)
├── app/               # Application wiring (CLI, camera loop)
└── ui/                # Visualization (OpenCV overlay renderer)
```

See [docs/architecture.md](docs/architecture.md) for detailed data flow.

## Quick Start

### Installation

```bash
# Clone repository
git clone https://github.com/vlykamol/scardule.git
cd scardule

# Create virtual environment (Python 3.10, 3.11 or 3.12)
python -m venv venv

# Activate venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install project with dev dependencies
pip install -e ".[dev]"
```

Python 3.13 and newer are not supported, because the pinned MediaPipe version has no builds for them.

`make install` also runs `pre-commit install`, so it fails unless you have installed `pre-commit` yourself.

### Quick Run (Windows)

**Option 1: Use the provided scripts**

Double-click or run from PowerShell:
- `run_app.ps1` - Start the push-up tracker
- `run_tests.ps1` - Run all tests

**Option 2: Manual commands**

```powershell
# Run the app
python -m activity_intelligence.app.cli --camera --weight 58

# Run tests
pytest tests/ -v
```

### Run Tracking

```bash
# Basic usage (default: camera 0, weight 70kg)
python -m activity_intelligence.app.cli --camera

# Another exercise: push-up (default), squat, pull-up, crunch, plank or side-plank
python -m activity_intelligence.app.cli --camera --exercise squat

# Your own exercise files
python -m activity_intelligence.app.cli --camera --exercise-dir my-exercises --exercise curl

# With custom weight
python -m activity_intelligence.app.cli --camera --weight 75.5

# With different camera
python -m activity_intelligence.app.cli --camera --camera-index 1

# Verbose logging for debugging
python -m activity_intelligence.app.cli --camera --verbose

# Limit to N frames (for testing)
python -m activity_intelligence.app.cli --camera --max-frames 300

# Keep sessions outside the repository
python -m activity_intelligence.app.cli --camera --db ~/pushups.db

# Also save the raw camera video (no audio) to a folder
python -m activity_intelligence.app.cli --camera --db ~/pushups.db --record ~/pushup-recordings
```

After installing, `activity-intelligence` works in place of `python -m activity_intelligence.app.cli`.

Use `--db`: the default, `activity_intelligence.db`, is a file tracked by Git in this repository. Keep recordings out of the repository too.

**Camera position:** 2–3 metres away, from the side or a slight diagonal, with your head to your ankles in frame.

- **Push-ups:** hands on the floor. With them raised on kettlebells or handles, reps are not counted.
- **Pull-ups:** from the front or back, with your hands, shoulders and hips in frame the whole time. A pull-up counts when your elbows bend to about a right angle and your shoulders come up close to your hands.
- **Crunches:** from the side, with the camera low, your knees bent and your feet still. Very gentle crunches are not counted.
- **Side planks:** facing the camera, with both shoulders in frame. The limits come from very little footage so far, so check the time with a stopwatch.
- Only one person should be in view.

**macOS:** the first run asks for camera access and then exits. Allow it, then run the command again.

### Test a video

A web page on your computer for seeing why a video's reps were or were not counted:

```bash
python -m activity_intelligence.devtools.server
```

Open the address it prints and upload a video. It shows the video with the skeleton, a timeline of counted and missed reps, and graphs of the angles against the limits in the exercise file. Changing the exercise reruns the rules without reading the video again. Under **Edit the exercise file** you can change limits or states, try them on the video, and compare the counts with the saved file. Built-in files are never changed: save your copy under a new name, and it goes to `~/scardule-tester/exercises`. The app can use it with `--exercise-dir ~/scardule-tester/exercises --exercise <name>`.

Under **Scores**, enter the true count for each video once (reps done, or seconds held). **Score all videos** then compares every video with it, shows what it was last time, and, if you have edited an exercise without saving, what your changes would give. Holds match within 1 second.

Videos and their pictures are copied to `~/scardule-tester` (change with `--folder`); delete folders there to free space. Nothing is sent anywhere.

Videos saved with `--record` state 30 frames per second even when the camera delivered fewer. For correct times, enter the real rate: the number of frames divided by the seconds the session ran.

### Controls

- **`q`**: Quit application
- **`r`**: Reset rep counter and start new session

Click the video window first, so that it receives the key press.

### Example Output

```
============================================================
SESSION SUMMARY
============================================================
Session ID:              a1b2c3d4-e5f6-7890-abcd-ef1234567890
Total Reps:             15
Valid Reps:             15
Total Duration:         45.32 seconds
Average Rep Duration:   3.02 seconds
Estimated Calories:     7.05 kcal
============================================================
```

## Development

### Code Quality

```bash
# Lint (ruff check)
make lint

# Auto-format
make format

# Type checking
make typecheck

# All quality checks
make lint && make typecheck
```

### Testing

```bash
# Run all tests
make test

# Run with coverage
make test-cov

# Run specific test file
pytest tests/unit/test_angles.py -v
```

### Project Structure

- **src/**: Main source code (src-layout pattern)
- **tests/**: Unit tests, including the camera loop with a fake camera
- **docs/**: Architecture documentation and ADRs
- **pyproject.toml**: Build, dependencies, and tool config
- **.pre-commit-config.yaml**: Pre-commit hooks

## Configuration

Use the command-line options; run with `--help` to list them.

`.env.example` describes planned settings. The app does not read `.env` files yet, so changing one has no effect.

## Technology Stack

- **Pose Estimation**: [MediaPipe](https://mediapipe.dev/)
- **Computer Vision**: [OpenCV](https://opencv.org/)
- **Database**: SQLite (lightweight, zero-setup)
- **Linting/Formatting**: [Ruff](https://github.com/astral-sh/ruff)
- **Type Checking**: [MyPy](https://www.mypy-lang.org/)
- **Testing**: [PyTest](https://pytest.org/)
- **Security**: [Bandit](https://bandit.readthedocs.io/), [pip-audit](https://github.com/pypa/pip-audit)

See [docs/decisions/adr-0001-tech-stack.md](docs/decisions/adr-0001-tech-stack.md) for rationale.

## Module Overview

### `core/types.py`
Core data classes:
- `Landmark`: 3D joint position with confidence
- `PoseResult`: Pose for a frame: image landmarks for drawing, world landmarks for measuring angles
- `RepEvent`: Completed rep with metadata

### `pose/`
Pose estimation abstraction:
- `PoseEstimator`: Abstract interface
- `MediaPipePoseEstimator`: Concrete implementation
- `angles.py`: Pure angle computation functions, using the more visible side of the body

### `tracking/`
Rep counting orchestration:
- `definition.py`: Loads and checks exercise files
- `measurements.py`: Angles, slopes, distances and coordinates from a pose
- `state_machine.py`: Follows a person through the states and counts reps

### `exercises/`
Selectable exercises:
- `definitions/`: One `.yaml` file per rep-based exercise
- `state_exercise.py`: Runs any of those files
- `hold_exercise.py`, `hold_timer.py`: Timed holds loaded from YAML (`definitions/plank.yaml`, `definitions/side-plank.yaml`)
- `registry.py`: Finds an exercise by name

### `metrics/`
Energy expenditure:
- `calories.py`: MET-based calorie estimation (8 METs for push-ups)

### `storage/`
Persistence:
- `db.py`: SQLite schema and low-level operations
- `repo.py`: High-level repository interface

### `app/`
Application wiring:
- `cli.py`: Command-line entry point
- `camera_loop.py`: Main real-time loop

### `ui/`
Visualization (no business logic):
- `overlay.py`: OpenCV frame rendering

## Exercises and States

Each rep-based exercise is a `.yaml` file that lists its states: what the pose must look like, how long it must last, and which state comes before and after. A rep counts only after every state was passed in order, with good form. Push-ups:

```
top → lowering → bottom → rising → top (rep counted)
```

To create an exercise or change a built-in one, see [Creating an exercise](docs/creating-exercises.md).

## Calorie Estimation

Uses standard MET (Metabolic Equivalent) formula:

$$\text{Calories (kcal)} = \text{METs} \times \text{Weight (kg)} \times \text{Duration (hours)}$$

**Assumptions:**
- Push-ups: **8 METs** (vigorous intensity)
- Duration is the sum of the counted reps, not the whole session
- Formula applies to male/female equally (conservative estimate)
- Actual burn varies by: age, fitness level, effort intensity, ambient conditions
- A rough approximation that has not been validated; not medical grade

**Example:** 70 kg user, 50 reps × 3 sec = 150 sec:
- Duration: 150 / 3600 = 0.0417 hours
- Calories: 8 × 70 × 0.0417 = **23.3 kcal**

## Testing

Unit tests mock pose results to avoid camera dependency:

```bash
# Run unit tests only
pytest tests/unit -v

# Run with coverage
pytest tests/ --cov=src/activity_intelligence --cov-report=term-missing
```

Example test structure:
```python
def test_compute_left_elbow_angle():
    """Test elbow angle computation."""
    shoulder = Landmark(x=0.0, y=0.0, z=0.0, confidence=1.0)
    elbow = Landmark(x=0.2, y=0.3, z=0.0, confidence=1.0)
    wrist = Landmark(x=0.4, y=0.3, z=0.0, confidence=1.0)
    
    angle = compute_joint_angle(shoulder, elbow, wrist)
    assert 0 <= angle <= 180
```

## CI/CD

GitHub Actions workflow:
- Runs on pushes and pull requests to `main` and `develop`
- Linting and formatting (ruff), type checking (mypy), tests, security audit, build
- The audit step checks its own tools only, not this app's dependencies
- See `.github/workflows/ci.yml`

## Future Enhancements

More exercises come first:
- [Selectable exercise modes](https://github.com/vlykamol/scardule/issues/2), then [pull-ups](https://github.com/vlykamol/scardule/issues/3), [plank](https://github.com/vlykamol/scardule/issues/4), [side plank](https://github.com/vlykamol/scardule/issues/5) and [crunches](https://github.com/vlykamol/scardule/issues/6)

Ideas, not scheduled:
- **MoveNet Integration**: Alternative pose estimation (faster, lighter)
- **Form Analytics**: Detailed form breakdown by rep phase
- **Progress Tracking**: Historical data visualization
- **Audio Feedback**: Real-time coaching cues
- **Workout Programs**: Pre-designed rep/set plans
- **REST API**: Web dashboard integration
- **Mobile App**: iOS/Android companion

## Troubleshooting

### Camera not detected
```bash
# Check available cameras
python -m activity_intelligence.app.cli --camera --camera-index 1
```

### Low pose confidence
- Ensure good lighting
- Keep your whole body in frame; hidden knees or ankles lower the score
- Check camera resolution (1280x720+ recommended)

### High CPU usage
- There is no command-line option for this yet. Lower `model_complexity` to 0 where `app/factory.py` creates the pose estimator
- `--fps` does not help: it only sets the playback speed of recorded videos

### Miscounting reps
- Check the log for "Rep missed", which gives the reason
- Bend your elbows below 110° and straighten your arms fully at the top
- Record the session with `--record`, compare the video with the count, and adjust the limits as described in [Creating an exercise](docs/creating-exercises.md#choosing-the-limits)

## License

MIT License - see [LICENSE](LICENSE) file.

## Contributing

Contributions welcome! Please:
1. Fork repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Make changes, run `make format`, and ensure `make lint && make typecheck && make test` pass
4. Commit: `git commit -m 'Add amazing feature'`
5. Push: `git push origin feature/amazing-feature`
6. Open Pull Request

## Contact

Questions or ideas? Open an [Issue](https://github.com/vlykamol/scardule/issues).

---

**Built with ❤️ for fitness enthusiasts and engineers**
