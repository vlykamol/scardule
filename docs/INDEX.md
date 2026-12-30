# 📚 Documentation Index - Activity Intelligence

**Central Hub for All Project Documentation**

Welcome! This is your starting point for understanding the Activity Intelligence project. This index helps you quickly find the documentation you need.

---

## 🎯 Quick Start

### New to the Project?
1. **Start with** [`../README.md`](../README.md) - Project overview, features, and quick start guide
2. **Understand the architecture** → [`architecture.md`](architecture.md) - System design and data flow
3. **Check project status** → [`PROJECT_STATUS.md`](PROJECT_STATUS.md) - Current state, metrics, and roadmap

### For Developers
1. **Architecture & Design** → [`architecture.md`](architecture.md) - Complete system design with diagrams
2. **Creating an exercise** → [`creating-exercises.md`](creating-exercises.md) - Describe a new exercise in a file, without code
3. **Tech Stack Decisions** → [`decisions/adr-0001-tech-stack.md`](decisions/adr-0001-tech-stack.md) - Why we chose MediaPipe, SQLite, etc.
4. **Source Code** → Review `../src/activity_intelligence/` and `../tests/` folders
5. **Versioning Strategy** → [`VERSIONING.md`](VERSIONING.md) - Proposed documentation and release process

### For Product Managers & Stakeholders
1. **Project Status** → [`PROJECT_STATUS.md`](PROJECT_STATUS.md) - ⭐ Test results, limitations, and roadmap
2. **Version History** → [`versions/_VERSIONS.md`](versions/_VERSIONS.md) - Version history (nothing released yet)
3. **Current Version** → [`versions/v0.1.0/HIGHLIGHTS.md`](versions/v0.1.0/HIGHLIGHTS.md) - Non-technical summary of v0.1.0
4. **Detailed Changes** → [`versions/v0.1.0/CHANGELOG.md`](versions/v0.1.0/CHANGELOG.md) - Technical changelog

---

## 📖 Available Documentation

### Core Documentation Files

```
docs/
├── INDEX.md                          ← You are here (central hub)
├── architecture.md                   ← System design, data flow, module boundaries
├── creating-exercises.md             ← How to describe an exercise in a file
├── PROJECT_STATUS.md                 ← Current project health, metrics, and roadmap
├── VERSIONING.md                     ← Documentation strategy and versioning governance
│
├── decisions/                        ← Architecture Decision Records (ADRs)
│   └── adr-0001-tech-stack.md        ← Tech stack choices (MediaPipe, SQLite, pytest, etc.)
│
└── versions/                         ← Version-specific documentation
    ├── _VERSIONS.md                  ← Index of all releases
    └── v0.1.0/
        ├── CHANGELOG.md              ← Technical changes for v0.1.0
        └── HIGHLIGHTS.md             ← Non-technical summary for v0.1.0
```

---

## � Document Descriptions

| Document | Purpose | Audience |
|----------|---------|----------|
| **README.md** (root) | Project overview, features, quick start | Everyone |
| **architecture.md** | Complete system design with diagrams | Developers |
| **creating-exercises.md** | How to describe an exercise in a file | Developers |
| **PROJECT_STATUS.md** | Current state, metrics, roadmap | Team, Stakeholders |
| **VERSIONING.md** | Documentation strategy and governance | Team |
| **decisions/adr-0001-tech-stack.md** | Technology choices and rationale | Developers, Architects |
| **versions/_VERSIONS.md** | All release history | Everyone |
| **versions/v0.1.0/CHANGELOG.md** | Detailed technical changes for v0.1.0 | Developers |
| **versions/v0.1.0/HIGHLIGHTS.md** | Non-technical summary for v0.1.0 | Stakeholders |

---

## 🔍 Find What You Need

### Common Questions

| Question | Answer |
|----------|--------|
| "What does this project do?" | → [`../README.md`](../README.md) |
| "How is it architected?" | → [`architecture.md`](architecture.md) |
| "What's the current status?" | → [`PROJECT_STATUS.md`](PROJECT_STATUS.md) |
| "What's in the latest version?" | → [`versions/v0.1.0/HIGHLIGHTS.md`](versions/v0.1.0/HIGHLIGHTS.md) |
| "Why did you choose this tech?" | → [`decisions/adr-0001-tech-stack.md`](decisions/adr-0001-tech-stack.md) |
| "What's the roadmap?" | → [`PROJECT_STATUS.md`](PROJECT_STATUS.md#roadmap) |
| "How do I install it?" | → [`../README.md`](../README.md#installation) |
| "How does versioning work?" | → [`VERSIONING.md`](VERSIONING.md) |

---

## 🎓 Learning Paths

### Quick Overview (5-10 minutes)
1. [`../README.md`](../README.md) - Features and quick start
2. [`architecture.md`](architecture.md) - High-level system design
3. Done! You understand the basics

### Developer Deep Dive (1-2 hours)
1. [`../README.md`](../README.md) - Project overview
2. [`architecture.md`](architecture.md) - Complete architecture
3. [`decisions/adr-0001-tech-stack.md`](decisions/adr-0001-tech-stack.md) - Technology choices
4. Review source code in `../src/activity_intelligence/`
5. Check unit tests in `../tests/unit/`
6. Ready to contribute!

### Stakeholder Briefing (15-30 minutes)
1. [`PROJECT_STATUS.md`](PROJECT_STATUS.md) - Current status and metrics
2. [`versions/v0.1.0/HIGHLIGHTS.md`](versions/v0.1.0/HIGHLIGHTS.md) - What's delivered
3. [`PROJECT_STATUS.md`](PROJECT_STATUS.md#roadmap) - Future plans

---

## � Documentation Maintenance

### When to Update
- **After releases**: Update `versions/` with new CHANGELOG and HIGHLIGHTS
- **Architecture changes**: Update `architecture.md` and create ADRs in `decisions/`
- **Status changes**: Update `PROJECT_STATUS.md`
- **New features**: Update README.md

See [`VERSIONING.md`](VERSIONING.md) for complete documentation governance guidelines.

---

## � Additional Resources

- **Source Code**: `../src/activity_intelligence/` - Main application code
- **Tests**: `../tests/` - Unit tests
- **Configuration**: `../pyproject.toml` - Project dependencies and tool configuration
- **Makefile**: `../Makefile` - Development tasks (install, test, lint, run)

---

**Last Updated**: December 30, 2026  
**Next Review**: As needed for new releases

---

*For AI agents and new engineers: Start with README.md for overview, then architecture.md for design details.*
