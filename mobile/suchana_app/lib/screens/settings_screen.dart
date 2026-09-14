import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/monitoring_settings.dart';
import '../providers/auth_provider.dart';
import '../providers/data_providers.dart';
import '../utils/errors.dart';
import '../widgets/async_panel.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) => AsyncPanel(
    value: ref.watch(settingsProvider),
    retry: () => ref.invalidate(settingsProvider),
    data: (settings) => _SettingsForm(
      key: ValueKey('${settings.threshold}:${settings.cooldown}'),
      settings: settings,
    ),
  );
}

class _SettingsForm extends ConsumerStatefulWidget {
  final MonitoringSettings settings;
  const _SettingsForm({super.key, required this.settings});
  @override
  ConsumerState<_SettingsForm> createState() => _SettingsFormState();
}

class _SettingsFormState extends ConsumerState<_SettingsForm> {
  final _form = GlobalKey<FormState>();
  late final _threshold = TextEditingController(
    text: widget.settings.threshold.toString(),
  );
  late final _cooldown = TextEditingController(
    text: widget.settings.cooldown.toString(),
  );
  bool _saving = false;
  @override
  void dispose() {
    _threshold.dispose();
    _cooldown.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      await ref.read(apiProvider).patch('/settings', {
        'confidence_threshold': double.parse(_threshold.text),
        'alert_cooldown_seconds': int.parse(_cooldown.text),
      });
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Settings saved. The detector will refresh them shortly.',
          ),
        ),
      );
      ref.invalidate(settingsProvider);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(friendlyError(error))));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final account = ref.watch(authProvider).asData?.value;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          'Detection settings',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        const SizedBox(height: 8),
        const Text(
          'Tune the confidence required for an alert and the interval between events.',
        ),
        const SizedBox(height: 24),
        Form(
          key: _form,
          child: Column(
            children: [
              TextFormField(
                controller: _threshold,
                enabled: !_saving,
                validator: MonitoringSettings.validateThreshold,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Confidence threshold',
                  helperText: '0.10–0.99 · Default 0.60',
                ),
              ),
              const SizedBox(height: 24),
              TextFormField(
                controller: _cooldown,
                enabled: !_saving,
                validator: MonitoringSettings.validateCooldown,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Alert cooldown (seconds)',
                  helperText: '1–3600 seconds · Default 30',
                ),
              ),
              const SizedBox(height: 24),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: _saving ? null : _save,
                  child: Text(_saving ? 'Saving…' : 'Save settings'),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 36),
        const Divider(),
        const SizedBox(height: 16),
        Text('Account', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        Text(account?.name ?? ''),
        Text(account?.email ?? ''),
        Text('Role: ${account?.role ?? "admin"}'),
        const SizedBox(height: 16),
        OutlinedButton.icon(
          onPressed: () => ref.read(authProvider.notifier).logout(),
          icon: const Icon(Icons.logout),
          label: const Text('Sign out'),
        ),
      ],
    );
  }
}
