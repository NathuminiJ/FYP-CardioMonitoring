import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'app.dart';
import 'config/app_config.dart';
import 'services/health_api.dart';

void main() {
  final config = AppConfig.fromEnvironment();
  runApp(
    HeartGuardApp(
      healthApi: HealthApi(client: http.Client(), baseUrl: config.apiBaseUrl),
    ),
  );
}
