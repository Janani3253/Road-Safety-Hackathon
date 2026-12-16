import '../../../core/errors/api_error.dart';
import '../../../core/storage/token_storage.dart';
import '../domain/auth_repository.dart';
import '../domain/auth_user.dart';
import 'dart:convert';

class MockAuthRepository implements AuthRepository {
  MockAuthRepository(this._storage);

  final TokenStorage _storage;

  @override
  Future<AuthSession> login({
    required String email,
    required String password,
  }) async {
    await Future<void>.delayed(const Duration(milliseconds: 550));
    if (password == 'wrong') {
      throw const ApiError('Invalid email or password.', statusCode: 401);
    }

    final role = _roleForEmail(email);
    final session = AuthSession(
      token: 'mock-jwt-${DateTime.now().millisecondsSinceEpoch}',
      user: AuthUser(
        id: 'mock-user',
        fullName: _nameForEmail(email),
        email: email,
        role: role,
      ),
    );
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
    await Future<void>.delayed(const Duration(milliseconds: 650));
    if (email.toLowerCase().startsWith('used')) {
      throw const ApiError(
        'An account already exists for this email.',
        statusCode: 409,
      );
    }
    return;
  }

  @override
  Future<AuthUser?> restoreSession() async {
    final json = await _storage.readSession();
    final token = await _storage.readToken();
    if (json == null || token == null) return null;
    try {
      final session = AuthSession.fromJson(
        Map<String, dynamic>.from(jsonDecode(json) as Map),
      );
      if (session.token != token) return null;
      return session.user;
    } on FormatException {
      await _storage.clearSession();
      return null;
    }
  }

  @override
  Future<void> logout() => _storage.clearSession();

  Future<void> _saveSession(AuthSession session) async {
    await _storage.saveToken(session.token);
    await _storage.saveSession(jsonEncode(session.toJson()));
  }

  UserRole _roleForEmail(String email) {
    final value = email.toLowerCase();
    if (value.contains('operator')) return UserRole.emergencyOperator;
    if (value.contains('ambulance')) return UserRole.ambulanceStaff;
    if (value.contains('hospital')) return UserRole.hospitalStaff;
    return UserRole.publicUser;
  }

  String _nameForEmail(String email) {
    final name = email.split('@').first.replaceAll(RegExp(r'[._-]'), ' ');
    if (name.isEmpty) return 'LifeLink User';
    return name
        .split(' ')
        .where((part) => part.isNotEmpty)
        .map((part) => '${part[0].toUpperCase()}${part.substring(1)}')
        .join(' ');
  }
}
