import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

import '../utils/api_url.dart';

class AuthResult {
  const AuthResult({required this.accessToken, required this.expiresIn});

  final String accessToken;
  final int expiresIn;
}

class HospitalApplicationValidationException implements Exception {
  const HospitalApplicationValidationException(this.errors);

  final List<String> errors;

  @override
  String toString() => errors.isEmpty
      ? 'Please review the hospital application details and try again.'
      : errors.map((error) => '- $error').join('\n');
}

abstract interface class AccessTokenStore {
  Future<String?> read();
  Future<void> write(String token);
  Future<void> clear();
}

class FlutterSecureAccessTokenStore implements AccessTokenStore {
  const FlutterSecureAccessTokenStore(this.storage);

  final FlutterSecureStorage storage;
  static const _tokenKey = 'rescuelpulse_access_token';

  @override
  Future<void> clear() => storage.delete(key: _tokenKey);

  @override
  Future<String?> read() => storage.read(key: _tokenKey);

  @override
  Future<void> write(String token) =>
      storage.write(key: _tokenKey, value: token);
}

class AuthService {
  AuthService({
    http.Client? client,
    FlutterSecureStorage? storage,
  })  : _client = client ?? http.Client(),
        _tokenStore = FlutterSecureAccessTokenStore(
          storage ?? const FlutterSecureStorage(),
        );

  AuthService.withTokenStore({
    required AccessTokenStore tokenStore,
    http.Client? client,
  })  : _client = client ?? http.Client(),
        _tokenStore = tokenStore;

  final http.Client _client;
  final AccessTokenStore _tokenStore;

  Future<void> register({
    required String fullName,
    required String phoneNumber,
    required String email,
    required String password,
    required String emergencyContactName,
    String? emergencyContactRelationship,
    required String emergencyContactPhone,
    required bool emergencyContactConsent,
  }) async {
    final uri = apiUri('/api/v1/auth/register');
    final response = await _client
        .post(
          uri,
          headers: const {'content-type': 'application/json'},
          body: jsonEncode({
            'full_name': fullName,
            'phone_number': phoneNumber,
            'email': email,
            'password': password,
            'emergency_contact_name': emergencyContactName,
            if (emergencyContactRelationship != null &&
                emergencyContactRelationship.trim().isNotEmpty)
              'emergency_contact_relationship':
                  emergencyContactRelationship.trim(),
            'emergency_contact_phone': emergencyContactPhone,
            'emergency_contact_consent': emergencyContactConsent,
          }),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 201) {
      throw http.ClientException(
        'Registration failed (${response.statusCode})',
        uri,
      );
    }
  }

  Future<int> submitHospitalApplication({
    required Map<String, Object?> details,
  }) async {
    final uri = apiUri('/api/v1/hospitals/applications');
    final response = await _client
        .post(
          uri,
          headers: const {'content-type': 'application/json'},
          body: jsonEncode(details),
        )
        .timeout(const Duration(seconds: 15));
    if (response.statusCode == 422) {
      throw _parseHospitalApplicationValidationError(response.body);
    }
    if (response.statusCode != 202) {
      throw http.ClientException(
        'Hospital application failed (${response.statusCode})',
        uri,
      );
    }
    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    final applicationId = payload['application_id'];
    if (applicationId is! int) {
      throw const FormatException(
          'Hospital application response was incomplete.');
    }
    return applicationId;
  }

  Future<AuthResult> login(String email, String password) async {
    final uri = apiUri('/api/v1/auth/login');
    final response = await _client
        .post(
          uri,
          headers: const {'content-type': 'application/json'},
          body: jsonEncode({'email': email, 'password': password}),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 200) {
      throw http.ClientException(
        'Login failed (${response.statusCode})',
        uri,
      );
    }
    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    final token = payload['access_token'];
    final expiresIn = payload['expires_in'];
    if (token is! String || expiresIn is! int) {
      throw const FormatException('Login response was incomplete.');
    }
    await _tokenStore.write(token);
    return AuthResult(accessToken: token, expiresIn: expiresIn);
  }

  Future<String?> readToken() => _tokenStore.read();

  Future<String?> restoreSession() async {
    final token = await readToken();
    if (token == null) return null;
    return await validateSession(token) ? token : null;
  }

  Future<String?> fetchUserRole(String token) async {
    try {
      final uri = apiUri('/api/v1/auth/me');
      final response = await _client.get(
        uri,
        headers: {'authorization': 'Bearer $token'},
      ).timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) return null;
      final payload = jsonDecode(response.body);
      if (payload is Map<String, dynamic> && payload['role'] is String) {
        return payload['role'] as String;
      }
    } on Exception {
      return null;
    }
    return null;
  }

  Future<bool> validateSession(String token) async {
    final uri = apiUri('/api/v1/auth/me');
    final response = await _client.get(
      uri,
      headers: {'authorization': 'Bearer $token'},
    ).timeout(const Duration(seconds: 10));
    if (response.statusCode == 200) return true;
    if (response.statusCode == 401 || response.statusCode == 403) {
      await _tokenStore.clear();
      return false;
    }
    throw http.ClientException(
      'Session validation failed (${response.statusCode})',
      uri,
    );
  }

  Future<void> logout() => _tokenStore.clear();

  void close() => _client.close();
}

HospitalApplicationValidationException _parseHospitalApplicationValidationError(
  String responseBody,
) {
  Object? decoded;
  try {
    decoded = jsonDecode(responseBody);
  } on FormatException {
    return const HospitalApplicationValidationException([]);
  }
  if (decoded is! Map<String, dynamic> || decoded['detail'] is! List) {
    return const HospitalApplicationValidationException([]);
  }

  const fieldLabels = {
    'hospital_name': 'Hospital name',
    'registration_license_id': 'Registration / license ID',
    'address': 'Street address',
    'city': 'City',
    'state': 'State / region',
    'postal_code': 'PIN / postal code',
    'phone': 'Hospital contact phone',
    'emergency_department_phone': 'Emergency department phone',
    'administrator_name': 'Administrator name',
    'email': 'Email',
    'password': 'Password',
    'latitude': 'Latitude',
    'longitude': 'Longitude',
    'facilities': 'Facilities',
    'reported_ambulance_count': 'Ambulance count',
    'emergency_department_status': 'Emergency department readiness',
  };
  final errors = <String>[];
  for (final item in decoded['detail'] as List<Object?>) {
    if (item is! Map<String, dynamic>) continue;
    final location = item['loc'];
    final field =
        location is List && location.isNotEmpty ? location.last.toString() : '';
    final label = fieldLabels[field] ?? 'Application';
    if (field == 'password') {
      errors.add('$label does not meet the registration requirements.');
      continue;
    }
    final message = item['msg'];
    if (message is String && message.isNotEmpty) {
      errors.add('$label: ${message.replaceFirst('Value error, ', '')}');
    }
  }
  return HospitalApplicationValidationException(errors);
}
