import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/backend_health.dart';

class ApiException implements Exception {
  const ApiException({
    required this.code,
    required this.message,
    this.statusCode,
  });

  /// Backend error code (e.g. `RESOURCE_NOT_FOUND`) or a client-side code:
  /// `NETWORK_ERROR`, `TIMEOUT`, `INVALID_RESPONSE`.
  final String code;
  final String message;
  final int? statusCode;

  @override
  String toString() => 'ApiException($code, HTTP $statusCode): $message';
}

/// Reads the backend health report from `GET {apiBaseUrl}/health`.
class HealthApi {
  HealthApi({
    required this.client,
    required String baseUrl,
    this.timeout = const Duration(seconds: 5),
  }) : healthUri = Uri.parse('${_withoutTrailingSlash(baseUrl)}/health');

  final http.Client client;
  final Uri healthUri;
  final Duration timeout;

  static String _withoutTrailingSlash(String url) =>
      url.endsWith('/') ? url.substring(0, url.length - 1) : url;

  Future<BackendHealth> fetchHealth() async {
    final http.Response response;
    try {
      response = await client
          .get(healthUri, headers: const {'Accept': 'application/json'})
          .timeout(timeout);
    } on TimeoutException {
      throw ApiException(
        code: 'TIMEOUT',
        message: 'The backend did not respond within ${timeout.inSeconds} s.',
      );
    } on Exception {
      throw ApiException(
        code: 'NETWORK_ERROR',
        message: 'Could not reach the backend at ${healthUri.origin}.',
      );
    }

    final envelope = _decodeEnvelope(response);
    final meta = envelope['meta'];
    final requestId =
        meta is Map<String, dynamic> && meta['request_id'] is String
        ? meta['request_id'] as String
        : null;

    final data = envelope['data'];
    if (envelope['success'] == true && data is Map<String, dynamic>) {
      return BackendHealth.fromReport(
        data,
        requestId: requestId,
        httpStatus: response.statusCode,
      );
    }

    final error = envelope['error'];
    if (error is Map<String, dynamic>) {
      final details = error['details'];
      // A 503 SERVICE_UNHEALTHY answer is still a valid health report.
      if (error['code'] == 'SERVICE_UNHEALTHY' &&
          details is Map<String, dynamic>) {
        return BackendHealth.fromReport(
          details,
          requestId: requestId,
          httpStatus: response.statusCode,
        );
      }
      throw ApiException(
        code: error['code'] is String ? error['code'] as String : 'API_ERROR',
        message: error['message'] is String
            ? error['message'] as String
            : 'The backend returned an error.',
        statusCode: response.statusCode,
      );
    }

    throw ApiException(
      code: 'INVALID_RESPONSE',
      message:
          'Unexpected response from the backend (HTTP ${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }

  Map<String, dynamic> _decodeEnvelope(http.Response response) {
    try {
      final decoded = jsonDecode(utf8.decode(response.bodyBytes));
      if (decoded is Map<String, dynamic>) {
        return decoded;
      }
    } on FormatException {
      // Reported below as INVALID_RESPONSE.
    }
    throw ApiException(
      code: 'INVALID_RESPONSE',
      message:
          'The backend returned a non-JSON response (HTTP ${response.statusCode}).',
      statusCode: response.statusCode,
    );
  }
}
