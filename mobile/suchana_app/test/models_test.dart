import 'package:flutter_test/flutter_test.dart';
import 'package:suchana_app/models/alert.dart';
import 'package:suchana_app/models/detection.dart';
import 'package:suchana_app/models/monitoring_settings.dart';

Map<String, dynamic> detectionJson() => {
  'id': 'abc',
  'detected_class': 'elephant',
  'image_url': '/api/v1/media/image.jpg',
  'camera_source': 'webcam',
  'model_name': 'yolo11n.pt',
  'confidence': .87,
  'detected_at': '2026-09-14T10:00:00Z',
  'alert_generated': true,
};

void main() {
  test('Detection parses confidence and UTC time', () {
    final detection = Detection.fromJson(detectionJson());
    expect(detection.confidence, .87);
    expect(detection.detectedAt.isUtc, isTrue);
    expect(detection.label, 'elephant');
  });
  test('Malformed detection is rejected', () {
    expect(() => Detection.fromJson({}), throwsA(isA<TypeError>()));
    expect(
      () => Detection.fromJson({...detectionJson(), 'confidence': 2}),
      throwsFormatException,
    );
  });
  test('Alert includes detection and acknowledgement state', () {
    final alert = ElephantAlert.fromJson({
      'id': 'alert',
      'detection_id': 'abc',
      'message': 'Warning: Elephant detected!',
      'status': 'unread',
      'created_at': '2026-09-14T10:00:00Z',
      'detection': detectionJson(),
    });
    expect(alert.status, 'unread');
    expect(alert.detection?.id, 'abc');
  });
  test('Settings validation respects boundaries and finite values', () {
    for (final value in ['.10', '.60', '.99']) {
      expect(MonitoringSettings.validateThreshold(value), isNull);
    }
    for (final value in ['', 'NaN', '.09', '1', 'Infinity']) {
      expect(MonitoringSettings.validateThreshold(value), isNotNull);
    }
    for (final value in ['1', '30', '3600']) {
      expect(MonitoringSettings.validateCooldown(value), isNull);
    }
    for (final value in ['0', '3601', '1.5', 'bad']) {
      expect(MonitoringSettings.validateCooldown(value), isNotNull);
    }
  });
}
