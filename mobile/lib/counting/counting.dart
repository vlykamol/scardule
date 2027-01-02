/// Rep counting and hold timing, ported from the Python app
/// (`src/activity_intelligence`).
///
/// Pure Dart: feed an [ExerciseCounter] one [PoseFrame] per camera frame.
library;

export 'calories.dart' show calories;
export 'definition.dart' show CameraSetup, DefinitionError, ExerciseDefinition;
export 'exercise_counter.dart' show ExerciseCounter;
export 'hold_counter.dart' show HoldCounter;
export 'pose.dart' show Landmark, PoseFrame, mediapipeJoints, poseConfidence;
export 'rep_counter.dart' show RepCounter;
export 'state_machine.dart' show RepResult;
