import 'dart:convert';

import '../../../core/storage/token_storage.dart';
import '../domain/auth_repository.dart';
import '../domain/auth_user.dart';
import 'auth_api_service.dart';

class RealAuthRepository implements AuthRepository {
  RealAuthRepository(this._api, this._storage);

  final AuthApiService _api;
  final TokenStorage _storage;

  @override
  Future<AuthSession> login({
    required String email,
    required String password,
  }) async {
    final response = await _api.login(email: email, password: password);
    final session = AuthSession.fromJson(response);
    await _saveSession(session);
    return session;
  }

  @override
  Future<void> register({
    required String fullName,
    required String email,
    required String phoneNumber,
    required String password,
  }) async {
    await _api.register(
      fullName: fullName,
      email: email,
      phoneNumber: phoneNumber,
      password: password,
    );
  }

  @override
  Future<AuthUser?> restoreSession() async {
    final token = await _storage.readToken();
    if (token == null || token.isEmpty) return null;

    final user = AuthUser.fromJson(await _api.currentUser());
    await _storage.saveSession(
      jsonEncode(AuthSession(token: token, user: user).toJson()),
    );
    return user;
  }

  @override
  Future<void> logout() => _storage.clearSession();

  Future<void> _saveSession(AuthSession session) async {
    await _storage.saveToken(session.token);
    await _storage.saveSession(jsonEncode(session.toJson()));
  }
}
