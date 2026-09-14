import 'dart:typed_data';
import 'package:dio/dio.dart';
import '../config/environment.dart';

class ApiService {
  final Dio dio;
  String? token;
  void Function()? onUnauthorized;
  ApiService({Dio? client})
    : dio =
          client ??
          Dio(
            BaseOptions(
              baseUrl: Environment.apiBaseUrl,
              connectTimeout: const Duration(seconds: 8),
              receiveTimeout: const Duration(seconds: 12),
              sendTimeout: const Duration(seconds: 12),
            ),
          ) {
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (token != null) options.headers['Authorization'] = 'Bearer $token';
          handler.next(options);
        },
        onError: (error, handler) {
          if (error.response?.statusCode == 401 &&
              !error.requestOptions.path.startsWith('/api/v1/auth/')) {
            onUnauthorized?.call();
          }
          handler.next(error);
        },
      ),
    );
  }

  Future<Map<String, dynamic>> get(
    String path, {
    Map<String, dynamic>? query,
  }) async =>
      _map((await dio.get('/api/v1$path', queryParameters: query)).data);
  Future<Map<String, dynamic>> post(
    String path,
    Map<String, dynamic> data,
  ) async => _map((await dio.post('/api/v1$path', data: data)).data);
  Future<Map<String, dynamic>> patch(
    String path, [
    Map<String, dynamic>? data,
  ]) async => _map((await dio.patch('/api/v1$path', data: data)).data);
  Future<Uint8List> image(String path) async {
    // Only relative media paths are accepted: never forward credentials to arbitrary hosts.
    if (!RegExp(r'^/api/v1/media/[a-f0-9]{32}\.jpg$').hasMatch(path)) {
      throw const FormatException('Invalid image path');
    }
    final result = await dio.get<List<int>>(
      path,
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(result.data!);
  }

  Map<String, dynamic> _map(dynamic value) {
    if (value is! Map<String, dynamic>) {
      throw const FormatException('Malformed server response');
    }
    return value;
  }

  void dispose() => dio.close(force: true);
}
