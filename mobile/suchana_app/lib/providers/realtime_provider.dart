import 'dart:async';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../services/realtime_service.dart';
import 'auth_provider.dart';

final realtimeProvider = StreamProvider.autoDispose<Map<String, dynamic>>((
  ref,
) {
  final service = RealtimeService(ref.watch(apiProvider).token!);
  ref.onDispose(service.dispose);
  scheduleMicrotask(service.connect);
  return service.stream;
});
