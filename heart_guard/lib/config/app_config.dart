/// Compile-time configuration supplied with `--dart-define`.
class AppConfig {
  const AppConfig({required this.apiBaseUrl});

  /// Reads `API_BASE_URL` (default: the local development backend).
  ///
  /// Example: `flutter run --dart-define=API_BASE_URL=http://127.0.0.1:5001/api/v1`
  factory AppConfig.fromEnvironment() {
    return const AppConfig(
      apiBaseUrl: String.fromEnvironment(
        'API_BASE_URL',
        defaultValue: 'http://127.0.0.1:5001/api/v1',
      ),
    );
  }

  /// Base URL of the CardioMonitoring REST API, including the `/api/v1` prefix.
  final String apiBaseUrl;
}
