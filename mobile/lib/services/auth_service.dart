import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

import '../utils/api_url.dart';

class AuthResult {
  const AuthResult({required this.accessToken, required this.expiresIn});

  final String accessToken;
  final int expiresIn;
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
    required String emergencyContactPhone,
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
            'emergency_contact_phone': emergencyContactPhone,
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
