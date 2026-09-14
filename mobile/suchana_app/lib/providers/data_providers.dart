import 'dart:typed_data';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/alert.dart';
import '../models/dashboard.dart';
import '../models/detection.dart';
import '../models/monitoring_settings.dart';
import '../models/page_result.dart';
import 'auth_provider.dart';

final dashboardProvider = FutureProvider.autoDispose<Dashboard>(
  (ref) async => Dashboard.fromJson(
    await ref.watch(apiProvider).get('/dashboard/summary'),
  ),
);
final settingsProvider = FutureProvider.autoDispose<MonitoringSettings>(
  (ref) async => MonitoringSettings.fromJson(
    await ref.watch(apiProvider).get('/settings'),
  ),
);
final detectionsProvider = FutureProvider.autoDispose
    .family<PageResult<Detection>, int>(
      (ref, page) async => PageResult.parse(
        await ref
            .watch(apiProvider)
            .get('/detections', query: {'page': page, 'page_size': 20}),
        Detection.fromJson,
      ),
    );
final alertsProvider = FutureProvider.autoDispose
    .family<PageResult<ElephantAlert>, int>(
      (ref, page) async => PageResult.parse(
        await ref
            .watch(apiProvider)
            .get('/alerts', query: {'page': page, 'page_size': 20}),
        ElephantAlert.fromJson,
      ),
    );
final detailProvider = FutureProvider.autoDispose.family<Detection, String>(
  (ref, id) async =>
      Detection.fromJson(await ref.watch(apiProvider).get('/detections/$id')),
);
final imageProvider = FutureProvider.autoDispose.family<Uint8List, String>(
  (ref, path) => ref.watch(apiProvider).image(path),
);
