import 'package:dio/dio.dart';

import '../../../core/config/app_config.dart';
import '../../../core/errors/api_error.dart';

class AuthApiService {
  AuthApiService(this._dio);

  final Dio _dio;

  Future<Map<String, dynamic>> login({
    required String email,
    required String password,
  }) {
    return _post(AppConfig.loginEndpoint, {
      'email': email,
      'password': password,
    });
  }

  Future<Map<String, dynamic>> register({
    required String fullName,
    required String email,
    required String phoneNumber,
    required String password,
  }) {
    return _post(AppConfig.registerEndpoint, {
      'name': fullName,
      'email': email,
      'phone': phoneNumber,
      'password': password,
    });
  }

  Future<Map<String, dynamic>> currentUser() async {
    if (AppConfig.apiBaseUrl.isEmpty) {
      throw const ApiError('Real API mode requires API_BASE_URL.');
    }
    try {
      final response = await _dio.get<dynamic>(AppConfig.currentUserEndpoint);
      return _asJsonObject(response.data);
    } on DioException catch (error) {
      throw _toApiError(error);
    }
  }

  Future<Map<String, dynamic>> _post(
    String endpoint,
    Map<String, dynamic> body,
  ) async {
    if (AppConfig.apiBaseUrl.isEmpty) {
      throw const ApiError('Real API mode requires API_BASE_URL.');
    }
    try {
      final response = await _dio.post<dynamic>(endpoint, data: body);
      return _asJsonObject(response.data);
    } on DioException catch (error) {
      throw _toApiError(error);
    }
  }

  ApiError _toApiError(DioException error) {
    final response = error.response;
    final body = response?.data;
    var message = 'Authentication request failed.';
    if (body is Map && body['detail'] is String) {
      message = body['detail'] as String;
    } else if (body is Map && body['message'] is String) {
      message = body['message'] as String;
    } else if (body is Map && body['detail'] is List) {
      final details = body['detail'] as List;
      if (details.isNotEmpty && details.first is Map) {
        message =
            (details.first as Map)['msg']?.toString() ?? 'Invalid request.';
      }
    } else if (error.type == DioExceptionType.connectionError ||
        error.type == DioExceptionType.unknown) {
      message = 'Unable to connect to the server.';
    }
    return ApiError(message, statusCode: response?.statusCode);
  }

  Map<String, dynamic> _asJsonObject(dynamic data) {
    if (data is Map) return Map<String, dynamic>.from(data);
    throw const ApiError('The server returned an invalid response.');
  }
}
