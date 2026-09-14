import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:suchana_app/models/dashboard.dart';
import 'package:suchana_app/providers/data_providers.dart';
import 'package:suchana_app/screens/dashboard_screen.dart';
import 'package:suchana_app/screens/login_screen.dart';

void main() {
  testWidgets('Login validates empty fields', (tester) async {
    await tester.pumpWidget(
      const ProviderScope(child: MaterialApp(home: LoginScreen())),
    );
    await tester.tap(find.text('Sign in'));
    await tester.pump();
    expect(find.text('Enter a valid email'), findsOneWidget);
    expect(find.text('Enter your password'), findsOneWidget);
  });
  testWidgets('Dashboard shows loading state', (tester) async {
    final pending = Completer<Dashboard>();
    await tester.pumpWidget(
      ProviderScope(
        retry: (count, error) => null,
        overrides: [dashboardProvider.overrideWith((ref) => pending.future)],
        child: const MaterialApp(home: Scaffold(body: DashboardScreen())),
      ),
    );
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
  });
  testWidgets('Dashboard offers retry after malformed response', (
    tester,
  ) async {
    await tester.pumpWidget(
      ProviderScope(
        retry: (count, error) => null,
        overrides: [
          dashboardProvider.overrideWith(
            (ref) => Future<Dashboard>.error(const FormatException('bad')),
          ),
        ],
        child: const MaterialApp(home: Scaffold(body: DashboardScreen())),
      ),
    );
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Retry'), findsOneWidget);
    expect(
      find.text('The server returned unexpected data. Please retry.'),
      findsOneWidget,
    );
  });
}
