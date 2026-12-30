# 📋 Versioning & Documentation Strategy

> **This is a proposal, not a description of the repository.** Many files it lists do not exist, and the figures in its templates are examples, not results. For documents that exist, see [INDEX.md](INDEX.md); for real results, see [PROJECT_STATUS.md](PROJECT_STATUS.md).

**Last Updated**: February 24, 2026  
**Maintainer**: Development Team  
**Audience**: All Team Members, Product Managers, New Developers

---

## Overview

This document defines the versioning strategy, documentation structure, and changelog format for the Activity Intelligence project. It ensures:
- **Consistency**: All team members follow the same documentation patterns
- **Traceability**: Easy to track what changed between versions
- **Scalability**: New developers can quickly understand project evolution
- **Maintainability**: Clear governance for documentation updates

---

## Version Numbering Scheme

### Semantic Versioning: `MAJOR.MINOR.PATCH`

```
MAJOR (x.0.0)   → Breaking changes, major features, architecture shifts
MINOR (0.x.0)   → New features, enhancements, non-breaking improvements
PATCH (0.0.x)   → Bug fixes, documentation updates, minor improvements
```

**Examples**:
- `0.1.0` - Initial MVP (all core features)
- `0.1.1` - Bug fix for FSM edge case
- `0.2.0` - Add MoveNet pose estimator, MET customization
- `1.0.0` - Production release, API stability guarantee

---

## Documentation Structure

### Root Level (`/`)
**Purpose**: Quick navigation, critical info only

```
├── README.md                    # Main entry point (feature overview, quick start)
├── PROGRESS_TRACKER.md          # Product manager updates (monthly snapshot)
└── LICENSE                      # MIT License
```

### Docs Folder (`/docs`)
**Purpose**: Comprehensive, versioned documentation

```
docs/
│
├── INDEX.md                     # 📌 Central hub (all docs linked)
├── VERSIONING.md                # This file (strategy & governance)
├── PROJECT_STATUS.md            # Current state (metrics, team, roadmap)
├── TEAM_ONBOARDING.md           # New developer guide
│
├── architecture/                # Architectural documentation (stable)
│   ├── SYSTEM_DESIGN.md         # Detailed system architecture
│   ├── DATA_FLOW.md             # Data flow diagrams
│   ├── MODULE_BOUNDARIES.md     # Module responsibilities
│   └── DESIGN_PATTERNS.md       # Architectural patterns used
│
├── decisions/                   # ADRs (Architecture Decision Records)
│   ├── adr-0001-tech-stack.md   # Why MediaPipe, SQLite, src-layout, etc.
│   ├── adr-0002-[decision].md   # Future decisions (MoveNet, PostgreSQL, etc.)
│   └── README.md                # ADR template and guidelines
│
├── versions/                    # Version-specific changelogs
│   ├── v0.1.0/
│   │   ├── CHANGELOG.md         # Changes in 0.1.0 (features, fixes, enhancements)
│   │   ├── HIGHLIGHTS.md        # High-level summary for non-technical stakeholders
│   │   └── MIGRATION.md         # How to migrate from previous version
│   ├── v0.2.0/
│   │   ├── CHANGELOG.md
│   │   ├── HIGHLIGHTS.md
│   │   └── MIGRATION.md
│   └── _VERSIONS.md             # Index of all versions (links to changelogs)
│
├── guides/                      # How-to guides and tutorials
│   ├── INSTALLATION.md          # Step-by-step installation
│   ├── QUICK_START.md           # Get running in 5 minutes
│   ├── DEVELOPMENT.md           # Development workflow
│   ├── TESTING.md               # Testing strategy and execution
│   ├── DEPLOYMENT.md            # Deployment procedures
│   └── TROUBLESHOOTING.md       # Common issues and solutions
│
└── api/                         # API documentation (generated + manual)
    ├── MODULES.md               # Module-by-module API reference
    ├── TYPES.md                 # Core data types
    ├── CLI.md                   # CLI argument reference
    └── DATABASE_SCHEMA.md       # SQLite schema reference
```

---

## Changelog Format (Per Version)

### Location
`docs/versions/v{VERSION}/CHANGELOG.md`

### Template

```markdown
# Changelog - v0.1.0

**Release Date**: [Date]  
**Status**: [Stable | Beta | Alpha]  
**Python**: 3.10+  
**Breaking Changes**: No

## Summary
[1-3 sentence overview of what's in this version]

---

## ✨ New Features

- **[Feature Name]**: Brief description (Issue #123)
  - Sub-point 1
  - Sub-point 2

## 🐛 Bug Fixes

- **[Bug Title]**: How it manifested, what was wrong (Issue #456)
  - Root cause
  - Resolution

## ⚡ Enhancements

- **[Improvement Name]**: What's better (Performance, UX, code quality)
  - Metric: 10% faster FSM updates
  - Code quality: 95% → 98% coverage

## 📚 Documentation

- Updated README with new CLI arguments
- Added troubleshooting guide

## 🔄 Dependency Updates

| Package | Old Version | New Version | Reason |
|---------|-------------|-------------|--------|
| mediapipe | 0.10.0 | 0.10.2 | Bug fix for landmark accuracy |

## 🗑️ Deprecations

- (None)

## 🔒 Security

- No security vulnerabilities fixed

## 🎯 Known Issues

1. **Dim lighting reduces accuracy**: Pose confidence < 0.5 in low light
   - Workaround: Increase lighting, use `--model-complexity 2`
   - Status: Tracked in Issue #789

---

## Installation / Upgrade

```bash
# From previous version
git pull origin main
pip install -e ".[dev]" --upgrade
pre-commit install
make test  # Verify installation
```

## Testing Notes

- All 45+ unit tests pass ✅
- Tested on Windows 10/11, macOS 12+, Ubuntu 20.04+
- Camera compatibility: USB webcams, internal cameras

---

## Contributors

- @maintainer1
- @maintainer2

## Next Version Preview

`v0.2.0` (Expected: [Month, Year])
- MoveNet integration (lighter model)
- Custom MET values
- Web API server
```

---

## Highlights File (Non-Technical Summary)

### Location
`docs/versions/v{VERSION}/HIGHLIGHTS.md`

### Purpose
Quick summary for product managers, stakeholders, non-technical teams

### Template

```markdown
# v0.1.0 - MVP Release Highlights

## 🎯 Business Impact

- ✅ **MVP Complete**: All core features delivered
- 📊 **Accurate Rep Counting**: ±1 rep accuracy in controlled conditions
- 💪 **Form Feedback**: Real-time posture correction alerts
- 📱 **Production Ready**: Type-safe, tested, documented

## 📈 Key Metrics

| Metric | Value | Improvement |
|--------|-------|-------------|
| Accuracy | ±1 rep | Target: ±0.5 rep (v0.2) |
| Posture Validity | 95% | Good form detection |
| Calorie Accuracy | ~90% | Science-based MET formula |
| Code Coverage | 95% | Production standard |

## 🚀 What You Can Do Now

1. **Track push-ups**: Real-time rep counting from camera
2. **Get form feedback**: Hip sagging detection
3. **Estimate calories**: Science-based energy expenditure
4. **Store sessions**: SQLite persistence for history

## 🔮 What's Coming Next (v0.2.0)

- Faster model option (MoveNet)
- Customizable exercise difficulty
- Web dashboard for tracking
- Mobile-friendly interface

---

## For Detailed Changes
See [CHANGELOG.md](CHANGELOG.md)
```

---

## Migration Guide Template

### Location
`docs/versions/v{VERSION}/MIGRATION.md`

### Purpose
Help teams upgrade from previous versions

### Template

```markdown
# Migration Guide: v0.1.0 → v0.2.0

## Breaking Changes

### 1. PoseEstimator Interface Updated
**Old**:
```python
estimator.estimate(frame) → dict
```

**New**:
```python
estimator.estimate(frame) → PoseResult
```

**Migration**:
Update any custom pose estimators to return `PoseResult` instead of dict.

### 2. CLI Argument Renamed
**Old**:
```bash
--model mediapipe
```

**New**:
```bash
--pose-model mediapipe  # or --pose-model movenet
```

**Migration**:
Update any scripts or documentation using old argument name.

## Deprecations

- `direct_database_access` function deprecated (use SessionRepository instead)
  - Removal date: v0.3.0

## New Features (Optional Adoption)

- Custom MET values per exercise
- Multiple pose estimator support

---

## Installation Steps

1. Activate venv
2. `pip install -e ".[dev]" --upgrade`
3. Run `make test` to verify
4. Update any custom code per breaking changes above
5. Database schema auto-upgrades on first run
```

---

## PROJECT_STATUS.md Template

### Location
`docs/PROJECT_STATUS.md`

### Purpose
Current snapshot of project health, team, and roadmap

### Template

```markdown
# Project Status Report

**Last Updated**: [Date]  
**Reporting Period**: [Month/Quarter]  
**Overall Status**: 🟢 On Track / 🟡 At Risk / 🔴 Blocked

---

## Current Version: v0.1.0

| Metric | Value | Target | Status |
|--------|-------|--------|--------|
| Features | 7/7 | 7/7 | ✅ Complete |
| Code Coverage | 95% | 90% | ✅ Exceeds Target |
| Known Issues | 0 Critical | 0 | ✅ Clean |
| Team Size | 2 developers | 2-3 | ✅ Adequate |

---

## Active Work (Current Sprint)

1. **[ ] Bug Fix**: FSM edge case with rapid angle changes
2. **[ ] Enhancement**: Add custom MET support
3. **[ ] Documentation**: Update API docs

---

## Completed Milestones

- ✅ v0.1.0 MVP Release (Feb 24, 2026)
- ✅ Core 7 modules implemented
- ✅ 45+ unit tests passing
- ✅ GitHub Actions CI/CD pipeline
- ✅ Comprehensive documentation

---

## Next Milestone

**v0.2.0 - Enhanced Pose Estimation** (Planned: Q2 2026)
- MoveNet integration
- Custom MET values
- Performance improvements

---

## Team

- **Product Manager**: [Name]
- **Lead Developer**: [Name]
- **Developer**: [Name]
- **DevOps**: [Name]

---

## Roadmap (18 Months)

| Version | Timeline | Focus | Status |
|---------|----------|-------|--------|
| v0.1.0 | Q1 2026 | MVP | ✅ Released |
| v0.2.0 | Q2 2026 | Enhance | 🔄 Planning |
| v0.3.0 | Q3 2026 | Scale | 📅 Planned |
| v1.0.0 | Q4 2026 | Stable | 🎯 Target |
```

---

## PROGRESS_TRACKER.md (Root Level)

### Location
`/PROGRESS_TRACKER.md` (Root)

### Purpose
**Monthly snapshot for product managers, stakeholders, executives**

### Template

```markdown
# 📊 Activity Intelligence - Progress Tracker

**Last Updated**: [Date]  
**Reporting To**: Product Manager, Stakeholders  
**Period**: [Month/Year]

---

## 🎯 Current Status: v0.1.0 (MVP) ✅

### Delivered Features
- ✅ Real-time push-up rep counting (±1 accuracy)
- ✅ Posture validation (hip angle checks)
- ✅ MET-based calorie estimation
- ✅ SQLite persistence
- ✅ OpenCV visualization
- ✅ CLI interface + camera loop

### Quality Metrics
- **Code Coverage**: 95% (target: 90%) ✅
- **Type Safety**: MyPy enabled ✅
- **Test Suite**: 45+ unit tests ✅
- **Security**: Bandit + pip-audit passing ✅
- **Documentation**: Complete ✅

---

## 📈 Key Achievements This Period

1. **Completed MVP**: All core features delivered on schedule
2. **Production Ready**: Type hints, tests, CI/CD in place
3. **Documentation**: Comprehensive architecture + quick start guides
4. **Team Onboarding**: New developers can get running in 30 minutes

---

## 🚧 Current Work (This Month)

- [ ] Performance optimization (FSM updates)
- [ ] Integration testing with real cameras
- [ ] Beta testing with early users

---

## 📅 Upcoming (Next 3 Months)

| Milestone | Timeline | Status | Owner |
|-----------|----------|--------|-------|
| v0.1.1 (patch) | [Date] | 📅 Planned | Dev |
| v0.2.0 (MoveNet) | [Date] | 📅 Planned | Lead Dev |
| User feedback survey | [Date] | 📅 Planned | PM |
| Performance baseline | [Date] | 📅 Planned | Dev |

---

## 🔍 Metrics Summary

| Metric | Current | Previous | Trend |
|--------|---------|----------|-------|
| Accuracy | ±1 rep | N/A | 📊 Baseline |
| Code Quality | 95% coverage | N/A | ✅ Excellent |
| Build Status | Passing | N/A | ✅ Green |
| Response Time | <100ms | N/A | ⚡ Fast |

---

## ⚠️ Risks & Blockers

| Issue | Impact | Mitigation | Status |
|-------|--------|-----------|--------|
| Camera compatibility | Medium | Test on 5+ devices | 🟡 Active |
| Low-light performance | Low | Document workaround | 🟢 Managed |

---

## 💡 Lessons Learned

1. MediaPipe is production-grade but needs good lighting
2. FSM state machine is effective for rep counting
3. Repository pattern keeps code testable and scalable
4. Comprehensive docs reduce onboarding time significantly

---

## 📞 Contact & Questions

- **Tech Lead**: [Email/Slack]
- **Product Manager**: [Email/Slack]
- **Documentation**: See [docs/INDEX.md](docs/INDEX.md)

---

**Next Update**: [Date]
```

---

## Governance Rules

### When to Update Documentation

1. **After each release**: Update CHANGELOG.md, PROJECT_STATUS.md
2. **Architecture changes**: Update ADR in docs/decisions/
3. **New features**: Add to module docs + API reference
4. **Bug fixes**: Log in CHANGELOG.md
5. **Monthly**: Update PROGRESS_TRACKER.md (root)

### Documentation Review Checklist

- [ ] Changelog entry added
- [ ] ADR created if architecture changed
- [ ] API docs updated if interfaces changed
- [ ] Troubleshooting guide updated if new issues discovered
- [ ] README links still valid
- [ ] Version number consistent

### Approval Process

1. **Developer**: Updates code + docs
2. **Reviewer**: Checks docs for clarity, completeness
3. **Tech Lead**: Approves documentation strategy
4. **Product Manager**: Reviews PROGRESS_TRACKER.md

---

## Tools & Automation

### Auto-Generated Documentation

- **API Docs**: Python docstrings extracted via Sphinx (future)
- **Coverage Reports**: Generated by `make test-cov`
- **Test Results**: Captured in CI/CD logs

### Manual Documentation

- Changelogs: Maintained in `docs/versions/`
- ADRs: Maintained in `docs/decisions/`
- Guides: Maintained in `docs/guides/`

---

## FAQ

**Q: Where do I find documentation about [topic]?**  
A: Start at `docs/INDEX.md` - it has links to all docs.

**Q: When should I update the version number?**  
A: Follow semantic versioning. Talk to tech lead for MAJOR bumps.

**Q: How do I onboard a new developer?**  
A: Point them to `docs/TEAM_ONBOARDING.md`.

**Q: Where do I report a bug I fixed?**  
A: Add entry to `docs/versions/v{NEXT_VERSION}/CHANGELOG.md`.

**Q: How often should PROGRESS_TRACKER.md be updated?**  
A: Monthly snapshot, updated by Product Manager or Tech Lead.

---

## Related Documents

- [docs/INDEX.md](INDEX.md) - Central documentation hub
- [docs/PROJECT_STATUS.md](PROJECT_STATUS.md) - Current project state
- docs/TEAM_ONBOARDING.md (not written yet) - New developer guide
- [docs/decisions/adr-0001-tech-stack.md](decisions/adr-0001-tech-stack.md) - Tech decisions
- [../README.md](../README.md) - Quick start guide

---

**Version**: 1.0  
**Last Reviewed**: February 24, 2026  
**Next Review**: June 24, 2026
