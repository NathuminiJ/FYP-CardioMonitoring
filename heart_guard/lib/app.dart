import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'screens/system_status_screen.dart';
import 'services/health_api.dart';
import 'state/backend_health_controller.dart';

class HeartGuardApp extends StatelessWidget {
  const HeartGuardApp({super.key, required this.healthApi});

  final HealthApi healthApi;

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (_) => BackendHealthController(healthApi)..refresh(),
      child: MaterialApp(
        title: 'Heart Guard',
        debugShowCheckedModeBanner: false,
        theme: ThemeData(colorSchemeSeed: const Color(0xFFBE123C)),
        home: const SystemStatusScreen(),
      ),
    );
  }
}
