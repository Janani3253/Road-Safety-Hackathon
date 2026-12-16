import 'auth_user.dart';

abstract class AuthRepository {
  Future<AuthSession> login({required String email, required String password});

  Future<void> register({
    required String fullName,
    required String email,
    required String phoneNumber,
    required String password,
  });

  Future<AuthUser?> restoreSession();

  Future<void> logout();
}

class AuthSession {
  const AuthSession({required this.token, required this.user});

  final String token;
  final AuthUser user;

  Map<String, dynamic> toJson() => {'token': token, 'user': user.toJson()};

  factory AuthSession.fromJson(Map<String, dynamic> json) => AuthSession(
    token: (json['token'] ?? json['access_token']) as String,
    user: AuthUser.fromJson(Map<String, dynamic>.from(json['user'] as Map)),
  );
}
