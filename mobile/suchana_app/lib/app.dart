import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'providers/auth_provider.dart';
import 'screens/home_screen.dart';
import 'screens/login_screen.dart';
import 'screens/splash_screen.dart';
import 'utils/errors.dart';
import 'widgets/async_panel.dart';

class SuchanaApp extends ConsumerWidget {
  const SuchanaApp({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(authProvider);
    return MaterialApp(
      // A changed session resets nested routes, keeping expired sessions off detail screens.
      key: ValueKey(session.asData?.value?.id ?? 'signed-out'),
      title: 'Suchana',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff285448)),
        scaffoldBackgroundColor: const Color(0xfff6f7f3),
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xfff6f7f3),
          centerTitle: false,
        ),
        inputDecorationTheme: const InputDecorationTheme(
          border: OutlineInputBorder(),
        ),
        cardTheme: const CardThemeData(
          elevation: 0,
          margin: EdgeInsets.symmetric(vertical: 6, horizontal: 3),
        ),
      ),
      home: session.when(
        data: (account) =>
            account == null ? const LoginScreen() : const HomeScreen(),
        loading: () => const SplashScreen(),
        error: (error, stack) => Scaffold(
          body: SafeArea(
            child: Column(
              children: [
                Expanded(
                  child: ErrorPanel(
                    message: friendlyError(error),
                    retry: () => ref.invalidate(authProvider),
                  ),
                ),
                TextButton(
                  onPressed: () => ref.read(authProvider.notifier).logout(),
                  child: const Text('Clear session and sign in'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
