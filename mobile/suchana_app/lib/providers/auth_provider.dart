import 'dart:async';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/account.dart';
import '../services/api_service.dart';
import '../services/token_store.dart';

final apiProvider = Provider<ApiService>((ref) {
  final api = ApiService();
  ref.onDispose(api.dispose);
  return api;
});
final tokenStoreProvider = Provider<TokenStore>((ref) => const TokenStore());
final authProvider = AsyncNotifierProvider<AuthController, Account?>(
  AuthController.new,
);

class AuthController extends AsyncNotifier<Account?> {
  @override
  Future<Account?> build() async {
    final api = ref.read(apiProvider);
    api.onUnauthorized = () {
      unawaited(logout());
    };
    api.token = await ref.read(tokenStoreProvider).read();
    if (api.token == null) return null;
    try {
      return Account.fromJson(await api.get('/auth/me'));
    } on DioException catch (error) {
      if (error.response?.statusCode == 401) {
        api.token = null;
        await ref.read(tokenStoreProvider).clear();
        return null;
      }
      rethrow;
    }
  }

  Future<void> login(String email, String password) async {
    final api = ref.read(apiProvider);
    final result = await api.post('/auth/login', {
      'email': email.trim(),
      'password': password,
    });
    api.token = result['access_token'] as String;
    try {
      final account = Account.fromJson(await api.get('/auth/me'));
      await ref.read(tokenStoreProvider).write(api.token!);
      state = AsyncData(account);
    } catch (_) {
      api.token = null;
      rethrow;
    }
  }

  Future<void> logout() async {
    ref.read(apiProvider).token = null;
    try {
      await ref.read(tokenStoreProvider).clear();
      state = const AsyncData(null);
    } catch (error, stack) {
      // Lock the UI if secure storage failed to clear; the user can retry sign-out.
      state = AsyncError(error, stack);
    }
  }
}
