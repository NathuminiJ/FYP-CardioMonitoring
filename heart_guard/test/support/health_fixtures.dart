/// Response bodies mirroring the real `GET /api/v1/health` envelope captured from the
/// development backend (documentation/architecture/api-data-contracts.md).
library;

Map<String, dynamic> healthyEnvelope() => {
  'success': true,
  'data': {
    'status': 'healthy',
    'service': 'cardiomonitoring-backend',
    'version': '0.1.0',
    'api_version': 'v1',
    'environment': 'development',
    'timestamp': '2026-12-18T03:19:30.239268Z',
    'uptime_seconds': 294.899,
    'checks': {
      'database': {
        'status': 'up',
        'critical': true,
        'check': 'sql_select_1',
        'latency_ms': 0.207,
        'detail': null,
      },
      'mqtt_broker': {
        'status': 'up',
        'critical': false,
        'check': 'tcp_connect',
        'latency_ms': 0.162,
        'detail': '127.0.0.1:1883',
      },
    },
  },
  'error': null,
  'meta': {
    'request_id': 'dff4b7ad119a438e8b2cf4d6f5cc0aff',
    'timestamp': '2026-12-18T03:19:30.239304Z',
    'api_version': 'v1',
  },
};

Map<String, dynamic> unhealthyEnvelope() => {
  'success': false,
  'data': null,
  'error': {
    'code': 'SERVICE_UNHEALTHY',
    'message': 'One or more critical dependencies are unavailable.',
    'details': {
      'status': 'unhealthy',
      'service': 'cardiomonitoring-backend',
      'version': '0.1.0',
      'api_version': 'v1',
      'environment': 'development',
      'timestamp': '2026-12-18T03:19:30.239268Z',
      'uptime_seconds': 12.5,
      'checks': {
        'database': {
          'status': 'down',
          'critical': true,
          'check': 'sql_select_1',
          'latency_ms': null,
          'detail': 'OperationalError',
        },
        'mqtt_broker': {
          'status': 'up',
          'critical': false,
          'check': 'tcp_connect',
          'latency_ms': 0.2,
          'detail': '127.0.0.1:1883',
        },
      },
    },
  },
  'meta': {
    'request_id': '0f1e2d3c4b5a69788796a5b4c3d2e1f0',
    'timestamp': '2026-12-18T03:19:30.239304Z',
    'api_version': 'v1',
  },
};
