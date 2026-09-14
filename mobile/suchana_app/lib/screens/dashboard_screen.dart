import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../providers/data_providers.dart';
import '../utils/format.dart';
import '../widgets/async_panel.dart';
import '../widgets/detection_image.dart';
import 'detection_details_screen.dart';

class DashboardScreen extends ConsumerWidget {
  const DashboardScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) => AsyncPanel(
    value: ref.watch(dashboardProvider),
    retry: () => ref.invalidate(dashboardProvider),
    data: (data) => RefreshIndicator(
      onRefresh: () async {
        ref.invalidate(dashboardProvider);
      },
      child: ListView(
        padding: const EdgeInsets.all(20),
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          Text(
            'Monitoring overview',
            style: Theme.of(context).textTheme.headlineSmall,
          ),
          const SizedBox(height: 6),
          const Text('Stay informed. Respond with care.'),
          const SizedBox(height: 20),
          Card(
            color: data.online
                ? const Color(0xffdfede4)
                : const Color(0xffece8df),
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Icon(data.online ? Icons.sensors : Icons.sensors_off),
                      const SizedBox(width: 10),
                      Text(
                        data.online ? 'Detector online' : 'Detector offline',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Text(
                    data.monitoring
                        ? 'Monitoring is active'
                        : 'Monitoring is inactive',
                  ),
                  if (data.heartbeat != null)
                    Text(
                      'Last heartbeat: ${displayTime(data.heartbeat!)}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  if (data.modelName != null)
                    Text(
                      'Model: ${data.modelName}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              _Stat('Total', data.total),
              _Stat('Today (UTC)', data.today),
              _Stat('Unread', data.unread),
            ],
          ),
          const SizedBox(height: 24),
          Text(
            'Latest detection',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 12),
          if (data.latest == null)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Text(
                  'No detections yet. Events will appear here when the detector finds an elephant.',
                ),
              ),
            )
          else
            Card(
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => DetectionDetailsScreen(id: data.latest!.id),
                  ),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      DetectionImage(
                        path: data.latest!.imageUrl,
                        width: double.infinity,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Elephant · ${confidenceText(data.latest!.confidence)} confidence',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 6),
                      Text(displayTime(data.latest!.detectedAt)),
                      const SizedBox(height: 8),
                      const Text('View detection →'),
                    ],
                  ),
                ),
              ),
            ),
          const SizedBox(height: 16),
          const Text(
            'Academic prototype · Camera coverage and model confidence affect detections.',
            style: TextStyle(fontSize: 12),
          ),
        ],
      ),
    ),
  );
}

class _Stat extends StatelessWidget {
  final String label;
  final int value;
  const _Stat(this.label, this.value);
  @override
  Widget build(BuildContext context) => Expanded(
    child: Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 18, horizontal: 6),
        child: Column(
          children: [
            Text('$value', style: Theme.of(context).textTheme.headlineSmall),
            Text(label, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
    ),
  );
}
