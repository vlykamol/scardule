# Activity Intelligence

**Camera-based push-up tracking using pose estimation**

A production-grade MVP for real-time push-up repetition counting and form correction using MediaPipe pose estimation.

> 📚 **Documentation Hub**: Start at [`docs/INDEX.md`](docs/INDEX.md) for complete documentation and guides  
> 📊 **Project Status**: See [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) for current status and roadmap  
> 🏗️ **Architecture**: Review [`docs/architecture.md`](docs/architecture.md) for system design

## Features

- 📹 **Real-time Pose Estimation**: Uses MediaPipe for efficient body pose detection
- 🔄 **Intelligent Rep Counting**: Finite State Machine for accurate rep detection based on elbow angle
- 💪 **Posture Validation**: Checks for common form errors (sagging hips, bent back)
- 📊 **Calorie Estimation**: MET-based energy expenditure calculation
- 💾 **Session Persistence**: SQLite database for storing sessions and rep events
- 🎨 **Real-time Overlay**: OpenCV-based visualization with rep count, feedback, and skeleton
- ⚡ **Production-Ready**: Type-safe, tested, linted, well-documented

## Architecture

```
src/activity_intelligence/
├── core/              # Shared types (Landmark, PoseResult, RepEvent, TrackingState)
├── pose/              # Pose estimation (MediaPipe interface + implementation)
├── tracking/          # Rep counting (FSM, posture checks, orchestration)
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
git clone https://github.com/yourusername/activity-intelligence.git
cd activity-intelligence

# Create virtual environment (recommended)
python -m venv venv

# Activate venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install project with dev dependencies
make install
```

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

# With custom weight
python -m activity_intelligence.app.cli --camera --weight 75.5

# With different camera
python -m activity_intelligence.app.cli --camera --camera-index 1

# Verbose logging for debugging
python -m activity_intelligence.app.cli --camera --verbose

# Limit to N frames (for testing)
python -m activity_intelligence.app.cli --camera --max-frames 300
```

### Controls

- **`q`**: Quit application
- **`r`**: Reset rep counter and start new session
- **`ESC`**: Close window

### Example Output

```
============================================================
SESSION SUMMARY
============================================================
Session ID:              a1b2c3d4-e5f6-7890-abcd-ef1234567890
Total Reps:             15
Valid Reps:             14
Total Duration:         45.32 seconds
Average Rep Duration:   3.02 seconds
Estimated Calories:     4.73 kcal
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
- **tests/**: Unit and integration tests
- **docs/**: Architecture documentation and ADRs
- **pyproject.toml**: Build, dependencies, and tool config
- **.pre-commit-config.yaml**: Pre-commit hooks

## Configuration

Copy `.env.example` to `.env` and adjust settings:

```bash
cp .env.example .env
```

Key settings:
- `CAMERA_INDEX`: Camera device to use (0 = default)
- `USER_WEIGHT_KG`: User body weight for calorie estimation
- `DB_PATH`: SQLite database location
- `POSE_MODEL_COMPLEXITY`: 0 (lite), 1 (balanced), 2 (accurate)
- `LOG_LEVEL`: DEBUG, INFO, WARNING, ERROR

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
- `PoseResult`: Complete pose estimation for a frame
- `RepEvent`: Completed rep with metadata
- `TrackingState`: FSM states for rep counting

### `pose/`
Pose estimation abstraction:
- `PoseEstimator`: Abstract interface
- `MediaPipePoseEstimator`: Concrete implementation
- `angles.py`: Pure angle computation functions

### `tracking/`
Rep counting orchestration:
- `fsm.py`: Finite State Machine (states: IDLE, LOWERING, BOTTOM, RISING, TOP, POSTURE_ERROR)
- `posture.py`: Posture validation (hip angle checks, etc.)
- `rep_counter.py`: High-level orchestrator combining FSM + posture

### `metrics/`
Energy expenditure:
- `calories.py`: MET-based calorie estimation (8 MET for push-ups)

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

## Finite State Machine (FSM)

Push-up rep counting uses a state machine with transitions based on elbow angle:

```
         IDLE
          ↓ (elbow > 60°)
      LOWERING
          ↓ (elbow > 100°)
       BOTTOM
          ↓ (elbow < 60°)
       RISING
          ↓ (elbow < 30°)
        TOP
          ↓ (elbow > 60°)
      LOWERING (next rep)

+ POSTURE_ERROR state (any state → posture invalid)
```

Thresholds (configurable in `tracking/fsm.py`):
- `ELBOW_TOP_THRESHOLD = 30°`: Arms nearly straight
- `ELBOW_TRANSITION_THRESHOLD = 60°`: State change trigger
- `ELBOW_BOTTOM_THRESHOLD = 100°`: Elbows bent significantly

## Calorie Estimation

Uses standard MET (Metabolic Equivalent) formula:

$$\text{Calories (kcal)} = \text{METs} \times \text{Weight (kg)} \times \text{Duration (hours)}$$

**Assumptions:**
- Push-ups: **8 METs** (moderate intensity)
- Formula applies to male/female equally (conservative estimate)
- Actual burn varies by: age, fitness level, effort intensity, ambient conditions
- For MVP: reasonable approximation for feedback; not medical grade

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
- Runs on every push and PR
- Linting (ruff), type checking (mypy), tests, security audit
- See `.github/workflows/ci.yml`

## Future Enhancements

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
- Move closer to camera
- Reduce `POSE_MODEL_COMPLEXITY` to 0 for faster, lighter detection
- Check camera resolution (1280x720+ recommended)

### High CPU usage
- Reduce frame resolution
- Use `POSE_MODEL_COMPLEXITY=0` (lite model)
- Reduce target FPS

### Miscounting reps
- Check posture feedback (may be flagging invalid form)
- Verify elbow angle thresholds match your arm length
- Check logs: `--verbose` flag for debugging

## License

MIT License - see [LICENSE](LICENSE) file.

## Contributing

Contributions welcome! Please:
1. Fork repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Make changes (ensure `make lint && make typecheck && make test` pass)
4. Commit: `git commit -m 'Add amazing feature'`
5. Push: `git push origin feature/amazing-feature`
6. Open Pull Request

## Contact

Questions or ideas? Open an [Issue](https://github.com/yourusername/activity-intelligence/issues).

---

**Built with ❤️ for fitness enthusiasts and engineers**
