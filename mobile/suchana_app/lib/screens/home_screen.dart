import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../providers/auth_provider.dart';
import '../providers/data_providers.dart';
import '../providers/realtime_provider.dart';
import 'alerts_screen.dart';
import 'dashboard_screen.dart';
import 'history_screen.dart';
import 'settings_screen.dart';

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});
  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen>
    with WidgetsBindingObserver {
  int _index = 0;
  bool _connected = false;
  Timer? _statusTimer;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _statusTimer = Timer.periodic(const Duration(seconds: 15), (_) {
      if (mounted) ref.invalidate(dashboardProvider);
    });
  }

  void _refreshData() {
    ref.invalidate(dashboardProvider);
    ref.invalidate(detectionsProvider);
    ref.invalidate(alertsProvider);
    ref.invalidate(detailProvider);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      ref.invalidate(realtimeProvider);
      _refreshData();
    }
  }

  @override
  void dispose() {
    _statusTimer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(realtimeProvider, (previous, next) {
      final event = next.asData?.value;
      if (event == null) return;
      switch (event['type']) {
        case 'connected':
          setState(() => _connected = true);
          _refreshData();
        case 'connecting':
        case 'disconnected':
          setState(() => _connected = false);
        case 'unauthorized':
          unawaited(ref.read(authProvider.notifier).logout());
        case 'elephant_alert':
          _refreshData();
          ScaffoldMessenger.of(context).hideCurrentSnackBar();
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              duration: const Duration(seconds: 10),
              backgroundColor: const Color(0xff8e4c08),
              content: const Text('Warning: Elephant detected!'),
              action: SnackBarAction(
                label: 'View alerts',
                textColor: Colors.white,
                onPressed: () {
                  Navigator.of(context).popUntil((route) => route.isFirst);
                  setState(() => _index = 1);
                },
              ),
            ),
          );
        case 'data_changed':
          _refreshData();
        case 'settings_changed':
          ref.invalidate(settingsProvider);
      }
    });
    return Scaffold(
      appBar: AppBar(
        title: Text(
          ['Suchana', 'Alerts', 'Detection history', 'Settings'][_index],
        ),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            onPressed: _refreshData,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 8),
            color: _connected
                ? const Color(0xffe5eee8)
                : const Color(0xfff6e9d6),
            child: Row(
              children: [
                Icon(_connected ? Icons.wifi : Icons.wifi_off, size: 16),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    _connected
                        ? 'Live alerts connected'
                        : 'Live alerts disconnected · Reconnecting',
                    style: const TextStyle(fontSize: 12),
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: IndexedStack(
              index: _index,
              children: const [
                DashboardScreen(),
                AlertsScreen(),
                HistoryScreen(),
                SettingsScreen(),
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (index) => setState(() => _index = index),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.dashboard_outlined),
            label: 'Dashboard',
          ),
          NavigationDestination(
            icon: Icon(Icons.notifications_outlined),
            label: 'Alerts',
          ),
          NavigationDestination(icon: Icon(Icons.history), label: 'History'),
          NavigationDestination(icon: Icon(Icons.tune), label: 'Settings'),
        ],
      ),
    );
  }
}
