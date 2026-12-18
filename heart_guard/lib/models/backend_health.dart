/// Client-side model of the `GET /api/v1/health` report
/// (documentation/architecture/api-data-contracts.md).
library;

enum ServiceStatus { healthy, degraded, unhealthy, unknown }

ServiceStatus parseServiceStatus(Object? value) {
  return switch (value) {
    'healthy' => ServiceStatus.healthy,
    'degraded' => ServiceStatus.degraded,
    'unhealthy' => ServiceStatus.unhealthy,
    _ => ServiceStatus.unknown,
  };
}

String? _string(Object? value) => value is String ? value : null;

double? _double(Object? value) => value is num ? value.toDouble() : null;

class DependencyCheck {
  const DependencyCheck({
    required this.name,
    required this.status,
    required this.critical,
    this.check,
    this.latencyMs,
    this.detail,
  });

  factory DependencyCheck.fromJson(String name, Map<String, dynamic> json) {
    return DependencyCheck(
      name: name,
      status: _string(json['status']) ?? 'unknown',
      critical: json['critical'] == true,
      check: _string(json['check']),
      latencyMs: _double(json['latency_ms']),
      detail: _string(json['detail']),
    );
  }

  final String name;
  final String status;
  final bool critical;
  final String? check;
  final double? latencyMs;
  final String? detail;

  bool get isUp => status == 'up';
}

class BackendHealth {
  const BackendHealth({
    required this.status,
    required this.checks,
    this.version,
    this.apiVersion,
    this.environment,
    this.reportedAt,
    this.requestId,
    this.httpStatus,
  });

  /// Builds the model from the health report object (the envelope's `data`,
  /// or `error.details` when the backend answers 503 SERVICE_UNHEALTHY).
  factory BackendHealth.fromReport(
    Map<String, dynamic> report, {
    String? requestId,
    int? httpStatus,
  }) {
    final checksJson = report['checks'];
    final checks = <DependencyCheck>[
      if (checksJson is Map<String, dynamic>)
        for (final entry in checksJson.entries)
          if (entry.value is Map<String, dynamic>)
            DependencyCheck.fromJson(
              entry.key,
              entry.value as Map<String, dynamic>,
            ),
    ];
    final timestamp = _string(report['timestamp']);
    return BackendHealth(
      status: parseServiceStatus(report['status']),
      checks: List.unmodifiable(checks),
      version: _string(report['version']),
      apiVersion: _string(report['api_version']),
      environment: _string(report['environment']),
      reportedAt: timestamp == null ? null : DateTime.tryParse(timestamp),
      requestId: requestId,
      httpStatus: httpStatus,
    );
  }

  final ServiceStatus status;
  final List<DependencyCheck> checks;
  final String? version;
  final String? apiVersion;
  final String? environment;

  /// Server time of the report (UTC).
  final DateTime? reportedAt;
  final String? requestId;
  final int? httpStatus;
}
