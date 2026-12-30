# Project Status

**Last updated**: December 30, 2026
**Version**: 0.1.0 (early development; nothing has been released or tagged)

## Summary

The app counts push-ups from a webcam, and it works on the recordings tested so far. Testing covers one person on one computer, so it is not ready for general use.

An earlier version of this page called the project "production ready", with 95% coverage, 45+ tests and measured accuracy. Those claims were not supported, and push-ups were not being counted correctly at the time. This page replaces them.

## What works

| Feature | Status |
|---|---|
| Push-up counting | Works on both recorded sets (see below) |
| Hip posture check | Works, with the limits listed below |
| Calorie estimate | Standard MET formula; not validated |
| Saving sessions and reps (SQLite) | Works; each rep is saved once |
| Live overlay and session summary | Works |
| Video recording (`--record`) | Works; saved locally, no audio |
| Other exercises | Not on `main` yet; in development (see Roadmap) |

## Evidence

**Push-up counting**, checked by replaying recorded video:

| Recording | Actual push-ups | Counted |
|---|---|---|
| Set 1 | 6 | 6 |
| Set 2 | 10 | 10 |

Both sets are the same person in the same room. During the live run of set 2, the app counted 9 of 10. The bottom threshold was then relaxed from 100° to 110°, and that value has not been tried live yet. The recordings are private and are not in the repository.

**Automated checks** (December 30, 2026):

| Check | Result |
|---|---|
| Unit tests | 35, all passing |
| Test coverage | 80% overall; the CLI has none, and the MediaPipe wrapper has 34% |
| Lint, format, types, build | Passing in CI |
| Security job | Passing, but it does not scan the app's own dependencies |

**Platforms:** used with a camera on one Apple Silicon Mac (Python 3.11). CI runs the tests on Linux (Python 3.10). Windows is untested.

## Known limitations

- **Limited testing:** thresholds are tuned on one person. Other body types, camera angles and lighting are untested.
- **Lost reps:** one frame of bad posture or poor visibility on the way up, with the elbow between about 100° and 150°, loses that rep.
- **Half reps can count:** starting with bent arms and pushing up counts as a full rep.
- **Body position is not checked:** bending and straightening the arms while standing can count.
- **"Valid reps" always equals total reps:** reps with bad posture are dropped, not counted as invalid.
- **Hip feedback:** raised hips are also reported as "sagging".
- **Vulnerable dependencies:** a scan flagged `protobuf` 4.25.9 and `pillow` 13.0.0. The pinned MediaPipe version holds `protobuf` back.
- **MediaPipe is pinned to 0.10.21:** newer releases (0.10.30 and 0.10.35 were checked) removed the API used here, so upgrading means rewriting the pose estimator.
- **`.env` files are ignored:** only command-line options work.
- **`make install` needs `pre-commit`**, which is not in the dev dependencies.
- **A database file is tracked by Git** and is the default location for sessions. Use `--db`.

## Roadmap

Next, in this order. Each issue has requirements and acceptance criteria:

1. [Selectable exercise modes](https://github.com/vlykamol/scardule/issues/2) (in review: [pull request](https://github.com/vlykamol/scardule/pull/7))
2. [Pull-ups](https://github.com/vlykamol/scardule/issues/3), [plank](https://github.com/vlykamol/scardule/issues/4) and [crunches](https://github.com/vlykamol/scardule/issues/6)
3. [Side plank](https://github.com/vlykamol/scardule/issues/5), which reuses the plank timing rules

Ideas without dates or owners: MoveNet as an alternative pose model, progress analytics, and a web API with multiple users.

## Related documents

- [README](../README.md): setup and usage
- [Architecture](architecture.md): how the code fits together
- [Version history](versions/_VERSIONS.md)
