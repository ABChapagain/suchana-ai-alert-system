import 'package:dio/dio.dart';

String friendlyError(Object error) {
  if (error is DioException) {
    if (error.response?.statusCode == 401) {
      return 'Your session expired or the credentials are incorrect. Please sign in again.';
    }
    if (error.type == DioExceptionType.connectionTimeout ||
        error.type == DioExceptionType.receiveTimeout ||
        error.type == DioExceptionType.sendTimeout) {
      return 'The server took too long. Check your connection and retry.';
    }
    if (error.type == DioExceptionType.connectionError) {
      return 'Cannot reach Suchana. Check Wi-Fi and the laptop server.';
    }
    final data = error.response?.data;
    if (data is Map &&
        data['error'] is Map &&
        data['error']['message'] is String) {
      return data['error']['message'] as String;
    }
    return 'The server is unavailable. Please retry.';
  }
  if (error is FormatException || error is TypeError) {
    return 'The server returned unexpected data. Please retry.';
  }
  return 'Something went wrong. Please retry.';
}
