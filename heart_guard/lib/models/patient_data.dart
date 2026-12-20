/// Typed views of the CardioMonitoring patient-facing API payloads.
///
/// Every field is nullable where the backend may omit it: missing readings are
/// shown as "Unavailable", never substituted with placeholder values.
library;

/// Backend timestamps are naive UTC ISO strings; offsets are honoured if present.
DateTime? parseApiTime(Object? value) {
  if (value is! String || value.isEmpty) return null;
  final hasOffset = RegExp(r'(Z|[+-]\d{2}:?\d{2})$').hasMatch(value);
  return DateTime.tryParse(hasOffset ? value : '${value}Z')?.toLocal();
}

double? _num(Object? v) => v is num ? v.toDouble() : null;
String? _str(Object? v) => v is String && v.isNotEmpty ? v : null;

class SessionUser {
  const SessionUser({required this.id, required this.name, required this.email, required this.role});

  factory SessionUser.fromJson(Map<String, dynamic> json) => SessionUser(
    id: json['id'] as String,
    name: (json['name'] as String?) ?? '',
    email: (json['email'] as String?) ?? '',
    role: (json['role'] as String?) ?? '',
  );

  final String id;
  final String name;
  final String email;
  final String role;

  String get firstName => name.trim().isEmpty ? 'there' : name.trim().split(RegExp(r'\s+')).first;
}

class PatientProfile {
  const PatientProfile({
    required this.patientId,
    required this.displayCode,
    this.monitoringStatus,
    this.dischargeDate,
    this.dataSource,
  });

  factory PatientProfile.fromJson(Map<String, dynamic> json) => PatientProfile(
    patientId: json['patient_id'] as String,
    displayCode: (json['display_code'] as String?) ?? '',
    monitoringStatus: _str(json['monitoring_status']),
    dischargeDate: _str(json['discharge_date']),
    dataSource: _str(json['data_source']),
  );

  final String patientId;
  final String displayCode;
  final String? monitoringStatus;
  final String? dischargeDate;
  final String? dataSource;
}

class Reading {
  const Reading({
    this.measuredAt,
    this.heartRate,
    this.spo2,
    this.temperature,
    this.movementIndex,
    this.activity,
    this.battery,
    this.signalQuality,
    this.sensors = const {},
    this.missingReasons = const {},
    this.dataOrigin,
  });

  factory Reading.fromJson(Map<String, dynamic> json) {
    final sensors = <String, bool>{};
    final rawSensors = json['sensor_availability'];
    if (rawSensors is Map) {
      rawSensors.forEach((k, v) {
        if (v is bool) sensors['$k'] = v;
      });
    }
    final reasons = <String, String>{};
    final rawReasons = json['missing_reasons'];
    if (rawReasons is Map) {
      rawReasons.forEach((k, v) => reasons['$k'] = '$v');
    }
    return Reading(
      measuredAt: parseApiTime(json['measured_at']),
      heartRate: _num(json['heart_rate_bpm']),
      spo2: _num(json['spo2_percent']),
      temperature: _num(json['temperature_c']),
      movementIndex: _num(json['movement_index']),
      activity: _str(json['activity_class']),
      battery: _num(json['battery_percent']),
      signalQuality: _str(json['signal_quality']),
      sensors: sensors,
      missingReasons: reasons,
      dataOrigin: _str(json['data_origin']),
    );
  }

  final DateTime? measuredAt;
  final double? heartRate;
  final double? spo2;
  final double? temperature;
  final double? movementIndex;
  final String? activity;
  final double? battery;
  final String? signalQuality;
  final Map<String, bool> sensors;
  final Map<String, String> missingReasons;
  final String? dataOrigin;
}

class DeviceInfo {
  const DeviceInfo({required this.deviceId, this.status, this.battery, this.lastSeenAt});

  factory DeviceInfo.fromJson(Map<String, dynamic> json) => DeviceInfo(
    deviceId: json['device_id'] as String,
    status: _str(json['status']),
    battery: _num(json['battery_percent']),
    lastSeenAt: parseApiTime(json['last_seen_at']),
  );

  final String deviceId;
  final String? status;
  final double? battery;
  final DateTime? lastSeenAt;
}

class ModelResult {
  const ModelResult({
    required this.predictionId,
    this.modelId,
    this.score,
    this.threshold,
    this.predictedClass,
    this.status,
    this.labelNote,
    this.shapExplanationId,
    this.createdAt,
  });

  factory ModelResult.fromJson(Map<String, dynamic> json) => ModelResult(
    predictionId: json['prediction_id'] as String,
    modelId: _str(json['model_id']),
    score: _num(json['score']),
    threshold: _num(json['threshold']),
    predictedClass: json['predicted_class'] is int ? json['predicted_class'] as int : null,
    status: _str(json['status']),
    labelNote: _str(json['label_note']),
    shapExplanationId: _str(json['shap_explanation_id']),
    createdAt: parseApiTime(json['created_at']),
  );

  final String predictionId;
  final String? modelId;
  final double? score;
  final double? threshold;
  final int? predictedClass;
  final String? status;
  final String? labelNote;
  final String? shapExplanationId;
  final DateTime? createdAt;

  bool? get aboveThreshold => predictedClass == null ? null : predictedClass == 1;
}

class MonitoringAlert {
  const MonitoringAlert({required this.id, this.title, this.priority, this.status, this.createdAt});

  factory MonitoringAlert.fromJson(Map<String, dynamic> json) => MonitoringAlert(
    id: (json['alert_id'] ?? json['id']) as String,
    title: _str(json['title']),
    priority: _str(json['priority']),
    status: _str(json['status']),
    createdAt: parseApiTime(json['created_at']),
  );

  final String id;
  final String? title;
  final String? priority;
  final String? status;
  final DateTime? createdAt;
}

class MonitoringSnapshot {
  const MonitoringSnapshot({
    this.device,
    this.latestReading,
    this.latestModelResult,
    this.activeAlerts = const [],
    required this.fetchedAt,
  });

  factory MonitoringSnapshot.fromJson(Map<String, dynamic> json, DateTime fetchedAt) {
    final alerts = json['active_alerts'];
    final device = json['device'];
    final model = json['latest_model_result'];
    // The backend always sends these objects but uses a null id when the patient has
    // no assigned wearable / no classification yet; treat those as absent.
    return MonitoringSnapshot(
      device: device is Map<String, dynamic> && device['device_id'] is String ? DeviceInfo.fromJson(device) : null,
      latestReading: json['latest_reading'] is Map<String, dynamic>
          ? Reading.fromJson(json['latest_reading'] as Map<String, dynamic>)
          : null,
      latestModelResult: model is Map<String, dynamic> && model['prediction_id'] is String
          ? ModelResult.fromJson(model)
          : null,
      activeAlerts: [
        if (alerts is List)
          for (final a in alerts)
            if (a is Map<String, dynamic>) MonitoringAlert.fromJson(a),
      ],
      fetchedAt: fetchedAt,
    );
  }

  final DeviceInfo? device;
  final Reading? latestReading;
  final ModelResult? latestModelResult;
  final List<MonitoringAlert> activeAlerts;
  final DateTime fetchedAt;
}

class PatientNotification {
  const PatientNotification({
    required this.id,
    required this.message,
    required this.isRead,
    this.alertId,
    this.createdAt,
  });

  factory PatientNotification.fromJson(Map<String, dynamic> json) => PatientNotification(
    id: json['id'] as String,
    message: (json['message'] as String?) ?? '',
    isRead: json['is_read'] == true,
    alertId: _str(json['alert_id']),
    createdAt: parseApiTime(json['created_at']),
  );

  final String id;
  final String message;
  final bool isRead;
  final String? alertId;
  final DateTime? createdAt;

  PatientNotification markedRead() =>
      PatientNotification(id: id, message: message, isRead: true, alertId: alertId, createdAt: createdAt);
}

/// Patient-reported severity is stored by the backend as an integer 1-3.
enum SymptomSeverity {
  mild(1, 'Mild'),
  moderate(2, 'Moderate'),
  severe(3, 'Severe');

  const SymptomSeverity(this.value, this.label);
  final int value;
  final String label;

  static SymptomSeverity? fromValue(Object? v) {
    for (final s in values) {
      if (s.value == v) return s;
    }
    return null;
  }
}

const symptomOptions = <String, String>{
  'chest_pain': 'Chest pain or discomfort',
  'shortness_of_breath': 'Shortness of breath',
  'palpitations': 'Palpitations',
  'dizziness': 'Dizziness or light-headedness',
  'fatigue': 'Unusual tiredness',
  'swelling': 'Ankle or leg swelling',
  'nausea': 'Nausea',
  'other': 'Other',
};

String symptomLabel(String code) =>
    symptomOptions[code] ?? code.replaceAll('_', ' ').replaceFirstMapped(RegExp(r'^\w'), (m) => m[0]!.toUpperCase());

class SymptomReport {
  const SymptomReport({required this.id, required this.code, this.severity, this.notes, this.reportedAt});

  factory SymptomReport.fromJson(Map<String, dynamic> json) => SymptomReport(
    id: json['id'] as String,
    code: (json['symptom_code'] as String?) ?? '',
    severity: SymptomSeverity.fromValue(json['severity']),
    notes: _str(json['notes']),
    reportedAt: parseApiTime(json['reported_at']),
  );

  final String id;
  final String code;
  final SymptomSeverity? severity;
  final String? notes;
  final DateTime? reportedAt;
}

class WeightRecord {
  const WeightRecord({required this.id, required this.weightKg, this.measuredAt, this.notes});

  factory WeightRecord.fromJson(Map<String, dynamic> json) => WeightRecord(
    id: json['id'] as String,
    weightKg: _num(json['weight_kg']) ?? 0,
    measuredAt: parseApiTime(json['measured_at']),
    notes: _str(json['notes']),
  );

  final String id;
  final double weightKg;
  final DateTime? measuredAt;
  final String? notes;
}

class PatientExplanation {
  const PatientExplanation({
    required this.summary,
    required this.factors,
    this.limitations,
    this.safetyNote,
    this.method,
  });

  factory PatientExplanation.fromJson(Map<String, dynamic> json) {
    final raw = json['factors'];
    return PatientExplanation(
      summary: (json['patient_summary'] as String?) ?? '',
      factors: [
        if (raw is List)
          for (final f in raw)
            if (f is Map && f['description'] is String)
              (description: f['description'] as String, raisesScore: f['direction'] == 'toward_higher_score'),
      ],
      limitations: _str(json['limitations']),
      safetyNote: _str(json['safety_note']),
      method: _str(json['method']),
    );
  }

  final String summary;
  final List<({String description, bool raisesScore})> factors;
  final String? limitations;
  final String? safetyNote;
  final String? method;
}
