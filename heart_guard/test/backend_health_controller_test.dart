import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:heart_guard/services/health_api.dart';
import 'package:heart_guard/state/backend_health_controller.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'support/health_fixtures.dart';

void main() {
  test('clears the previous report when a later refresh fails', () async {
    var calls = 0;
    final client = MockClient((_) async {
      calls++;
      if (calls == 1) {
        return http.Response(jsonEncode(healthyEnvelope()), 200);
      }
      throw http.ClientException('Connection refused');
    });
    final controller = BackendHealthController(
      HealthApi(client: client, baseUrl: 'http://127.0.0.1:5001/api/v1'),
    );
    addTearDown(controller.dispose);

    await controller.refresh();
    expect(controller.state, HealthLoadState.loaded);
    expect(controller.health, isNotNull);

    await controller.refresh();
    expect(controller.state, HealthLoadState.failed);
    expect(controller.health, isNull);
    expect(controller.error?.code, 'NETWORK_ERROR');
  });
}
