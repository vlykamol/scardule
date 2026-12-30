# Changelog - v0.1.0

**Started**: February 24, 2026
**Status**: In development; not released or tagged
**Python**: 3.10–3.12

> **Corrected December 30, 2026.** The original version claimed production readiness, 45+ tests, 95% coverage and testing on several platforms and cameras. Those claims were not supported and have been removed. See [Project Status](../../PROJECT_STATUS.md) for current results.

---

## Changes since the initial version (December 30, 2026)

### Fixed
- Push-ups are now counted. The elbow thresholds were inverted, and averaging both arms failed on diagonal views
- Angles use MediaPipe's world landmarks on the more visible side of the body
- Each rep is saved once, instead of again on every frame
- The built package includes all modules (it contained 1 of 21 Python files)
- Lint, format, type and security failures in CI

### Changed
- Thresholds are 150° (top), 120° (transition) and 110° (bottom)
- `max_depth` stores the smallest elbow angle of a rep, so lower means deeper
- `mediapipe` is pinned to 0.10.21, and Python is limited to 3.10–3.12

### Added
- `--record DIR` saves the raw camera video
- The log says why tracking pauses

---

## ✨ New Features

### Core Push-up Tracking
- **Real-time Rep Counting**: Finite State Machine (FSM) with 6 states based on elbow angle thresholds
  - States: IDLE, LOWERING, BOTTOM, RISING, TOP, POSTURE_ERROR
  - Thresholds: see "Changed" above

- **Posture Validation**: Real-time form checking with user feedback
  - Hip angle validation (sagging detection at <140°)
  - Confidence-based validity scoring
  - User-facing feedback messages ("Good form!" / "Hips sagging...")

- **MediaPipe Pose Estimation**: Pose detection
  - Normalized landmarks (0.0-1.0 range)
  - 12 body landmarks (shoulders, elbows, wrists, hips, knees, ankles)
  - Confidence scoring per landmark
  - Swappable interface for future alternatives (MoveNet, OpenPose)

### Energy Expenditure & Metrics
- **MET-Based Calorie Estimation**: Rough estimate from a standard formula
  - Formula: Calories = METs × Weight(kg) × Duration(hours)
  - Default: 8 METs for push-ups (vigorous intensity)
  - Documented assumptions (varies by age, fitness, intensity)
  - Example: 70kg user, 150sec → ~23.33 kcal

### Data Persistence
- **SQLite Database**: Zero-setup ACID-compliant persistence
  - Schema: sessions table (session metadata) + rep_events table (per-rep data)
  - Indexes on session_id for performance
  - Foreign keys declared (SQLite does not enforce them by default, and the app does not turn that on)
  - Repository pattern for clean API (high-level abstraction)

### User Interface & Visualization
- **Real-time OpenCV Overlay**: Frame-by-frame rendering
  - Pose skeleton visualization (joints + connections)
  - Rep count display (top-left)
  - Feedback messages with color coding (green = valid, red = invalid)
  - FSM state indicator (top-right)
  - Real-time FPS counter (bottom-right)
  - Pose confidence visualization

- **CLI Interface**: Command-line argument parsing with argparse
  - Arguments: `--camera`, `--weight`, `--camera-index`, `--db`, `--fps`, `--max-frames`, `--record`, `--verbose`
  - Entry point: `python -m activity_intelligence.app.cli --camera`
  - Session summary output (rep count, duration, calories)
  - Controls: q (quit), r (reset)

### Code Quality
- **Type Safety**: MyPy type checking throughout
  - Type hints on all public functions
  - Gradual adoption strategy for legacy code
  - Pre-commit configuration (`pre-commit` must be installed separately)

- **Comprehensive Testing**: 35 unit tests
  - test_angles.py: Angle computation (straight, right, acute, degenerate cases)
  - test_fsm.py: FSM transitions (complete rep cycles, posture errors, resets)
  - test_calories.py: MET calculations (edge cases, activity intensity)
  - No camera required for tests

- **Code Quality Tooling**:
  - **Ruff**: Linting (E, W, F, I, C, B, A rules) + auto-formatting
  - **MyPy**: Type checking with gradual adoption
  - **Bandit**: Security issue scanning
  - **pip-audit**: Dependency vulnerability scanning

- **CI/CD Pipeline**: GitHub Actions workflow
  - Jobs: lint, format check, typecheck, test, security audit, build
  - Triggers: push to main/develop, pull requests

### Documentation & Onboarding
- **Architecture Documentation**: Detailed system design
  - Module boundaries and responsibilities (7 modules)
  - Data flow diagrams
  - Design patterns (FSM, Repository, Interface, Separation of Concerns)
  - Performance considerations
  - Error handling strategy

- **Architecture Decision Records (ADR)**: Tech rationale documented
  - ADR-0001: Tech stack (MediaPipe vs OpenPose/MoveNet, SQLite vs PostgreSQL, etc.)
  - Covers alternatives considered and trade-offs
  - Documents future decision points

- **README & Quick Start**: Project documentation
  - Feature overview
  - Installation instructions
  - Usage examples with CLI arguments
  - Troubleshooting guide
  - Technology stack explanation
  - Contributing guidelines

- **Module-Level Documentation**:
  - Docstrings for all modules and classes
  - Type hints as documentation
  - Inline comments for complex logic
  - Usage examples in README

---

## 🐛 Bug Fixes

- See "Fixed" above

---

## ⚡ Enhancements

### Architecture
- **Modular Design**: 7 independent modules with clear separation of concerns
  - core: Shared types (Landmark, PoseResult, RepEvent, TrackingState)
  - pose: Pose estimation abstraction + MediaPipe implementation
  - tracking: FSM, posture checking, orchestration
  - metrics: MET-based calorie calculation
  - storage: SQLite persistence + repository pattern
  - app: CLI + camera loop orchestration
  - ui: OpenCV renderer (no business logic)

- **Pattern-Based Design**:
  - **Repository Pattern**: High-level SessionRepository wrapping low-level SessionDatabase
  - **Interface Pattern**: Abstract PoseEstimator for pluggable implementations
  - **FSM Pattern**: 6-state machine for rep counting
  - **Separation of Concerns**: UI, storage, metrics, tracking all independent

### Testability
- **Mocked Fixtures**: conftest.py provides sample landmarks + pose results
- **Pure Functions**: Angle computation, calorie estimation (no side effects)
- **Dependency Injection**: Components accept dependencies (testable)
- **No Camera Needed**: Tests use synthetic poses, a fake camera and a temporary database

### Performance
- **Efficient FSM**: O(1) state transitions
- **Indexed Queries**: SQLite indices on session_id

---

## 📚 Documentation

### Added
- `README.md`: Main documentation (features, quick start, troubleshooting, stack)
- `docs/architecture.md`: Detailed system design + data flow
- `docs/decisions/adr-0001-tech-stack.md`: Tech decisions + rationale
- Module-level docstrings and type hints throughout

### Format
- Markdown (machine-readable, version-controllable)
- Clear structure with headers, tables, code blocks
- Links for cross-referencing
- Examples for key concepts

---

## 🔄 Dependency Updates

| Package | Version | Purpose | License |
|---------|---------|---------|---------|
| opencv-python | ≥4.8.0 | Computer vision, overlay rendering | Apache 2.0 |
| mediapipe | 0.10.21 | Pose estimation inference | Apache 2.0 |
| numpy | ≥1.24.0 | Numerical computing, vector math | BSD |
| pytest | ≥7.4.0 | Unit testing framework | MIT |
| pytest-cov | ≥4.1.0 | Test coverage reporting | MIT |
| ruff | ≥0.0.280 | Lint + format | MIT |
| mypy | ≥1.4.0 | Type checking | MIT |
| bandit | ≥1.7.5 | Security scanning | Apache 2.0 |
| pip-audit | ≥2.6.0 | Dependency audit | MIT |

---

## 🗑️ Deprecations

- (None) - Initial release

---

## 🔒 Security

### Measures Implemented
- ✅ No hardcoded secrets
- ✅ Input validation (pose confidence thresholds)
- ⚠️ pip-audit in CI checks its own tools, not the app's dependencies
- ✅ Security scanning (Bandit in CI/CD)
- ✅ Type safety (MyPy catching type errors)

### Vulnerabilities
- A scan flagged `protobuf` 4.25.9 and `pillow` 13.0.0; see [Project Status](../../PROJECT_STATUS.md#known-limitations)

---

## 🎯 Known Issues

See [Known limitations](../../PROJECT_STATUS.md#known-limitations).

---

## Installation

See the [README](../../../README.md#installation).

---

## Related Documents

- [HIGHLIGHTS.md](HIGHLIGHTS.md) - Short summary
- [Versioning](../../VERSIONING.md)
- [Architecture](../../architecture.md)
