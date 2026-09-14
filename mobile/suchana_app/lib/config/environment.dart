class Environment {
  static const apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
  static const _wsOverride = String.fromEnvironment('WS_BASE_URL');
  static String get wsUrl => _wsOverride.isNotEmpty
      ? _wsOverride
      : '${apiBaseUrl.replaceFirst(RegExp(r'^http'), 'ws')}/ws/alerts';
}
