import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';

import 'app.dart';
import 'config/app_config.dart';
import 'services/api_client.dart';
import 'services/health_api.dart';
import 'services/patient_api.dart';

void main() {
  final config = AppConfig.fromEnvironment();
  final client = http.Client();
  runApp(
    HeartGuardApp(
      healthApi: HealthApi(client: client, baseUrl: config.apiBaseUrl),
      patientApi: PatientApi(ApiClient(client: client, baseUrl: config.apiBaseUrl)),
    ),
  );
}
