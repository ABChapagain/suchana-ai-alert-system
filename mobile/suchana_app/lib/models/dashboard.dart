import 'detection.dart';

class Dashboard {
  final int total, today, unread;
  final bool online, monitoring;
  final DateTime? heartbeat;
  final String? modelName;
  final Detection? latest;
  const Dashboard({
    required this.total,
    required this.today,
    required this.unread,
    required this.online,
    required this.monitoring,
    this.heartbeat,
    this.modelName,
    this.latest,
  });
  factory Dashboard.fromJson(Map<String, dynamic> json) => Dashboard(
    total: json['total_detections'] as int,
    today: json['detections_today'] as int,
    unread: json['unread_alerts'] as int,
    online: json['detector_online'] as bool,
    monitoring: json['monitoring_active'] as bool,
    modelName: json['model_name'] as String?,
    heartbeat: json['last_heartbeat'] == null
        ? null
        : DateTime.parse(json['last_heartbeat'] as String),
    latest: json['latest_detection'] == null
        ? null
        : Detection.fromJson(json['latest_detection'] as Map<String, dynamic>),
  );
}
