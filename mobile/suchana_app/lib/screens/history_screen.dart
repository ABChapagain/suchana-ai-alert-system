import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../providers/data_providers.dart';
import '../utils/format.dart';
import '../widgets/async_panel.dart';
import '../widgets/detection_image.dart';
import '../widgets/page_controls.dart';
import 'detection_details_screen.dart';

class HistoryScreen extends ConsumerStatefulWidget {
  const HistoryScreen({super.key});
  @override
  ConsumerState<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends ConsumerState<HistoryScreen> {
  int _page = 1;
  @override
  Widget build(BuildContext context) => AsyncPanel(
    value: ref.watch(detectionsProvider(_page)),
    retry: () => ref.invalidate(detectionsProvider(_page)),
    data: (data) => Column(
      children: [
        Expanded(
          child: RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(detectionsProvider(_page));
            },
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (data.items.isEmpty)
                  const Padding(
                    padding: EdgeInsets.all(32),
                    child: Text('No detections on this page.'),
                  ),
                for (final item in data.items)
                  Card(
                    child: ListTile(
                      contentPadding: const EdgeInsets.all(12),
                      leading: DetectionImage(
                        path: item.imageUrl,
                        height: 60,
                        width: 64,
                      ),
                      title: Text(
                        'Elephant · ${confidenceText(item.confidence)}',
                      ),
                      subtitle: Text(
                        '${displayTime(item.detectedAt)}\n${item.alertGenerated ? "Alert generated" : "No alert"}',
                      ),
                      isThreeLine: true,
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => Navigator.of(context).push(
                        MaterialPageRoute(
                          builder: (_) => DetectionDetailsScreen(id: item.id),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
        PageControls(
          page: _page,
          total: data.total,
          onChanged: (page) => setState(() => _page = page),
        ),
      ],
    ),
  );
}
