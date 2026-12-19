import 'dart:async';

import 'package:flutter/foundation.dart';

import '../models/patient_data.dart';
import '../services/api_client.dart';
import '../services/patient_api.dart';

enum SessionState { signedOut, signingIn, signedIn }

/// Patient sign-in state. Only the `patient` role may use Heart Guard.
class SessionController extends ChangeNotifier {
  SessionController(this.api) {
    api.api.onSessionExpired = _expired;
  }

  final PatientApi api;

  SessionState _state = SessionState.signedOut;
  SessionUser? _user;
  PatientProfile? _profile;
  String? _error;

  SessionState get state => _state;
  SessionUser? get user => _user;
  PatientProfile? get profile => _profile;
  String? get error => _error;

  Future<void> signIn(String email, String password) async {
    _state = SessionState.signingIn;
    _error = null;
    notifyListeners();
    try {
      final user = await api.login(email.trim(), password);
      if (user.role != 'patient') {
        await api.logout();
        throw const ApiException(
          code: 'WRONG_ROLE',
          message: 'Heart Guard is for patients. Clinicians should use the Cardio Track dashboard.',
        );
      }
      final profile = await api.ownProfile();
      if (profile == null) {
        await api.logout();
        throw const ApiException(
          code: 'NO_PROFILE',
          message: 'No monitoring profile is linked to this account yet. Please contact your care team.',
        );
      }
      _user = user;
      _profile = profile;
      _state = SessionState.signedIn;
    } on ApiException catch (e) {
      _state = SessionState.signedOut;
      _error = e.statusCode == 401 && e.code == 'UNAUTHORIZED'
          ? 'Incorrect email or password.'
          : e.statusCode == 422
              ? 'Please enter a valid email address and password.'
              : e.message;
    }
    notifyListeners();
  }

  Future<void> signOut() async {
    await api.logout();
    _reset(null);
  }

  void _expired() => _reset('Your session has expired. Please sign in again.');

  void _reset(String? message) {
    _user = null;
    _profile = null;
    _error = message;
    _state = SessionState.signedOut;
    notifyListeners();
  }
}

/// Loads and polls the signed-in patient's own monitoring data.
class PatientDataController extends ChangeNotifier {
  PatientDataController(this.api, this.patientId, {this.pollInterval = const Duration(seconds: 10)});

  final PatientApi api;
  final String patientId;
  final Duration pollInterval;

  Timer? _timer;
  bool _disposed = false;

  MonitoringSnapshot? monitoring;
  String? monitoringError;
  bool loadingMonitoring = false;

  List<PatientNotification>? notifications;
  String? notificationsError;

  List<Reading>? telemetry;
  String? telemetryError;

  List<SymptomReport>? symptoms;
  String? symptomsError;

  List<WeightRecord>? weights;
  String? weightsError;

  PatientExplanation? explanation;
  String? explanationId;
  String? explanationError;

  int get unreadCount => notifications?.where((n) => !n.isRead).length ?? 0;

  void start() {
    refreshAll();
    _timer?.cancel();
    _timer = Timer.periodic(pollInterval, (_) => refreshLive());
  }

  Future<void> refreshAll() => Future.wait([
        refreshLive(),
        loadTelemetry(),
        loadSymptoms(),
        loadWeights(),
      ]);

  Future<void> refreshLive() => Future.wait([loadMonitoring(), loadNotifications()]);

  Future<void> loadMonitoring() async {
    loadingMonitoring = true;
    _notify();
    try {
      monitoring = await api.monitoring(patientId);
      monitoringError = null;
      await _loadExplanation(monitoring!.latestModelResult?.shapExplanationId);
    } on ApiException catch (e) {
      // Stale readings are cleared so they are never presented as current.
      monitoring = null;
      monitoringError = e.message;
    }
    loadingMonitoring = false;
    _notify();
  }

  Future<void> _loadExplanation(String? id) async {
    if (id == null) {
      explanation = null;
      explanationId = null;
      explanationError = null;
      return;
    }
    if (id == explanationId && explanation != null) return;
    try {
      explanation = await api.explanation(id);
      explanationId = id;
      explanationError = null;
    } on ApiException catch (e) {
      explanation = null;
      explanationId = null;
      explanationError = e.message;
    }
  }

  Future<void> loadNotifications() async {
    try {
      notifications = await api.notifications();
      notificationsError = null;
    } on ApiException catch (e) {
      notificationsError = e.message;
    }
    _notify();
  }

  Future<void> markRead(PatientNotification n) async {
    if (n.isRead) return;
    try {
      await api.markNotificationRead(n.id);
      notifications = [for (final x in notifications ?? <PatientNotification>[]) x.id == n.id ? x.markedRead() : x];
      notificationsError = null;
    } on ApiException catch (e) {
      notificationsError = e.message;
    }
    _notify();
  }

  Future<void> markAllRead() async {
    for (final n in [...?notifications]) {
      if (!n.isRead) await markRead(n);
    }
  }

  Future<void> loadTelemetry() async {
    try {
      telemetry = await api.telemetry(patientId);
      telemetryError = null;
    } on ApiException catch (e) {
      telemetryError = e.message;
    }
    _notify();
  }

  Future<void> loadSymptoms() async {
    try {
      symptoms = await api.symptoms(patientId);
      symptomsError = null;
    } on ApiException catch (e) {
      symptomsError = e.message;
    }
    _notify();
  }

  Future<void> loadWeights() async {
    try {
      weights = await api.weights(patientId);
      weightsError = null;
    } on ApiException catch (e) {
      weightsError = e.message;
    }
    _notify();
  }

  /// Returns an error message, or null on success.
  Future<String?> submitSymptom(String code, SymptomSeverity severity, String? notes) async {
    try {
      await api.reportSymptom(patientId, code, severity, notes);
    } on ApiException catch (e) {
      return e.message;
    }
    await loadSymptoms();
    return null;
  }

  Future<String?> submitWeight(double kg) async {
    try {
      await api.recordWeight(patientId, kg);
    } on ApiException catch (e) {
      return e.message;
    }
    await loadWeights();
    return null;
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _timer?.cancel();
    super.dispose();
  }
}
