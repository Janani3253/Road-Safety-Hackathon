import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStorage {
  TokenStorage({FlutterSecureStorage? storage})
    : _storage = storage ?? const FlutterSecureStorage();

  static const _tokenKey = 'lifelink_auth_token';
  static const _sessionKey = 'lifelink_auth_session';
  static const _onboardingKey = 'lifelink_public_onboarding_complete';
  final FlutterSecureStorage _storage;

  Future<void> saveToken(String token) =>
      _storage.write(key: _tokenKey, value: token);

  Future<String?> readToken() => _storage.read(key: _tokenKey);

  Future<void> saveSession(String sessionJson) =>
      _storage.write(key: _sessionKey, value: sessionJson);

  Future<String?> readSession() => _storage.read(key: _sessionKey);

  Future<bool> hasCompletedOnboarding() async =>
      await _storage.read(key: _onboardingKey) == 'true';

  Future<void> markOnboardingComplete() =>
      _storage.write(key: _onboardingKey, value: 'true');

  Future<void> clearSession() async {
    await _storage.delete(key: _tokenKey);
    await _storage.delete(key: _sessionKey);
  }
}
