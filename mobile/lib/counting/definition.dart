/// An exercise as data, loaded from a YAML file. Ports
/// `tracking/definition.py`; the file format is in `docs/creating-exercises.md`.
library;

import 'package:yaml/yaml.dart';

import 'measurements.dart';
import 'pose.dart';

/// An exercise file is wrong. The message says where and how.
class DefinitionError extends FormatException {
  const DefinitionError(super.message);

  @override
  String toString() => 'DefinitionError: $message';
}

/// Allowed range for one measurement. All given limits must hold.
class Limits {
  const Limits({this.min, this.max, this.minChange, this.maxChange});

  final double? min, max, minChange, maxChange;

  bool get usesChange => minChange != null || maxChange != null;

  /// Whether the value is within [min] and [max], ignoring the change limits.
  bool inRange(double value) =>
      (min == null || value >= min!) && (max == null || value <= max!);

  /// Whether the value is in range. [baseline] is the value in the start state.
  bool allows(double value, double? baseline) {
    if (!inRange(value)) return false;
    if (!usesChange) return true;
    if (baseline == null) return false;
    final change = value - baseline;
    return (minChange == null || change >= minChange!) &&
        (maxChange == null || change <= maxChange!);
  }
}

/// Measurement name to allowed range.
typedef Pose = Map<String, Limits>;

/// One step of an exercise.
class ExerciseState {
  const ExerciseState({
    required this.name,
    required this.pose,
    required this.previous,
    required this.next,
    this.minSeconds = 0.0,
    this.maxSeconds,
    this.hint = '',
    this.missed = '',
  });

  final String name;
  final Pose pose;
  final String previous, next;
  final double minSeconds;
  final double? maxSeconds;
  final String hint, missed;
}

/// Something that must stay true through the whole rep.
class FormRule {
  const FormRule({
    required this.pose,
    required this.message,
    this.graceSeconds = 0.0,
    this.required = true,
  });

  final Pose pose;
  final String message;
  final double graceSeconds;
  final bool required;
}

/// How the camera and picture should be for an exercise.
class CameraSetup {
  const CameraSetup({
    required this.view,
    required this.hint,
    required this.visible,
    this.topMargin = 0,
  });

  /// 'side', 'front' or 'either'.
  final String view;
  final String hint;

  /// Joints that must be in the picture, without 'left_' or 'right_'.
  final List<String> visible;

  /// How much of the picture's height must stay empty above them.
  final double topMargin;
}

/// One rule that must stay true during a timed hold.
class HoldRule {
  const HoldRule({
    required this.pose,
    required this.message,
    this.when = const {},
  });

  final Pose pose;
  final String message;

  /// If given, the rule only applies when all of these match.
  final Pose when;
}

/// What only timed holds have.
class HoldSettings {
  const HoldSettings({
    required this.rules,
    required this.minSeconds,
    required this.graceSeconds,
    required this.endSeconds,
    required this.hint,
    required this.startHint,
    required this.perSide,
  });

  final List<HoldRule> rules;
  final double minSeconds, graceSeconds, endSeconds;
  final String hint, startHint;

  /// Whether left and right are timed as separate holds.
  final bool perSide;
}

/// A complete exercise, counted in reps or timed as a hold.
class ExerciseDefinition {
  const ExerciseDefinition._({
    required this.name,
    required this.displayName,
    required this.orientation,
    required this.camera,
    required this.met,
    required this.measurements,
    required this.states,
    required this.depth,
    required this.form,
    required this.attemptDuring,
    required this.attemptAlways,
    required this.minConfidence,
    required this.lostSeconds,
    required this.minRepSeconds,
  }) : kind = 'reps',
       hold = null;

  const ExerciseDefinition._hold({
    required this.name,
    required this.displayName,
    required this.orientation,
    required this.camera,
    required this.met,
    required this.measurements,
    required this.minConfidence,
    required HoldSettings this.hold,
  }) : kind = 'hold',
       states = const [],
       depth = '',
       form = const [],
       attemptDuring = const {},
       attemptAlways = const {},
       lostSeconds = 1.0,
       minRepSeconds = 0.0;

  /// Checks the text of an exercise file and builds the definition.
  ///
  /// Throws [DefinitionError] if anything is wrong.
  static ExerciseDefinition parse(String yamlText) {
    final Object? data;
    try {
      data = loadYaml(yamlText);
    } on YamlException catch (error) {
      throw DefinitionError('cannot read exercise file: $error');
    }
    return _parseDefinition(data);
  }

  final String name;
  final String displayName;

  /// 'reps' or 'hold'.
  final String kind;

  /// Set for holds only. The states, form rules and so on are for reps only.
  final HoldSettings? hold;

  /// How to stand the phone to film it: 'portrait' or 'landscape'.
  final String orientation;
  final CameraSetup? camera;
  final double met;
  final Map<String, Measurement> measurements;

  /// The states in order, starting with the one where a rep begins and ends.
  final List<ExerciseState> states;

  /// Angle or tilt whose smallest value is saved with each rep.
  final String depth;
  final List<FormRule> form;
  final Pose attemptDuring, attemptAlways;
  final double minConfidence, lostSeconds, minRepSeconds;
}

final RegExp _namePattern = RegExp(r'^[a-z0-9]+(-[a-z0-9]+)*$');

ExerciseDefinition _parseDefinition(Object? data) {
  final top = _Section(data, '');
  final name = top.text('name');
  if (!_namePattern.hasMatch(name)) {
    throw DefinitionError(
      "name: use small letters, digits and hyphens, like 'push-up'; got '$name'",
    );
  }

  final kind = top.text('kind', 'reps');
  if (kind != 'reps' && kind != 'hold') {
    throw DefinitionError("kind: must be 'reps' or 'hold'; got '$kind'");
  }

  final orientation = top.text('orientation', 'portrait');
  if (orientation != 'portrait' && orientation != 'landscape') {
    throw DefinitionError(
      "orientation: must be 'portrait' or 'landscape'; got '$orientation'",
    );
  }

  final camera = top.has('camera') ? _parseCamera(top.section('camera')) : null;

  final measurements = {
    for (final (key, section) in top.sections('measurements'))
      key: _parseMeasurement(section),
  };
  if (kind == 'hold') {
    return _parseHold(top, name, measurements, orientation, camera);
  }

  final start = top.text('start');
  final states = [
    for (final (key, section) in top.sections('states'))
      _parseState(key, section, measurements),
  ];
  final attempt = top.section('attempt', const {});
  final definition = ExerciseDefinition._(
    name: name,
    displayName: top.text('display_name'),
    orientation: orientation,
    camera: camera,
    met: top.number('met', above: 0),
    measurements: measurements,
    states: _orderStates(states, start),
    depth: top.text('depth'),
    form: [
      for (final section in top.sectionList('form'))
        _parseFormRule(section, measurements),
    ],
    attemptDuring: _parsePose(
      attempt.section('during', const {}),
      measurements,
    ),
    attemptAlways: _parsePose(
      attempt.section('always', const {}),
      measurements,
    ),
    minConfidence: top.number(
      'min_confidence',
      fallback: 0.5,
      atLeast: 0,
      atMost: 1,
    ),
    lostSeconds: top.number('lost_seconds', fallback: 1.0, above: 0),
    minRepSeconds: top.number('min_rep_seconds', fallback: 0.0, atLeast: 0),
  );
  attempt.finish();
  top.finish();

  final depth = measurements[definition.depth];
  if (depth == null) {
    throw DefinitionError("depth: unknown measurement '${definition.depth}'");
  }
  if (!depth.kind.isDegrees) {
    throw const DefinitionError('depth: must be an angle or tilt measurement');
  }
  _checkRepNeedsMovement(definition.states);
  return definition;
}

ExerciseDefinition _parseHold(
  _Section top,
  String name,
  Map<String, Measurement> measurements,
  String orientation,
  CameraSetup? camera,
) {
  final hold = top.section('hold');
  final rawRules = hold.sectionList('rules');
  if (rawRules.isEmpty) throw hold.error('rules', 'needs at least one rule');
  final rules = [
    for (final section in rawRules) _parseHoldRule(section, measurements),
  ];
  final minSeconds = hold.number('min_seconds', fallback: 1.0, atLeast: 0);
  final graceSeconds = hold.number('grace_seconds', fallback: 0.5, atLeast: 0);
  final endSeconds = hold.number('end_seconds', fallback: 3.0, above: 0);
  if (endSeconds < graceSeconds) {
    throw hold.error('end_seconds', 'is below grace_seconds');
  }
  final settings = HoldSettings(
    rules: rules,
    minSeconds: minSeconds,
    graceSeconds: graceSeconds,
    endSeconds: endSeconds,
    hint: hold.text('hint', 'Hold steady!'),
    startHint: hold.text('start_hint', 'Get into a $name position to start'),
    perSide: hold.flag('per_side', false),
  );
  hold.finish();

  final definition = ExerciseDefinition._hold(
    name: name,
    displayName: top.text('display_name'),
    orientation: orientation,
    camera: camera,
    met: top.number('met', above: 0),
    measurements: measurements,
    minConfidence: top.number(
      'min_confidence',
      fallback: 0.5,
      atLeast: 0,
      atMost: 1,
    ),
    hold: settings,
  );
  top.finish();
  return definition;
}

HoldRule _parseHoldRule(
  _Section section,
  Map<String, Measurement> measurements,
) {
  final pose = _parsePose(section.section('pose'), measurements);
  if (pose.isEmpty) {
    throw section.error('pose', 'needs at least one measurement');
  }
  final when = _parsePose(section.section('when', const {}), measurements);
  for (final (field, group) in [('pose', pose), ('when', when)]) {
    if (group.values.any((limits) => limits.usesChange)) {
      throw section.error(
        field,
        'hold exercises have no start state, so use min or max instead of '
        'min_change/max_change',
      );
    }
  }
  final rule = HoldRule(
    pose: pose,
    message: section.text('message'),
    when: when,
  );
  section.finish();
  return rule;
}

CameraSetup _parseCamera(_Section section) {
  final view = section.text('view');
  if (!const ['side', 'front', 'either'].contains(view)) {
    throw section.error('view', "must be side, front or either; got '$view'");
  }
  final setup = CameraSetup(
    view: view,
    hint: section.text('hint'),
    visible: section.joints('visible'),
    topMargin: section.number(
      'top_margin',
      fallback: 0.0,
      atLeast: 0,
      atMost: 0.5,
    ),
  );
  section.finish();
  if (setup.visible.isEmpty) {
    throw section.error('visible', 'needs at least one joint');
  }
  if (setup.visible.any(
    (joint) => joint.startsWith('left_') || joint.startsWith('right_'),
  )) {
    throw section.error('visible', "name joints without 'left_' or 'right_'");
  }
  return setup;
}

Measurement _parseMeasurement(_Section section) {
  final kinds = [
    for (final kind in MeasurementKind.values)
      if (section.has(kind.key)) kind,
  ];
  if (kinds.length != 1) {
    final known = MeasurementKind.values.map((kind) => kind.key).join(', ');
    throw section.error('', 'needs exactly one of: $known');
  }
  final kind = kinds.single;
  final joints = section.joints(kind.key);
  if (joints.length != kind.joints) {
    throw section.error(
      kind.key,
      'needs ${kind.joints} joint(s), got ${joints.length}',
    );
  }

  final relativeTo = section.has('relative_to')
      ? section.joints('relative_to')
      : const <String>[];
  if (relativeTo.isNotEmpty && !kind.isScalable) {
    final scalable = MeasurementKind.values
        .where((each) => each.isScalable)
        .map((each) => each.key)
        .join(', ');
    throw section.error('relative_to', 'only works with: $scalable');
  }
  if (relativeTo.length == 1) {
    throw section.error('relative_to', 'needs at least 2 joints');
  }

  final side = section.text('side', 'auto');
  if (!const ['auto', 'average', 'lower', 'left', 'right'].contains(side)) {
    throw section.error(
      'side',
      "must be auto, left, right, average or lower; got '$side'",
    );
  }
  final measurement = Measurement(
    kind: kind,
    joints: joints,
    side: side,
    relativeTo: relativeTo,
    minVisibility: section.number(
      'min_visibility',
      fallback: 0.0,
      atLeast: 0,
      atMost: 1,
    ),
  );
  section.finish();
  return measurement;
}

Pose _parsePose(_Section section, Map<String, Measurement> measurements) {
  final pose = <String, Limits>{};
  for (final name in section.keys) {
    if (!measurements.containsKey(name)) {
      throw section.error(
        name,
        'unknown measurement; known ones: ${measurements.keys.join(', ')}',
      );
    }
    final limits = section.section(name);
    final values = {
      for (final key in const ['min', 'max', 'min_change', 'max_change'])
        if (limits.has(key)) key: limits.number(key),
    };
    limits.finish();
    if (values.isEmpty) {
      throw limits.error('', 'needs min, max, min_change or max_change');
    }
    for (final (low, high) in const [
      ('min', 'max'),
      ('min_change', 'max_change'),
    ]) {
      final least = values[low], most = values[high];
      if (least != null && most != null && least > most) {
        throw limits.error('', '$low is above $high, so it can never be met');
      }
    }
    pose[name] = Limits(
      min: values['min'],
      max: values['max'],
      minChange: values['min_change'],
      maxChange: values['max_change'],
    );
  }
  return pose;
}

ExerciseState _parseState(
  String name,
  _Section section,
  Map<String, Measurement> measurements,
) {
  final pose = _parsePose(section.section('pose'), measurements);
  if (pose.isEmpty) {
    throw section.error('pose', 'needs at least one measurement');
  }
  final state = ExerciseState(
    name: name,
    pose: pose,
    previous: section.text('previous'),
    next: section.text('next'),
    minSeconds: section.number('min_seconds', fallback: 0.0, atLeast: 0),
    maxSeconds: section.has('max_seconds')
        ? section.number('max_seconds', above: 0)
        : null,
    hint: section.text('hint', ''),
    missed: section.text('missed', ''),
  );
  section.finish();
  if (state.maxSeconds != null && state.maxSeconds! < state.minSeconds) {
    throw section.error('max_seconds', 'is below min_seconds');
  }
  return state;
}

FormRule _parseFormRule(
  _Section section,
  Map<String, Measurement> measurements,
) {
  final pose = _parsePose(section.section('pose'), measurements);
  if (pose.isEmpty) {
    throw section.error('pose', 'needs at least one measurement');
  }
  final rule = FormRule(
    pose: pose,
    message: section.text('message'),
    graceSeconds: section.number('grace_seconds', fallback: 0.0, atLeast: 0),
    required: section.flag('required', true),
  );
  section.finish();
  return rule;
}

/// Follows `next` from the start, checking that it is one loop through every state.
List<ExerciseState> _orderStates(List<ExerciseState> states, String start) {
  final byName = {for (final state in states) state.name: state};
  if (states.length < 2) {
    throw const DefinitionError('states: a rep needs at least 2 states');
  }
  if (!byName.containsKey(start)) {
    throw DefinitionError("start: unknown state '$start'");
  }
  for (final state in states) {
    for (final (direction, other) in [
      ('next', state.next),
      ('previous', state.previous),
    ]) {
      if (!byName.containsKey(other)) {
        throw DefinitionError(
          "states.${state.name}.$direction: unknown state '$other'",
        );
      }
    }
    final previous = byName[state.next]!.previous;
    if (previous != state.name) {
      throw DefinitionError(
        "states.${state.name}.next is '${state.next}', but "
        "states.${state.next}.previous is '$previous'",
      );
    }
  }

  final ordered = [byName[start]!];
  while (ordered.last.next != start) {
    ordered.add(byName[ordered.last.next]!);
  }
  final unreached = [
    for (final state in states)
      if (!ordered.contains(state)) state.name,
  ];
  if (unreached.isNotEmpty) {
    throw DefinitionError(
      "states: never reached from '$start': ${unreached.join(', ')}",
    );
  }

  _checkStart(ordered.first);
  return ordered;
}

void _checkStart(ExerciseState first) {
  if (first.maxSeconds != null) {
    throw DefinitionError(
      'states.${first.name}.max_seconds: resting in the start state is allowed',
    );
  }
  if (first.pose.values.every(
    (limits) => limits.min == null && limits.max == null,
  )) {
    throw DefinitionError(
      'states.${first.name}.pose: changes are measured from the start state, '
      'so it also needs min or max',
    );
  }
}

/// Rejects poses that overlap so much that standing still would count reps.
void _checkRepNeedsMovement(List<ExerciseState> states) {
  bool excludesStart(ExerciseState state) {
    for (final MapEntry(key: name, value: limits) in state.pose.entries) {
      if ((limits.minChange ?? 0) > 0 || (limits.maxChange ?? 0) < 0) {
        return true;
      }
      final start = states.first.pose[name] ?? const Limits();
      for (final (a, b) in [(limits, start), (start, limits)]) {
        if (a.min != null && b.max != null && a.min! > b.max!) return true;
      }
    }
    return false;
  }

  if (!states.skip(1).any(excludesStart)) {
    throw DefinitionError(
      'states: one pose could match every state, so staying still would count '
      "reps. Give some state limits that cannot be met in '${states.first.name}'",
    );
  }
}

const Object _required = Object();

/// Reads one mapping of the file, reporting problems with their full path.
class _Section {
  _Section(Object? data, this._path) {
    if (data is! Map) {
      throw error('', 'expected a group of settings, got $data');
    }
    for (final key in data.keys) {
      if (key is! String) {
        throw error(
          '',
          'setting names must be text; got $key (try quoting it)',
        );
      }
    }
    _data = data;
  }

  final String _path;
  late final Map<Object?, Object?> _data;
  final Set<String> _used = {};

  DefinitionError error(String key, String message) {
    final where = [_path, key].where((part) => part.isNotEmpty).join('.');
    return DefinitionError(where.isEmpty ? message : '$where: $message');
  }

  bool has(String key) => _data.containsKey(key);

  List<String> get keys => [for (final key in _data.keys) key as String];

  /// Reports settings that were never read, which are usually spelling mistakes.
  void finish() {
    final unknown = keys.where((key) => !_used.contains(key)).toList();
    if (unknown.isNotEmpty) {
      throw error('', 'unknown setting(s): ${unknown.join(', ')}');
    }
  }

  Object? _get(String key, Object? fallback) {
    _used.add(key);
    if (_data.containsKey(key)) return _data[key];
    if (identical(fallback, _required)) throw error(key, 'is missing');
    return fallback;
  }

  String text(String key, [Object? fallback = _required]) {
    final value = _get(key, fallback);
    if (value is! String ||
        (identical(fallback, _required) && value.trim().isEmpty)) {
      throw error(key, 'must be text, got $value');
    }
    return value;
  }

  bool flag(String key, bool fallback) {
    final value = _get(key, fallback);
    if (value is! bool) throw error(key, 'must be true or false, got $value');
    return value;
  }

  double number(
    String key, {
    double? fallback,
    double? above,
    double? atLeast,
    double? atMost,
  }) {
    final value = _get(key, fallback ?? _required);
    if (value is! num || !value.isFinite) {
      throw error(key, 'must be a number, got $value');
    }
    if (above != null && value <= above) {
      throw error(key, 'must be above $above, got $value');
    }
    if (atLeast != null && value < atLeast) {
      throw error(key, 'must be at least $atLeast, got $value');
    }
    if (atMost != null && value > atMost) {
      throw error(key, 'must be at most $atMost, got $value');
    }
    return value.toDouble();
  }

  List<String> joints(String key) {
    final value = _get(key, _required);
    final names = value is String ? [value] : value;
    if (names is! List) {
      throw error(key, 'must be a list of joints, got $value');
    }
    for (final name in names.map((each) => '$each')) {
      if (!jointNames.contains(name) && !jointNames.contains('left_$name')) {
        final known = {
          for (final joint in jointNames)
            joint.substring(joint.indexOf('_') + 1),
        }.toList()..sort();
        throw error(
          key,
          "unknown joint '$name'; use ${known.join(', ')}, or add left_ or right_",
        );
      }
    }
    return [for (final name in names) '$name'];
  }

  _Section section(String key, [Object? fallback = _required]) =>
      _Section(_get(key, fallback), _path.isEmpty ? key : '$_path.$key');

  List<(String, _Section)> sections(String key) {
    final group = section(key);
    return [for (final name in group.keys) (name, group.section(name))];
  }

  List<_Section> sectionList(String key) {
    final value = _get(key, const <Object?>[]);
    if (value is! List) throw error(key, 'must be a list, got $value');
    final base = _path.isEmpty ? key : '$_path.$key';
    return [
      for (final (number, item) in value.indexed)
        _Section(item, '$base[${number + 1}]'),
    ];
  }
}
