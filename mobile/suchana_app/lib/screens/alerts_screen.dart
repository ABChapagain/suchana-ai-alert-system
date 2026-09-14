import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../providers/auth_provider.dart';
import '../providers/data_providers.dart';
import '../utils/errors.dart';
import '../utils/format.dart';
import '../widgets/async_panel.dart';
import '../widgets/detection_image.dart';
import '../widgets/page_controls.dart';
import 'detection_details_screen.dart';

class AlertsScreen extends ConsumerStatefulWidget {
  const AlertsScreen({super.key});
  @override
  ConsumerState<AlertsScreen> createState() => _AlertsScreenState();
}

class _AlertsScreenState extends ConsumerState<AlertsScreen> {
  int _page = 1;
  final _busy = <String>{};
  Future<void> _acknowledge(String id) async {
    setState(() => _busy.add(id));
    try {
      await ref.read(apiProvider).patch('/alerts/$id/acknowledge');
      if (!mounted) return;
      ref.invalidate(alertsProvider);
      ref.invalidate(dashboardProvider);
      ref.invalidate(detailProvider);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(friendlyError(error))));
      }
    } finally {
      if (mounted) setState(() => _busy.remove(id));
    }
  }

  @override
  Widget build(BuildContext context) => AsyncPanel(
    value: ref.watch(alertsProvider(_page)),
    retry: () => ref.invalidate(alertsProvider(_page)),
    data: (data) => Column(
      children: [
        Expanded(
          child: RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(alertsProvider(_page));
            },
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(16),
              children: [
                if (data.items.isEmpty)
                  const Padding(
                    padding: EdgeInsets.all(32),
                    child: Text('No alerts on this page.'),
                  ),
                for (final item in data.items)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Icon(
                                item.status == 'unread'
                                    ? Icons.warning_amber_rounded
                                    : Icons.check_circle_outline,
                                color: item.status == 'unread'
                                    ? const Color(0xffa15c0c)
                                    : const Color(0xff285448),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  item.message,
                                  style: Theme.of(
                                    context,
                                  ).textTheme.titleMedium,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 12),
                          if (item.detection != null)
                            Row(
                              children: [
                                DetectionImage(
                                  path: item.detection!.imageUrl,
                                  height: 70,
                                  width: 90,
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Text(
                                    '${confidenceText(item.detection!.confidence)} confidence\n${displayTime(item.detection!.detectedAt)}',
                                  ),
                                ),
                              ],
                            )
                          else
                            Text(displayTime(item.createdAt)),
                          const SizedBox(height: 8),
                          Text(
                            item.status == 'unread'
                                ? 'Unread alert'
                                : 'Acknowledged',
                          ),
                          Wrap(
                            spacing: 8,
                            children: [
                              TextButton(
                                onPressed: () => Navigator.of(context).push(
                                  MaterialPageRoute(
                                    builder: (_) => DetectionDetailsScreen(
                                      id: item.detectionId,
                                    ),
                                  ),
                                ),
                                child: const Text('View detection'),
                              ),
                              if (item.status == 'unread')
                                FilledButton.tonal(
                                  onPressed: _busy.contains(item.id)
                                      ? null
                                      : () => _acknowledge(item.id),
                                  child: Text(
                                    _busy.contains(item.id)
                                        ? 'Saving…'
                                        : 'Acknowledge',
                                  ),
                                ),
                            ],
                          ),
                        ],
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
