/// The side menu and the platform's own controls: Apple's on iPhone, Material's on Android.
library;

import 'package:cupertino_ui/cupertino_ui.dart';
import 'package:material_ui/material_ui.dart';

/// The exercises, grouped the way the menu shows them. Each has a file in assets/exercises.
const repExercises = ['squat', 'push-up', 'pull-up', 'crunch'];
const holdExercises = ['plank', 'side-plank'];
const exercises = [...repExercises, ...holdExercises];

String exerciseTitle(String name) =>
    '${name[0].toUpperCase()}${name.substring(1)}'.replaceAll('Side-plank', 'Side plank');

bool isApple(BuildContext context) => Theme.of(context).platform == TargetPlatform.iOS;

/// A new feature gets a line in the last group, or a group of its own.
class SideMenu extends StatelessWidget {
  const SideMenu({
    super.key,
    required this.onProgress,
    required this.onRoadmap,
    required this.onLock,
    required this.onStreak,
    required this.onHistory,
    required this.onSettings,
    required this.onExit,
  });

  final VoidCallback onProgress, onRoadmap;
  final VoidCallback onStreak, onLock, onHistory, onSettings, onExit;

  /// Closes the menu, then does what was chosen.
  void _go(BuildContext context, VoidCallback action) {
    Scaffold.of(context).closeDrawer();
    action();
  }

  @override
  Widget build(BuildContext context) => isApple(context) ? _apple(context) : _material(context);

  Widget _apple(BuildContext context) {
    Widget tile(String label, VoidCallback onTap) =>
        CupertinoListTile(
          title: Text(label),
          trailing: const CupertinoListTileChevron(),
          onTap: () => _go(context, onTap),
        );
    Widget section(List<Widget> children) =>
        CupertinoListSection.insetGrouped(
          backgroundColor: Colors.transparent,
          margin: const EdgeInsets.fromLTRB(12, 0, 12, 8),
          children: children,
        );
    return Drawer(
      backgroundColor: const Color(0xFF111113),
      child: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: ListView(
                children: [
                  const Padding(
                    padding: EdgeInsets.fromLTRB(20, 12, 20, 8),
                    child: Text('Scardule', style: TextStyle(fontSize: 34, fontWeight: FontWeight.bold)),
                  ),
                  section([
                    tile('Roadmap', onRoadmap),
                    tile('Progress', onProgress),
                    tile('Streak', onStreak),
                    tile('App lock', onLock),
                    tile('History', onHistory),
                    tile('Settings', onSettings),
                  ]),
                ],
              ),
            ),
            CupertinoButton(
              onPressed: () => _go(context, onExit),
              child: const Text('Exit', style: TextStyle(color: CupertinoColors.systemRed)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _material(BuildContext context) {
    final entries = <VoidCallback>[
      onRoadmap,
      onProgress,
      onStreak,
      onLock,
      onHistory,
      onSettings,
      onExit,
    ];
    NavigationDrawerDestination item(IconData icon, String label) =>
        NavigationDrawerDestination(icon: Icon(icon), label: Text(label));
    return NavigationDrawer(
      selectedIndex: null,
      onDestinationSelected: (index) => _go(context, entries[index]),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(28, 16, 16, 4),
          child: Text('Scardule', style: Theme.of(context).textTheme.titleLarge),
        ),
        item(Icons.map_outlined, 'Roadmap'),
        item(Icons.bar_chart, 'Progress'),
        item(Icons.local_fire_department_outlined, 'Streak'),
        item(Icons.lock_outline, 'App lock'),
        item(Icons.history, 'History'),
        item(Icons.settings_outlined, 'Settings'),
        item(Icons.logout, 'Exit'),
      ],
    );
  }
}

/// A yes or no question in the platform's own dialog.
Future<bool> ask(BuildContext context, String title, {required String yes, required String no}) async {
  final answer = await showAdaptiveDialog<bool>(
    context: context,
    builder: (context) {
      Widget button(String label, bool value) => isApple(context)
          ? CupertinoDialogAction(
              isDestructiveAction: value,
              onPressed: () => Navigator.pop(context, value),
              child: Text(label),
            )
          : TextButton(onPressed: () => Navigator.pop(context, value), child: Text(label));
      return AlertDialog.adaptive(
        title: Text(title),
        actions: [button(no, false), button(yes, true)],
      );
    },
  );
  return answer ?? false;
}
