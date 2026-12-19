import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'health_api.dart' show ApiException;

export 'health_api.dart' show ApiException;

/// Authenticated JSON client for the CardioMonitoring REST API.
///
/// Tokens are held in memory only (never written to browser storage). The backend
/// rotates refresh tokens, so concurrent 401s share a single in-flight refresh.
class ApiClient {
  ApiClient({
    required this.client,
    required String baseUrl,
    this.timeout = const Duration(seconds: 8),
  }) : baseUrl = baseUrl.endsWith('/')
           ? baseUrl.substring(0, baseUrl.length - 1)
           : baseUrl;

  final http.Client client;
  final String baseUrl;
  final Duration timeout;

  String? _accessToken;
  String? _refreshToken;
  Future<bool>? _refreshing;

  /// Called when the session can no longer be refreshed (user must sign in again).
  void Function()? onSessionExpired;

  bool get hasSession => _accessToken != null;

  void setTokens({required String access, required String refresh}) {
    _accessToken = access;
    _refreshToken = refresh;
  }

  void clearTokens() {
    _accessToken = null;
    _refreshToken = null;
  }

  Future<dynamic> get(String path, {Map<String, String>? query}) =>
      _authed('GET', path, query: query);

  Future<dynamic> post(String path, [Map<String, dynamic>? body]) =>
      _authed('POST', path, body: body ?? const {});

  /// Unauthenticated call (login).
  Future<dynamic> postPublic(String path, Map<String, dynamic> body) async {
    final res = await _send('POST', path, body: body);
    return _unwrap(res);
  }

  Future<dynamic> _authed(
    String method,
    String path, {
    Map<String, String>? query,
    Map<String, dynamic>? body,
  }) async {
    final sentWith = _accessToken;
    if (sentWith == null) {
      throw const ApiException(
        code: 'UNAUTHORIZED',
        message: 'Please sign in.',
        statusCode: 401,
      );
    }
    var res = await _send(method, path, query: query, body: body, token: sentWith);
    if (res.statusCode == 401) {
      final refreshed = await _refreshOnce(sentWith);
      if (!refreshed) {
        clearTokens();
        onSessionExpired?.call();
        throw const ApiException(
          code: 'SESSION_EXPIRED',
          message: 'Your session has expired. Please sign in again.',
          statusCode: 401,
        );
      }
      res = await _send(method, path, query: query, body: body, token: _accessToken);
    }
    return _unwrap(res);
  }

  Future<bool> _refreshOnce(String failedAccess) {
    // Another request already rotated the pair after this one was sent.
    if (_accessToken != null && _accessToken != failedAccess) {
      return Future.value(true);
    }
    return _refreshing ??= () async {
      try {
        final token = _refreshToken;
        if (token == null) return false;
        final res = await _send('POST', '/auth/refresh', body: const {}, token: token);
        if (res.statusCode != 200) return false;
        final data = _unwrap(res) as Map<String, dynamic>;
        setTokens(
          access: data['access_token'] as String,
          refresh: data['refresh_token'] as String,
        );
        return true;
      } on ApiException {
        return false;
      } finally {
        _refreshing = null;
      }
    }();
  }

  Future<http.Response> _send(
    String method,
    String path, {
    Map<String, String>? query,
    Map<String, dynamic>? body,
    String? token,
  }) async {
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: query);
    final headers = {
      'Accept': 'application/json',
      if (body != null) 'Content-Type': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
    };
    try {
      final request = http.Request(method, uri)..headers.addAll(headers);
      if (body != null) request.body = jsonEncode(body);
      final streamed = await client.send(request).timeout(timeout);
      return await http.Response.fromStream(streamed);
    } on TimeoutException {
      throw ApiException(
        code: 'TIMEOUT',
        message: 'The monitoring service did not respond within ${timeout.inSeconds} s.',
      );
    } on Exception {
      throw ApiException(
        code: 'NETWORK_ERROR',
        message: 'Could not reach the monitoring service at ${uri.origin}.',
      );
    }
  }

  dynamic _unwrap(http.Response res) {
    Map<String, dynamic>? envelope;
    try {
      final decoded = jsonDecode(utf8.decode(res.bodyBytes));
      if (decoded is Map<String, dynamic>) envelope = decoded;
    } on FormatException {
      envelope = null;
    }
    if (envelope == null) {
      throw ApiException(
        code: 'INVALID_RESPONSE',
        message: 'Unexpected response from the monitoring service (HTTP ${res.statusCode}).',
        statusCode: res.statusCode,
      );
    }
    if (envelope['success'] == true) return envelope['data'];
    final error = envelope['error'];
    throw ApiException(
      code: error is Map && error['code'] is String ? error['code'] as String : 'API_ERROR',
      message: error is Map && error['message'] is String
          ? error['message'] as String
          : 'The monitoring service returned an error.',
      statusCode: res.statusCode,
    );
  }
}
