# ADR-0001: Technology Stack Selection

## Context

Activity Intelligence is a camera-based push-up tracking MVP targeting real-time performance, ease of development, and maintainability. We needed to select:

1. **Pose Estimation Library**
2. **Database Solution**
3. **Project Structure**
4. **Code Quality Tooling**

## Decision

### 1. Pose Estimation: MediaPipe (with MoveNet as future option)

**Selected**: MediaPipe Pose

**Alternatives Considered**:
- OpenPose: Accurate but heavy, requires CUDA setup, complex build
- MoveNet: Fast, lightweight, but less accurate; reserved for future optimization
- Custom ML model: High development cost, no real advantage for MVP

**Rationale**:
- ✅ **Production-ready**: Used in industry (Google, etc.)
- ✅ **Accuracy**: Sufficient for push-up form analysis
- ✅ **Easy integration**: One `pip install`, clean Python API
- ✅ **Real-time**: ~25-30ms per frame (modern hardware)
- ✅ **Cross-platform**: Linux, macOS, Windows
- ✅ **Extendable**: Interface allows swapping MoveNet later for mobile

**Trade-offs**:
- ⚠️ Heavier than MoveNet (~200MB vs ~10MB)
- ⚠️ GPU preferred but not required
- Mitigation: Will implement MoveNet variant if needed for deployment

### 2. Database: SQLite

**Selected**: SQLite 3 (via standard library `sqlite3`)

**Alternatives Considered**:
- PostgreSQL: Overkill for MVP, requires server setup
- MongoDB: No-SQL unnecessary; relational schema natural for reps/sessions
- JSON files: No ACID, poor concurrent access
- In-memory (dict): No persistence across sessions

**Rationale**:
- ✅ **Zero setup**: File-based, no server needed
- ✅ **ACID compliance**: Transactions protect data integrity
- ✅ **Schema flexibility**: Easy migrations for future features
- ✅ **Sufficient performance**: Scales to millions of reps
- ✅ **Standard library**: No external dependency
- ✅ **Portable**: Single .db file, easy backup/transfer

**Trade-offs**:
- ⚠️ Single-process writes (not bottleneck for MVP)
- ⚠️ Not suitable for distributed architecture (OK for MVP)
- Mitigation: Can migrate to PostgreSQL if scaling needed

**Future**: If multi-user or cloud deployment needed, PostgreSQL straightforward swap.

### 3. Project Structure: src-layout

**Selected**: src-layout (`src/activity_intelligence/...`)

**Alternatives Considered**:
- Flat layout (`activity_intelligence/...` at root)
- namespace packages

**Rationale**:
- ✅ **Separation of concerns**: Source code isolated from tests, docs, config
- ✅ **Prevent import mistakes**: Accidental local imports avoided
- ✅ **Industry standard**: PyPA, pip, setuptools, all major projects use it
- ✅ **Testing clarity**: Tests obviously external, not shipped with package
- ✅ **Scalability**: Easy to add multiple packages if needed (e.g., `activity_ml`, `activity_web`)

**Trade-offs**:
- ⚠️ Slightly more complex package setup
- Mitigation: Documented in README, Makefile abstracts commands

**Source**: https://packaging.python.org/en/latest/layout/

### 4. Code Quality: ruff + mypy + pytest

**Selected**:
- **Linting/Formatting**: Ruff (fast, zero-config Rust-based linter)
- **Type Checking**: MyPy (static type checker)
- **Testing**: PyTest (flexible, powerful test framework)

**Alternatives Considered**:
- Linting: Black/flake8 combo; Pylint; Ruff
- Type Checking: Pyright; Pyre
- Testing: unittest; nose; tox

**Rationale**:

**Ruff**:
- ✅ **Speed**: 100-1000x faster than flake8 (Rust implementation)
- ✅ **Modern**: Single tool for lint + format (vs Black + flake8)
- ✅ **Compatible**: Drop-in replacement for flake8/Black
- ✅ **Active**: Rapidly improving, backed by Astral
- 📊 Growing industry adoption

**MyPy**:
- ✅ **Maturity**: Stable, widely adopted
- ✅ **Gradual typing**: Optional; errors don't block CI
- ✅ **IDE integration**: Works seamlessly with VS Code/PyCharm
- ✅ **Catches bugs**: ~15% of runtime errors preventable with types

**PyTest**:
- ✅ **Simplicity**: Minimal boilerplate vs unittest
- ✅ **Flexibility**: Fixtures, parametrization, plugins
- ✅ **Coverage integration**: Easy pytest-cov integration
- ✅ **Assertions**: Native Python asserts (vs TestCase methods)

**Trade-offs**:
- MyPy requires discipline (gradual adoption OK)
- Mitigation: Document typing best practices, examples

### 5. Security & Audit Tools

**Selected**:
- **Bandit**: Security issue scanner
- **pip-audit**: Dependency vulnerability check

**Rationale**:
- Lightweight, low false positives
- Integrated into CI/CD (GitHub Actions)
- Catch dependency CVEs early

## Consequences

### Positive
✅ Fast iteration (MediaPipe + SQLite = minimal boilerplate)
✅ Type-safe development (MyPy catches errors early)
✅ Professional code quality (Ruff automates formatting)
✅ Testable architecture (pytest, mocking, fixtures)
✅ Extensible design (PoseEstimator interface for MoveNet swap)
✅ Production-ready (security scanning, CI/CD)

### Negative
⚠️ MediaPipe dependency larger than alternatives (manageable for MVP)
⚠️ SQLite has write concurrency limits (irrelevant for single-user MVP)
⚠️ Type checking requires discipline (can relax gradually)

## Future Decisions

1. **Pose Estimation Variant**: If deployment requires mobile/edge, implement MoveNet variant
   - No code changes needed; PoseEstimator interface allows swap
   
2. **Database Migration**: If multi-user cloud deployment needed
   - SQL schema already defined; migration to PostgreSQL straightforward
   
3. **API Server**: If web dashboard required
   - Use FastAPI (async, type hints native to Python)
   - Storage layer (repo) reusable without changes

## References

- [PyPA: Package Structure](https://packaging.python.org/en/latest/layout/)
- [Ruff Documentation](https://docs.astral.sh/ruff/)
- [MyPy Documentation](https://mypy.readthedocs.io/)
- [MediaPipe Pose](https://mediapipe.dev/solutions/pose)
- [SQLite](https://www.sqlite.org/)

---

**Status**: Accepted
**Date**: 2026-02-24
**Author**: Activity Intelligence Team
