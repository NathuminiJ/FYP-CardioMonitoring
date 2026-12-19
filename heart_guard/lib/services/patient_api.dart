import '../models/patient_data.dart';
import 'api_client.dart';

/// Patient-scoped API calls. The backend enforces isolation: a patient token
/// only lists its own profile and receives 403 for any other patient.
class PatientApi {
  PatientApi(this.api);

  final ApiClient api;

  Future<SessionUser> login(String email, String password) async {
    final data = await api.postPublic('/auth/login', {'email': email, 'password': password})
        as Map<String, dynamic>;
    api.setTokens(access: data['access_token'] as String, refresh: data['refresh_token'] as String);
    return SessionUser.fromJson(data['user'] as Map<String, dynamic>);
  }

  Future<void> logout() async {
    try {
      await api.post('/auth/logout');
    } on ApiException {
      // Local sign-out proceeds even when the server is unreachable.
    } finally {
      api.clearTokens();
    }
  }

  Future<PatientProfile?> ownProfile() async {
    final data = await api.get('/patients', query: {'per_page': '1'}) as Map<String, dynamic>;
    final items = (data['items'] as List?) ?? const [];
    return items.isEmpty ? null : PatientProfile.fromJson(items.first as Map<String, dynamic>);
  }

  Future<MonitoringSnapshot> monitoring(String patientId) async {
    final data = await api.get('/patients/$patientId/monitoring') as Map<String, dynamic>;
    return MonitoringSnapshot.fromJson(data, DateTime.now());
  }

  Future<List<Reading>> telemetry(String patientId, {int perPage = 100}) async {
    final data = await api.get('/patients/$patientId/telemetry', query: {'per_page': '$perPage'})
        as Map<String, dynamic>;
    return [
      for (final r in (data['items'] as List? ?? const [])) Reading.fromJson(r as Map<String, dynamic>),
    ];
  }

  Future<List<PatientNotification>> notifications() async {
    final data = await api.get('/notifications', query: {'per_page': '50'}) as Map<String, dynamic>;
    return [
      for (final n in (data['items'] as List? ?? const []))
        PatientNotification.fromJson(n as Map<String, dynamic>),
    ];
  }

  Future<void> markNotificationRead(String id) => api.post('/notifications/$id/read');

  Future<List<SymptomReport>> symptoms(String patientId) async {
    final data = await api.get('/patients/$patientId/symptoms') as Map<String, dynamic>;
    return [
      for (final s in (data['items'] as List? ?? const [])) SymptomReport.fromJson(s as Map<String, dynamic>),
    ];
  }

  Future<void> reportSymptom(String patientId, String code, SymptomSeverity severity, String? notes) =>
      api.post('/patients/$patientId/symptoms', {
        'symptom_code': code,
        'severity': severity.value,
        if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
      });

  Future<List<WeightRecord>> weights(String patientId) async {
    final data = await api.get('/patients/$patientId/weights') as Map<String, dynamic>;
    return [
      for (final w in (data['items'] as List? ?? const [])) WeightRecord.fromJson(w as Map<String, dynamic>),
    ];
  }

  Future<void> recordWeight(String patientId, double kg) =>
      api.post('/patients/$patientId/weights', {'weight_kg': kg});

  Future<PatientExplanation> explanation(String explanationId) async {
    final data = await api.get('/explanations/$explanationId/patient-view') as Map<String, dynamic>;
    return PatientExplanation.fromJson(data);
  }
}
