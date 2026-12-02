import 'package:flutter/material.dart';

// Research probe: target representation, not canonical Dryv vocabulary.
enum ProbeState {
  loading,
  empty,
  ready,
  validationError,
  operationError,
  success,
}

const roleContentPrimary = Color(0xff10201a);
const roleSurfaceBackground = Color(0xfff7fbf9);
const roleSurfaceElevated = Color(0xffffffff);
const roleActionPrimary = Color(0xff10b981);
const roleActionDanger = Color(0xffdc2626);
const roleBorderDefault = Color(0xffb8c9c1);
const roleFocusIndicator = Color(0xff047857);

void main() => runApp(const DryvProofApp());

class DryvProofApp extends StatelessWidget {
  const DryvProofApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: roleActionPrimary),
      scaffoldBackgroundColor: roleSurfaceBackground,
      focusColor: roleFocusIndicator,
      cardTheme: const CardThemeData(color: roleSurfaceElevated),
    ),
    darkTheme: ThemeData.dark(useMaterial3: true),
    highContrastTheme: ThemeData(
      colorScheme: const ColorScheme.highContrastLight(
        primary: roleActionPrimary,
      ),
    ),
    home: const UsersProof(state: ProbeState.ready),
  );
}

class UsersProof extends StatelessWidget {
  const UsersProof({required this.state, super.key});
  final ProbeState state;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, constraints) {
      final wide = constraints.maxWidth >= 840;
      final content = _content(context);
      return Scaffold(
        appBar: AppBar(title: const Text('Users')),
        bottomNavigationBar: wide
            ? null
            : NavigationBar(
                destinations: const [
                  NavigationDestination(
                    icon: Icon(Icons.people),
                    label: 'Users',
                  ),
                  NavigationDestination(icon: Icon(Icons.add), label: 'Create'),
                ],
              ),
        body: Row(
          children: [
            if (wide)
              NavigationRail(
                destinations: const [
                  NavigationRailDestination(
                    icon: Icon(Icons.people),
                    label: Text('Users'),
                  ),
                  NavigationRailDestination(
                    icon: Icon(Icons.add),
                    label: Text('Create user'),
                  ),
                ],
                selectedIndex: 0,
              ),
            Expanded(child: content),
          ],
        ),
        floatingActionButton: FloatingActionButton(
          onPressed: () => _showCreate(context),
          child: const Icon(Icons.add),
        ),
      );
    },
  );

  Widget _content(BuildContext context) => switch (state) {
    ProbeState.loading => const Center(
      child: CircularProgressIndicator(semanticsLabel: 'Loading users'),
    ),
    ProbeState.empty => const Center(child: Text('No users yet.')),
    ProbeState.operationError => const Center(
      child: Text('Users could not be loaded.'),
    ),
    _ => DataTable(
      columns: const [
        DataColumn(label: Text('Name')),
        DataColumn(label: Text('Status')),
        DataColumn(label: Text('Action')),
      ],
      rows: [
        DataRow(
          cells: [
            const DataCell(Text('Amina')),
            const DataCell(Text('active')),
            DataCell(
              TextButton(
                style: TextButton.styleFrom(foregroundColor: roleActionDanger),
                onPressed: () {},
                child: const Text('Suspend'),
              ),
            ),
          ],
        ),
      ],
    ),
  };

  Future<void> _showCreate(BuildContext context) => showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Create user'),
      content: const TextField(
        decoration: InputDecoration(
          labelText: 'Display name',
          errorText: 'Display name is required.',
        ),
      ),
      actions: [
        FilledButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Save'),
        ),
      ],
    ),
  );
}
