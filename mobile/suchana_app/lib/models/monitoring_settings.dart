class MonitoringSettings {
  final double threshold;
  final int cooldown;
  const MonitoringSettings(this.threshold, this.cooldown);
  factory MonitoringSettings.fromJson(Map<String, dynamic> json) =>
      MonitoringSettings(
        (json['confidence_threshold'] as num).toDouble(),
        json['alert_cooldown_seconds'] as int,
      );
  static String? validateThreshold(String? text) {
    final value = double.tryParse(text ?? '');
    return value == null || !value.isFinite || value < .10 || value > .99
        ? 'Enter a number from 0.10 to 0.99'
        : null;
  }

  static String? validateCooldown(String? text) {
    final value = int.tryParse(text ?? '');
    return value == null || value < 1 || value > 3600
        ? 'Enter whole seconds from 1 to 3600'
        : null;
  }
}
