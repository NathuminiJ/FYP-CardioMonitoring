import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:heart_guard/screens/system_status_screen.dart';
import 'package:heart_guard/services/health_api.dart';
import 'package:heart_guard/state/backend_health_controller.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'support/health_fixtures.dart';

Widget _app(MockClient client) => ChangeNotifierProvider(
  create: (_) => BackendHealthController(
    HealthApi(client: client, baseUrl: 'http://127.0.0.1:5001/api/v1'),
  )..refresh(),
  child: const MaterialApp(home: SystemStatusScreen()),
);

void main() {
  testWidgets('shows the live backend status reported by the API', (
    tester,
  ) async {
    await tester.pumpWidget(
      _app(
        MockClient(
          (_) async => http.Response(jsonEncode(healthyEnvelope()), 200),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(
      find.text('Research prototype · not for clinical use'),
      findsOneWidget,
    );
    expect(find.byKey(const Key('overall-status')), findsOneWidget);
    expect(find.text('Healthy'), findsOneWidget);
    expect(find.text('0.1.0 (API v1)'), findsOneWidget);
    expect(find.text('database'), findsWidgets);
    expect(find.text('mqtt_broker'), findsWidgets);
    expect(find.text('0.207 ms'), findsOneWidget);
    expect(find.text('dff4b7ad119a438e8b2cf4d6f5cc0aff'), findsOneWidget);
  });

  testWidgets('shows an error with retry when the backend is unreachable', (
    tester,
  ) async {
    var calls = 0;
    final client = MockClient((_) async {
      calls++;
      if (calls == 1) {
        throw http.ClientException('Connection refused');
      }
      return http.Response(jsonEncode(healthyEnvelope()), 200);
    });

    await tester.pumpWidget(_app(client));
    await tester.pumpAndSettle();

    expect(find.text('Unreachable'), findsOneWidget);
    expect(
      find.text('Could not reach the backend at http://127.0.0.1:5001.'),
      findsOneWidget,
    );
    expect(find.text('Healthy'), findsNothing);

    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();

    expect(calls, 2);
    expect(find.text('Healthy'), findsOneWidget);
    expect(find.byKey(const Key('health-error')), findsNothing);
  });

  testWidgets(
    'shows an unhealthy backend (HTTP 503) as unhealthy, not unreachable',
    (tester) async {
      await tester.pumpWidget(
        _app(
          MockClient(
            (_) async => http.Response(jsonEncode(unhealthyEnvelope()), 503),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Unhealthy'), findsOneWidget);
      expect(find.text('Unreachable'), findsNothing);
      expect(find.textContaining('down · critical'), findsOneWidget);
    },
  );
}
