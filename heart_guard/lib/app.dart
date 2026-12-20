import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'screens/home_screen.dart';
import 'screens/login_screen.dart';
import 'screens/notifications_screen.dart';
import 'screens/profile_screen.dart';
import 'screens/report_screen.dart';
import 'screens/trends_screen.dart';
import 'services/health_api.dart';
import 'services/patient_api.dart';
import 'state/backend_health_controller.dart';
import 'state/patient_controllers.dart';
import 'ui/theme.dart';

class HeartGuardApp extends StatelessWidget {
  const HeartGuardApp({
    super.key,
    required this.healthApi,
    required this.patientApi,
    this.pollInterval = const Duration(seconds: 10),
  });

  final HealthApi healthApi;
  final PatientApi patientApi;
  final Duration pollInterval;

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => BackendHealthController(healthApi)),
        ChangeNotifierProvider(create: (_) => SessionController(patientApi)),
      ],
      child: MaterialApp(
        title: 'Heart Guard',
        debugShowCheckedModeBanner: false,
        theme: HG.theme(),
        home: _AuthGate(api: patientApi, pollInterval: pollInterval),
      ),
    );
  }
}

class _AuthGate extends StatelessWidget {
  const _AuthGate({required this.api, required this.pollInterval});

  final PatientApi api;
  final Duration pollInterval;

  @override
  Widget build(BuildContext context) {
    final session = context.watch<SessionController>();
    final profile = session.profile;
    if (session.state != SessionState.signedIn || profile == null) {
      // Close any form pages left open above the shell when the session ends.
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (context.mounted) Navigator.of(context).popUntil((r) => r.isFirst);
      });
      return const LoginScreen();
    }
    return ChangeNotifierProvider(
      key: ValueKey(profile.patientId),
      create: (_) => PatientDataController(api, profile.patientId, pollInterval: pollInterval)..start(),
      child: const PatientShell(),
    );
  }
}

class PatientShell extends StatefulWidget {
  const PatientShell({super.key});

  @override
  State<PatientShell> createState() => _PatientShellState();
}

class _PatientShellState extends State<PatientShell> {
  int _index = 0;

  static const _titles = ['Heart Guard', 'My trends', 'Updates', 'Tell my care team', 'Me & my wearable'];

  @override
  Widget build(BuildContext context) {
    final unread = context.select<PatientDataController, int>((c) => c.unreadCount);
    final pages = const [HomeScreen(), TrendsScreen(), NotificationsScreen(), ReportScreen(), ProfileScreen()];
    return Scaffold(
      appBar: AppBar(
        title: Text(_titles[_index]),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            iconSize: 26,
            icon: const Icon(Icons.refresh),
            onPressed: () => context.read<PatientDataController>().refreshAll(),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 640),
          child: IndexedStack(index: _index, children: pages),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          const NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home), label: 'Home'),
          const NavigationDestination(
            icon: Icon(Icons.show_chart_outlined),
            selectedIcon: Icon(Icons.show_chart),
            label: 'Trends',
          ),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: unread > 0,
              label: Text('$unread', semanticsLabel: '$unread new'),
              child: const Icon(Icons.notifications_outlined),
            ),
            selectedIcon: const Icon(Icons.notifications),
            label: 'Updates',
          ),
          const NavigationDestination(
            icon: Icon(Icons.edit_note_outlined),
            selectedIcon: Icon(Icons.edit_note),
            label: 'Report',
          ),
          const NavigationDestination(icon: Icon(Icons.person_outline), selectedIcon: Icon(Icons.person), label: 'Me'),
        ],
      ),
    );
  }
}
