import 'dart:convert';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:suchana_app/config/environment.dart';
import 'package:suchana_app/main.dart' as app;
import 'package:suchana_app/services/token_store.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets('Synthetic event reaches Android, history, acknowledgement and settings', (tester) async {
    const email = String.fromEnvironment('E2E_EMAIL');
    const password = String.fromEnvironment('E2E_PASSWORD');
    const key = String.fromEnvironment('E2E_DETECTOR_KEY');
    const encodedImage = String.fromEnvironment('E2E_IMAGE');
    expect(email, isNotEmpty, reason: 'Run with the disposable backend and defines.json');
    await const TokenStore().clear();
    app.main();

    Future<void> until(Finder finder) async {
      for (var i = 0; i < 120; i++) {
        await tester.pump(const Duration(milliseconds: 250));
        if (finder.evaluate().isNotEmpty) return;
      }
      expect(finder, findsWidgets);
    }

    await until(find.text('Sign in'));
    await tester.enterText(find.widgetWithText(TextFormField, 'Email'), email);
    await tester.enterText(find.widgetWithText(TextFormField, 'Password'), password);
    await tester.tap(find.text('Sign in'));
    await until(find.text('Live alerts connected'));
    final http = Dio(BaseOptions(baseUrl: Environment.apiBaseUrl));
    final image = base64Decode(encodedImage);
    final response = await http.post('/api/v1/detector/detections',
      options: Options(headers: {'X-Detector-Key': key}), data: FormData.fromMap({
        'event_id': '06e350d5-7472-44cd-a878-1e589095e01a', 'confidence': '.87',
        'detected_at': DateTime.now().toUtc().toIso8601String(), 'camera_source': 'synthetic-e2e',
        'model_name': 'synthetic fixture - no YOLO inference',
        'image': MultipartFile.fromBytes(image, filename: 'synthetic.jpg', contentType: DioMediaType('image', 'jpeg')),
      }));
    expect(response.statusCode, anyOf(200, 201));
    await until(find.text('Warning: Elephant detected!'));
    await tester.tap(find.text('View alerts'));
    await until(find.text('Acknowledge'));
    await tester.tap(find.text('View detection'));
    await until(find.text('87.0%'));
    expect(find.text('synthetic fixture - no YOLO inference'), findsOneWidget);
    await tester.pageBack();
    await tester.pump();
    await tester.tap(find.text('Acknowledge'));
    await until(find.text('Acknowledged'));
    await tester.tap(find.text('History'));
    await until(find.text('Elephant · 87.0%'));
    await tester.tap(find.text('Settings').last);
    await until(find.text('Save settings'));
    await tester.enterText(find.widgetWithText(TextFormField, 'Confidence threshold'), '.75');
    await tester.enterText(find.widgetWithText(TextFormField, 'Alert cooldown (seconds)'), '60');
    await tester.tap(find.text('Save settings'));
    await until(find.text('Settings saved. The detector will refresh them shortly.'));
    final settings = await http.get('/api/v1/detector/settings', options: Options(headers: {'X-Detector-Key': key}));
    expect(settings.data['confidence_threshold'], .75);
    expect(settings.data['alert_cooldown_seconds'], 60);
    http.close();
  });
}
