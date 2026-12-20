import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:heart_guard/app.dart';
import 'package:heart_guard/models/patient_data.dart';
import 'package:heart_guard/screens/report_screen.dart' show validateWeight;
import 'package:heart_guard/services/api_client.dart';
import 'package:heart_guard/services/health_api.dart';
import 'package:heart_guard/services/patient_api.dart';
import 'package:heart_guard/ui/theme.dart' show missingReasonLabel, patientHeadline;
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

const _base = 'http://api.test/api/v1';
const _pid = 'p-1';

http.Response _ok(Object data, [int status = 200]) =>
    http.Response(jsonEncode({'success': true, 'data': data, 'error': null}), status);

http.Response _err(String code, String message, int status) => http.Response(
  jsonEncode({
    'success': false,
    'data': null,
    'error': {'code': code, 'message': message},
  }),
  status,
);

/// In-memory stand-in for the Flask API, recording every request.
class FakeBackend {
  FakeBackend({
    this.role = 'patient',
    this.monitoringFails = false,
    this.noDevice = false,
    this.readingAge,
    this.deviceStatus = 'active',
  });

  final String role;
  bool monitoringFails;
  final bool noDevice;
  final Duration? readingAge;
  final String deviceStatus;
  final requests = <http.Request>[];
  final symptoms = <Map<String, dynamic>>[];
  final weights = <Map<String, dynamic>>[];
  final readIds = <String>{};

  String _nowIso() => DateTime.now().toUtc().toIso8601String().replaceAll('Z', '');

  late final client = MockClient((req) async {
    requests.add(req);
    final path = req.url.path.replaceFirst('/api/v1', '');
    final key = '${req.method} $path';
    if (key == 'POST /auth/login') {
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      if (body['password'] != 'right') return _err('UNAUTHORIZED', 'Invalid credentials or inactive account.', 401);
      return _ok({
        'access_token': 'a1',
        'refresh_token': 'r1',
        'user': {'id': 'u1', 'name': 'Saman Silva', 'email': 'p@test', 'role': role},
      });
    }
    if (key == 'POST /auth/logout') return _ok({'logged_out': true});
    if (key == 'GET /patients') {
      return _ok({
        'items': [
          {'patient_id': _pid, 'display_code': 'CMP-2026-0001', 'monitoring_status': 'active'},
        ],
      });
    }
    if (key == 'GET /patients/$_pid/monitoring') {
      if (monitoringFails) return _err('SERVICE_UNAVAILABLE', 'Database unavailable.', 503);
      if (noDevice) {
        // Shape the real backend returns before a wearable or classification exists: ids are null.
        return _ok({
          'device': {'device_id': null, 'status': null, 'battery_percent': null, 'last_seen_at': null},
          'latest_reading': null,
          'latest_model_result': {'prediction_id': null, 'score': null, 'predicted_class': null, 'status': null},
          'active_alerts': <Object>[],
        });
      }
      final measured = readingAge == null
          ? _nowIso()
          : DateTime.now().toUtc().subtract(readingAge!).toIso8601String().replaceAll('Z', '');
      return _ok({
        'device': {
          'device_id': 'cm-sim-000001',
          'status': deviceStatus,
          'battery_percent': 88.0,
          'last_seen_at': measured,
        },
        'latest_reading': {
          'measured_at': measured,
          'heart_rate_bpm': 78.2,
          'spo2_percent': null,
          'temperature_c': 36.66,
          'activity_class': 'rest',
          'signal_quality': 'good',
          'sensor_availability': {'heart_rate': true, 'spo2': false},
          'missing_reasons': {'spo2': 'sensor_unavailable'},
          'data_origin': 'simulated',
        },
        'latest_model_result': {
          'prediction_id': 'pred-1',
          'model_id': 'B_single_lead__random_forest__v1',
          'score': 0.2747,
          'threshold': 0.15085023184503468,
          'predicted_class': 1,
          'status': 'completed',
          'shap_explanation_id': 'exp-1',
        },
        'active_alerts': [
          {'alert_id': 'al-1', 'title': 'Experimental elevated ECG classification score', 'priority': 'high'},
        ],
      });
    }
    if (key == 'GET /explanations/exp-1/patient-view') {
      return _ok({
        'patient_summary': 'Summary',
        'factors': [
          {'description': 'QRS duration (QRS onset to J point)', 'direction': 'toward_higher_score'},
        ],
        'limitations': 'Explains model behaviour only.',
      });
    }
    if (key == 'GET /patients/$_pid/telemetry') return _ok({'items': <Object>[]});
    if (key == 'GET /notifications') {
      return _ok({
        'items': [
          {
            'id': 'n1',
            'message':
                'Research monitoring update (High-priority review): Experimental elevated ECG classification score.',
            'is_read': readIds.contains('n1'),
            'created_at': _nowIso(),
          },
        ],
      });
    }
    if (key == 'POST /notifications/n1/read') {
      readIds.add('n1');
      return _ok({'id': 'n1', 'is_read': true});
    }
    if (key == 'GET /patients/$_pid/symptoms') return _ok({'items': symptoms});
    if (key == 'POST /patients/$_pid/symptoms') {
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      symptoms.insert(0, {'id': 's${symptoms.length}', ...body, 'reported_at': _nowIso()});
      return _ok({'id': 's'}, 201);
    }
    if (key == 'GET /patients/$_pid/weights') return _ok({'items': weights});
    if (key == 'POST /patients/$_pid/weights') {
      final body = jsonDecode(req.body) as Map<String, dynamic>;
      weights.insert(0, {'id': 'w${weights.length}', ...body, 'measured_at': _nowIso()});
      return _ok({'id': 'w'}, 201);
    }
    return _err('RESOURCE_NOT_FOUND', 'No route $key', 404);
  });
}

Widget _app(FakeBackend backend) => HeartGuardApp(
  healthApi: HealthApi(client: backend.client, baseUrl: _base),
  patientApi: PatientApi(ApiClient(client: backend.client, baseUrl: _base)),
  pollInterval: const Duration(hours: 1),
);

Future<void> _signIn(WidgetTester tester, {String password = 'right'}) async {
  await tester.enterText(find.byKey(const Key('login-email')), 'p@test');
  await tester.enterText(find.byKey(const Key('login-password')), password);
  await tester.tap(find.byKey(const Key('login-submit')));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('patient sign-in shows real readings and marks missing ones unavailable', (tester) async {
    tester.view.physicalSize = const Size(430, 2600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final backend = FakeBackend();
    await tester.pumpWidget(_app(backend));
    await _signIn(tester);

    expect(find.text('Hello, Saman'), findsOneWidget);
    expect(find.text('Wearable connected'), findsOneWidget);
    expect(find.text('78 bpm'), findsOneWidget);
    expect(find.text('36.7 °C'), findsOneWidget);
    expect(find.text('Unavailable'), findsWidgets);
    expect(find.text('Sensor not available'), findsOneWidget);
    expect(find.text('Readings from: Simulated telemetry'), findsOneWidget);
    expect(find.byKey(const Key('readings-current')), findsOneWidget);
    expect(find.byKey(const Key('care-team-banner')), findsOneWidget);
    expect(find.text('Your recent heart recording was shared with your care team'), findsOneWidget);
    // Technical model detail is hidden by default and never includes scores or thresholds.
    expect(find.textContaining('QRS duration'), findsNothing);
    expect(find.textContaining('0.27'), findsNothing, reason: 'raw model scores are not shown to patients');
    expect(find.textContaining('0.15'), findsNothing, reason: 'thresholds are not shown to patients');
    expect(find.textContaining('random_forest'), findsNothing);
    expect(find.textContaining('healthy'), findsNothing);
    expect(find.textContaining('safe'), findsNothing);
    await tester.ensureVisible(find.byKey(const Key('ecg-more')));
    await tester.tap(find.byKey(const Key('ecg-more')));
    await tester.pumpAndSettle();
    expect(find.textContaining('QRS duration'), findsOneWidget);
    expect(
      find.text('A recent heart recording was shared with your care team to look at'),
      findsOneWidget,
      reason: 'backend notification titles are rewritten in plain language',
    );
    final login = backend.requests.firstWhere((r) => r.url.path.endsWith('/auth/login'));
    final authed = backend.requests.where((r) => r != login);
    expect(authed.every((r) => r.headers['Authorization'] == 'Bearer a1'), isTrue);
  });

  testWidgets('invalid credentials and clinician accounts are rejected', (tester) async {
    await tester.pumpWidget(_app(FakeBackend()));
    await _signIn(tester, password: 'wrong');
    expect(find.text('Incorrect email or password.'), findsOneWidget);

    await tester.pumpWidget(
      KeyedSubtree(
        key: UniqueKey(),
        child: _app(FakeBackend(role: 'clinician')),
      ),
    );
    await tester.pumpAndSettle();
    await _signIn(tester);
    expect(find.textContaining('Heart Guard is for patients'), findsOneWidget);
    expect(find.text('Hello, Saman'), findsNothing);
  });

  testWidgets('backend failure shows an error instead of stale readings', (tester) async {
    final backend = FakeBackend(monitoringFails: true);
    await tester.pumpWidget(_app(backend));
    await _signIn(tester);
    expect(find.textContaining('Live monitoring is unavailable: Database unavailable.'), findsOneWidget);
    expect(find.text('78 bpm'), findsNothing);
  });

  testWidgets('symptom and weight submissions reach the API and refresh history', (tester) async {
    tester.view.physicalSize = const Size(430, 2600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final backend = FakeBackend();
    await tester.pumpWidget(_app(backend));
    await _signIn(tester);
    await tester.tap(find.text('Report'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('report-symptom-open')));
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('symptom-submit')));
    await tester.pumpAndSettle();
    expect(find.text('Please choose the symptom you are experiencing.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('symptom-palpitations')));
    await tester.tap(find.byKey(const Key('symptom-submit')));
    await tester.pumpAndSettle();
    expect(find.text('Please choose how strong the symptom is.'), findsOneWidget);
    expect(backend.symptoms, isEmpty);

    await tester.tap(find.text('Moderate'));
    await tester.enterText(find.byKey(const Key('symptom-notes')), 'After climbing stairs');
    await tester.tap(find.byKey(const Key('symptom-submit')));
    await tester.pumpAndSettle();

    final post = backend.requests.lastWhere((r) => r.method == 'POST' && r.url.path.endsWith('/symptoms'));
    expect(jsonDecode(post.body), {'symptom_code': 'palpitations', 'severity': 2, 'notes': 'After climbing stairs'});
    expect(find.text('Your symptom report has been sent'), findsOneWidget);
    expect(find.textContaining('may not have been reviewed yet'), findsOneWidget);
    await tester.tap(find.byKey(const Key('confirmation-done')));
    await tester.pumpAndSettle();
    expect(find.text('Palpitations'), findsWidgets);

    await tester.tap(find.byKey(const Key('report-weight-open')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('weight-input')), '500');
    await tester.tap(find.byKey(const Key('weight-submit')));
    await tester.pumpAndSettle();
    expect(find.text('Weight must be between 20 and 400 kg.'), findsOneWidget);
    expect(backend.weights, isEmpty);

    await tester.enterText(find.byKey(const Key('weight-input')), '71.8');
    await tester.tap(find.byKey(const Key('weight-submit')));
    await tester.pumpAndSettle();
    expect(backend.weights.single['weight_kg'], 71.8);
    expect(find.text('Your weight has been saved'), findsOneWidget);
    await tester.tap(find.byKey(const Key('confirmation-done')));
    await tester.pumpAndSettle();
    expect(find.text('71.8 kg'), findsOneWidget);
  });

  testWidgets('notifications can be marked read and sign-out returns to login', (tester) async {
    final backend = FakeBackend();
    await tester.pumpWidget(_app(backend));
    await _signIn(tester);
    await tester.tap(find.text('Updates'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Tap to mark read'));
    await tester.pumpAndSettle();
    expect(backend.readIds, {'n1'});
    expect(find.text('Read'), findsOneWidget);

    await tester.tap(find.text('Me'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('logout')), 200);
    await tester.tap(find.byKey(const Key('logout')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('login-submit')), findsOneWidget);
    expect(backend.requests.last.url.path, endsWith('/auth/logout'));
  });

  testWidgets('no wearable or classification yet (null ids) shows empty states, not a crash', (tester) async {
    tester.view.physicalSize = const Size(430, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_app(FakeBackend(noDevice: true)));
    await _signIn(tester);
    expect(tester.takeException(), isNull);
    expect(find.text('No wearable assigned'), findsOneWidget);
    expect(find.text('No readings have been received from your wearable yet.'), findsOneWidget);
    expect(find.text('No heart recording has been checked yet.'), findsOneWidget);
  });

  testWidgets('old readings are labelled as not current and the wearable as not connected', (tester) async {
    tester.view.physicalSize = const Size(430, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_app(FakeBackend(readingAge: const Duration(minutes: 20))));
    await _signIn(tester);
    expect(find.text('Wearable not connected'), findsOneWidget);
    expect(find.byKey(const Key('readings-stale')), findsOneWidget);
    expect(find.textContaining('may not be current'), findsOneWidget);
    expect(find.text('78 bpm'), findsOneWidget, reason: 'the last real reading is still shown, but labelled');
  });

  testWidgets('a device the backend reports as disconnected is not shown as connected', (tester) async {
    await tester.pumpWidget(_app(FakeBackend(deviceStatus: 'inactive')));
    await _signIn(tester);
    expect(find.text('Wearable not connected'), findsOneWidget);
    expect(find.text('Wearable connected'), findsNothing);
  });

  testWidgets('home screen lays out without overflow at 200% text size on a small phone', (tester) async {
    tester.view.physicalSize = const Size(360, 3200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    tester.platformDispatcher.textScaleFactorTestValue = 2.0;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpWidget(_app(FakeBackend()));
    await _signIn(tester);
    expect(tester.takeException(), isNull);
    expect(find.text('Hello, Saman'), findsOneWidget);
    expect(find.text('Report a symptom'), findsWidgets);
  });

  testWidgets('every tab meets Flutter tap-target, labelling and text-contrast guidelines', (tester) async {
    tester.view.physicalSize = const Size(390, 2600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final semantics = tester.ensureSemantics();
    await tester.pumpWidget(_app(FakeBackend()));
    await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
    await _signIn(tester);
    for (final tab in ['Home', 'Trends', 'Updates', 'Report', 'Me']) {
      await tester.tap(find.descendant(of: find.byType(NavigationBar), matching: find.text(tab)));
      await tester.pumpAndSettle();
      await expectLater(tester, meetsGuideline(androidTapTargetGuideline), reason: tab);
      await expectLater(tester, meetsGuideline(labeledTapTargetGuideline), reason: tab);
      await expectLater(tester, meetsGuideline(textContrastGuideline), reason: tab);
    }
    semantics.dispose();
  });

  test('notification titles map to plain language and unknown messages fall back', () {
    expect(
      patientHeadline(
        'Research monitoring update (Review required): Monitoring data is stale. This is an '
        'experimental software demonstration, not a clinical diagnosis.',
      ),
      'No new readings have arrived for a while',
    );
    expect(patientHeadline('Demo: a new research notification.'), 'Demo: a new research notification.');
    expect(missingReasonLabel('warming_up'), 'Sensor starting up');
    expect(missingReasonLabel('sensor_disconnected_or_out_of_range'), 'Sensor not connected');
  });

  group('ApiClient', () {
    test('concurrent 401 responses trigger exactly one token refresh', () async {
      var refreshes = 0;
      final gate = Completer<void>();
      final client = MockClient((req) async {
        final auth = req.headers['Authorization'];
        if (req.url.path.endsWith('/auth/refresh')) {
          refreshes++;
          await gate.future;
          return _ok({'access_token': 'a2', 'refresh_token': 'r2'});
        }
        return auth == 'Bearer a2' ? _ok({'ok': true}) : _err('UNAUTHORIZED', 'expired', 401);
      });
      final api = ApiClient(client: client, baseUrl: _base)..setTokens(access: 'a1', refresh: 'r1');
      final calls = Future.wait([api.get('/x'), api.get('/y'), api.get('/z')]);
      await Future<void>.delayed(Duration.zero);
      gate.complete();
      expect(await calls, everyElement({'ok': true}));
      expect(refreshes, 1);
    });

    test('a failed refresh clears the session and reports expiry', () async {
      var expired = false;
      final client = MockClient((_) async => _err('UNAUTHORIZED', 'expired', 401));
      final api = ApiClient(client: client, baseUrl: _base)
        ..setTokens(access: 'a1', refresh: 'r1')
        ..onSessionExpired = () => expired = true;
      await expectLater(api.get('/x'), throwsA(isA<ApiException>().having((e) => e.code, 'code', 'SESSION_EXPIRED')));
      expect(expired, isTrue);
      expect(api.hasSession, isFalse);
    });
  });

  test('naive backend timestamps are treated as UTC', () {
    expect(parseApiTime('2026-12-19T16:22:46.738000'), DateTime.utc(2026, 12, 19, 16, 22, 46, 738).toLocal());
    expect(parseApiTime('2026-12-19T16:22:46+00:00'), DateTime.utc(2026, 12, 19, 16, 22, 46).toLocal());
    expect(parseApiTime(null), isNull);
  });

  test('weight validation mirrors the backend range', () {
    expect(validateWeight('72,4'), isNull);
    expect(validateWeight('19.9'), isNotNull);
    expect(validateWeight('abc'), isNotNull);
  });
}
