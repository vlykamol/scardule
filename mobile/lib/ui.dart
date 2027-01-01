/// The app's look: dark cards, rings and large figures.
library;

import 'package:material_ui/material_ui.dart';

const green = Color(0xFF30D158);
const orange = Color(0xFFFF9F0A);
const red = Color(0xFFFF453A);
const cardColor = Color(0xFF1C1C1E);
const faint = Color(0xFF98989F);

const figures = [FontFeature.tabularFigures()];

class Panel extends StatelessWidget {
  const Panel({super.key, required this.child, this.onTap, this.color = cardColor, this.padding = 18});

  final Widget child;
  final VoidCallback? onTap;
  final Color color;
  final double padding;

  @override
  Widget build(BuildContext context) {
    final box = Container(
      padding: EdgeInsets.all(padding),
      decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(24)),
      child: child,
    );
    if (onTap == null) return box;
    return Semantics(button: true, child: GestureDetector(onTap: onTap, child: box));
  }
}

/// A circle filled as far as [value], with something in the middle.
class Ring extends StatelessWidget {
  const Ring({
    super.key,
    required this.value,
    required this.child,
    this.size = 240,
    this.width = 14,
    this.color = green,
    this.fill = Colors.black45,
  });

  final double value;
  final Widget child;
  final double size, width;
  final Color color, fill;

  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: size,
    child: Stack(
      fit: StackFit.expand,
      children: [
        DecoratedBox(decoration: BoxDecoration(shape: BoxShape.circle, color: fill)),
        Padding(
          padding: EdgeInsets.all(width / 2),
          child: CircularProgressIndicator(
            value: value.clamp(0, 1),
            strokeWidth: width,
            strokeCap: StrokeCap.round,
            color: color,
            backgroundColor: Colors.white12,
          ),
        ),
        Padding(
          padding: EdgeInsets.all(width * 2),
          child: Center(child: FittedBox(fit: BoxFit.scaleDown, child: child)),
        ),
      ],
    ),
  );
}

/// A figure with its name under it.
class Stat extends StatelessWidget {
  const Stat(this.value, this.label, {super.key, this.color = Colors.white, this.size = 30});

  final String value, label;
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) => Column(
    mainAxisSize: MainAxisSize.min,
    children: [
      FittedBox(
        fit: BoxFit.scaleDown,
        child: Text(
          value,
          style: TextStyle(
            fontSize: size,
            fontWeight: FontWeight.bold,
            color: color,
            fontFeatures: figures,
          ),
        ),
      ),
      Text(label, style: const TextStyle(fontSize: 13, color: faint)),
    ],
  );
}

/// Stats side by side, sharing the width.
class StatRow extends StatelessWidget {
  const StatRow(this.stats, {super.key, this.color = cardColor});

  final List<Stat> stats;
  final Color color;

  @override
  Widget build(BuildContext context) => Panel(
    color: color,
    padding: 14,
    child: Row(children: [for (final stat in stats) Expanded(child: stat)]),
  );
}
