import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStore {
  final FlutterSecureStorage storage;
  const TokenStore([this.storage = const FlutterSecureStorage()]);
  Future<String?> read() => storage.read(key: 'suchana_access_token');
  Future<void> write(String value) =>
      storage.write(key: 'suchana_access_token', value: value);
  Future<void> clear() => storage.delete(key: 'suchana_access_token');
}
