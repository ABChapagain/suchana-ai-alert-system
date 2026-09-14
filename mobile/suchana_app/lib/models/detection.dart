class Detection {
  final String id, label, imageUrl, cameraSource, modelName;
  final double confidence;
  final DateTime detectedAt;
  final bool alertGenerated;
  final String? alertStatus;

  const Detection({
    required this.id,
    required this.label,
    required this.imageUrl,
    required this.cameraSource,
    required this.modelName,
    required this.confidence,
    required this.detectedAt,
    required this.alertGenerated,
    this.alertStatus,
  });

  factory Detection.fromJson(Map<String, dynamic> json) {
    final confidence = (json['confidence'] as num).toDouble();
    if (!confidence.isFinite || confidence < 0 || confidence > 1) {
      throw const FormatException('Invalid confidence');
    }
    return Detection(
      id: json['id'] as String,
      label: json['detected_class'] as String,
      imageUrl: json['image_url'] as String,
      cameraSource: json['camera_source'] as String,
      modelName: json['model_name'] as String,
      confidence: confidence,
      detectedAt: DateTime.parse(json['detected_at'] as String),
      alertGenerated: json['alert_generated'] as bool,
      alertStatus:
          (json['alert'] as Map<String, dynamic>?)?['status'] as String?,
    );
  }
}
