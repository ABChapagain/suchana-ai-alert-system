import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mocktail/mocktail.dart';
import 'package:suchana_app/providers/auth_provider.dart';
import 'package:suchana_app/services/api_service.dart';
import 'package:suchana_app/services/token_store.dart';

class MockApi extends Mock implements ApiService {}

class MockStore extends Mock implements TokenStore {}

void main() {
  test('Restores account, then clears persisted token on logout', () async {
    final api = MockApi();
    final store = MockStore();
    when(() => store.read()).thenAnswer((_) async => 'stored-token');
    when(() => api.token).thenReturn('stored-token');
    when(() => api.get('/auth/me')).thenAnswer(
      (_) async => {
        'id': 'admin',
        'name': 'Admin',
        'email': 'admin@example.com',
        'role': 'admin',
      },
    );
    when(() => store.clear()).thenAnswer((_) async {});
    final container = ProviderContainer(
      overrides: [
        apiProvider.overrideWithValue(api),
        tokenStoreProvider.overrideWithValue(store),
      ],
    );
    addTearDown(container.dispose);
    final account = await container.read(authProvider.future);
    expect(account?.email, 'admin@example.com');
    await container.read(authProvider.notifier).logout();
    expect(container.read(authProvider).asData?.value, isNull);
    verify(() => store.clear()).called(1);
  });
  test('Empty storage yields signed-out state', () async {
    final api = MockApi();
    final store = MockStore();
    when(() => store.read()).thenAnswer((_) async => null);
    when(() => api.token).thenReturn(null);
    final container = ProviderContainer(
      overrides: [
        apiProvider.overrideWithValue(api),
        tokenStoreProvider.overrideWithValue(store),
      ],
    );
    addTearDown(container.dispose);
    expect(await container.read(authProvider.future), isNull);
    verifyNever(() => api.get('/auth/me'));
  });
}
