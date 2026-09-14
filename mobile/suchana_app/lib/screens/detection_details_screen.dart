import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../providers/data_providers.dart';
import '../utils/format.dart';
import '../widgets/async_panel.dart';
import '../widgets/detection_image.dart';

class DetectionDetailsScreen extends ConsumerWidget {
  final String id;
  const DetectionDetailsScreen({super.key, required this.id});
  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    appBar: AppBar(title: const Text('Detection details')),
    body: AsyncPanel(
      value: ref.watch(detailProvider(id)),
      retry: () => ref.invalidate(detailProvider(id)),
      data: (data) => ListView(
        padding: const EdgeInsets.all(20),
        children: [
          DetectionImage(path: data.imageUrl, height: 300),
          const SizedBox(height: 24),
          Text('Elephant', style: Theme.of(context).textTheme.headlineMedium),
          const SizedBox(height: 12),
          _line('Confidence', confidenceText(data.confidence)),
          _line('Detected', displayTime(data.detectedAt)),
          _line('Camera', data.cameraSource),
          _line('Model', data.modelName),
          _line(
            'Alert',
            data.alertStatus ?? (data.alertGenerated ? 'Generated' : 'None'),
          ),
          const SizedBox(height: 20),
          const Text(
            'Confidence is a model score for this detection, not measured model accuracy.',
          ),
        ],
      ),
    ),
  );
  Widget _line(String label, String value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 10),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(fontWeight: FontWeight.bold)),
        const SizedBox(height: 4),
        Text(value),
      ],
    ),
  );
}
