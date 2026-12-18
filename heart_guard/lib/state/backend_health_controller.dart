import 'package:flutter/foundation.dart';

import '../models/backend_health.dart';
import '../services/health_api.dart';

enum HealthLoadState { idle, loading, loaded, failed }

class BackendHealthController extends ChangeNotifier {
  BackendHealthController(this._api);

  final HealthApi _api;

  HealthLoadState _state = HealthLoadState.idle;
  BackendHealth? _health;
  ApiException? _error;
  DateTime? _checkedAt;
  bool _disposed = false;

  HealthLoadState get state => _state;
  bool get isLoading => _state == HealthLoadState.loading;

  /// The latest report. Cleared when a refresh fails, so stale status is never
  /// presented as current.
  BackendHealth? get health => _health;
  ApiException? get error => _error;

  /// Device time of the last completed attempt.
  DateTime? get checkedAt => _checkedAt;
  Uri get endpoint => _api.healthUri;

  Future<void> refresh() async {
    if (_state == HealthLoadState.loading) {
      return;
    }
    _state = HealthLoadState.loading;
    notifyListeners();
    try {
      _health = await _api.fetchHealth();
      _error = null;
      _state = HealthLoadState.loaded;
    } on ApiException catch (error) {
      _health = null;
      _error = error;
      _state = HealthLoadState.failed;
    }
    _checkedAt = DateTime.now();
    if (!_disposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
