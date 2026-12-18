import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:heart_guard/models/backend_health.dart';
import 'package:heart_guard/services/health_api.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'support/health_fixtures.dart';

HealthApi _api(
  MockClient client, {
  Duration timeout = const Duration(seconds: 5),
}) => HealthApi(
  client: client,
  baseUrl: 'http://127.0.0.1:5001/api/v1/',
  timeout: timeout,
);

void main() {
  test(
    'requests GET /health with a JSON Accept header and parses the report',
    () async {
      late http.Request captured;
      final api = _api(
        MockClient((request) async {
          captured = request;
          return http.Response(jsonEncode(healthyEnvelope()), 200);
        }),
      );

      final health = await api.fetchHealth();

      expect(captured.method, 'GET');
      expect(captured.url.toString(), 'http://127.0.0.1:5001/api/v1/health');
      expect(captured.headers['Accept'], 'application/json');
      expect(health.status, ServiceStatus.healthy);
      expect(health.version, '0.1.0');
      expect(health.apiVersion, 'v1');
      expect(health.environment, 'development');
      expect(
        health.reportedAt,
        DateTime.utc(2026, 12, 18, 3, 19, 30, 239, 268),
      );
      expect(health.requestId, 'dff4b7ad119a438e8b2cf4d6f5cc0aff');
      expect(health.httpStatus, 200);
      expect(health.checks.map((c) => c.name), ['database', 'mqtt_broker']);
      expect(health.checks.first.critical, isTrue);
      expect(health.checks.last.latencyMs, 0.162);
    },
  );

  test('treats 503 SERVICE_UNHEALTHY as a valid unhealthy report', () async {
    final api = _api(
      MockClient(
        (_) async => http.Response(jsonEncode(unhealthyEnvelope()), 503),
      ),
    );

    final health = await api.fetchHealth();

    expect(health.status, ServiceStatus.unhealthy);
    expect(health.httpStatus, 503);
    expect(health.checks.first.isUp, isFalse);
  });

  test(
    'maps other error envelopes to ApiException with the backend code',
    () async {
      final body = jsonEncode({
        'success': false,
        'data': null,
        'error': {
          'code': 'RESOURCE_NOT_FOUND',
          'message': 'Not found.',
          'details': null,
        },
        'meta': {
          'request_id': 'abc',
          'timestamp': '2026-12-18T03:19:30Z',
          'api_version': 'v1',
        },
      });
      final api = _api(MockClient((_) async => http.Response(body, 404)));

      await expectLater(
        api.fetchHealth(),
        throwsA(
          isA<ApiException>()
              .having((e) => e.code, 'code', 'RESOURCE_NOT_FOUND')
              .having((e) => e.statusCode, 'statusCode', 404),
        ),
      );
    },
  );

  test('rejects a non-JSON response', () async {
    final api = _api(
      MockClient((_) async => http.Response('<html>proxy error</html>', 502)),
    );

    await expectLater(
      api.fetchHealth(),
      throwsA(
        isA<ApiException>().having((e) => e.code, 'code', 'INVALID_RESPONSE'),
      ),
    );
  });

  test('reports an unreachable backend as NETWORK_ERROR', () async {
    final api = _api(
      MockClient((_) async => throw http.ClientException('Connection refused')),
    );

    await expectLater(
      api.fetchHealth(),
      throwsA(
        isA<ApiException>().having((e) => e.code, 'code', 'NETWORK_ERROR'),
      ),
    );
  });

  test('reports a slow backend as TIMEOUT', () async {
    final api = _api(
      MockClient((_) async {
        await Future<void>.delayed(const Duration(milliseconds: 200));
        return http.Response(jsonEncode(healthyEnvelope()), 200);
      }),
      timeout: const Duration(milliseconds: 20),
    );

    await expectLater(
      api.fetchHealth(),
      throwsA(isA<ApiException>().having((e) => e.code, 'code', 'TIMEOUT')),
    );
  });

  test('ignores malformed check entries instead of failing', () {
    final health = BackendHealth.fromReport({
      'status': 'degraded',
      'checks': {
        'database': {'status': 'up', 'critical': true, 'latency_ms': 1},
        'broken': 'not-an-object',
      },
      'timestamp': 'not-a-date',
    });

    expect(health.status, ServiceStatus.degraded);
    expect(health.checks.single.latencyMs, 1.0);
    expect(health.reportedAt, isNull);
  });
}
