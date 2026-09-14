import 'detection.dart';

class ElephantAlert {
  final String id, detectionId, message, status;
  final DateTime createdAt;
  final Detection? detection;
  const ElephantAlert({
    required this.id,
    required this.detectionId,
    required this.message,
    required this.status,
    required this.createdAt,
    this.detection,
  });
  factory ElephantAlert.fromJson(Map<String, dynamic> json) {
    final status = json['status'] as String;
    if (!{'unread', 'acknowledged'}.contains(status)) {
      throw const FormatException('Invalid alert status');
    }
    return ElephantAlert(
      id: json['id'] as String,
      detectionId: json['detection_id'] as String,
      message: json['message'] as String,
      status: status,
      createdAt: DateTime.parse(json['created_at'] as String),
      detection: json['detection'] == null
          ? null
          : Detection.fromJson(json['detection'] as Map<String, dynamic>),
    );
  }
}
