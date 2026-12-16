import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/config/app_config.dart';
import '../../../../core/network/dio_client.dart';
import '../../../../core/storage/token_storage.dart';
import '../../data/auth_api_service.dart';
import '../../data/mock_auth_repository.dart';
import '../../data/real_auth_repository.dart';
import '../../domain/auth_repository.dart';
import '../../domain/auth_user.dart';

final tokenStorageProvider = Provider<TokenStorage>((ref) => TokenStorage());

final dioClientProvider = Provider<DioClient>(
  (ref) => DioClient(ref.watch(tokenStorageProvider)),
);

final authRepositoryProvider = Provider<AuthRepository>((ref) {
  final storage = ref.watch(tokenStorageProvider);
  if (AppConfig.useMockAuth) {
    return MockAuthRepository(storage);
  }
  return RealAuthRepository(
    AuthApiService(ref.watch(dioClientProvider).dio),
    storage,
  );
});

class AuthState {
  const AuthState({
    this.user,
    this.loading = true,
    this.error,
    this.loggedOut = false,
    this.onboardingComplete = false,
  });

  final AuthUser? user;
  final bool loading;
  final String? error;
  final bool loggedOut;
  final bool onboardingComplete;

  bool get authenticated => user != null;

  AuthState copyWith({
    AuthUser? user,
    bool? loading,
    String? error,
    bool? loggedOut,
    bool? onboardingComplete,
  }) {
    return AuthState(
      user: user,
      loading: loading ?? this.loading,
      error: error,
      loggedOut: loggedOut ?? this.loggedOut,
      onboardingComplete: onboardingComplete ?? this.onboardingComplete,
    );
  }
}

class AuthNotifier extends Notifier<AuthState> {
  @override
  AuthState build() {
    _restore();
    return const AuthState(loading: true);
  }

  AuthRepository get _repository => ref.read(authRepositoryProvider);

  Future<void> _restore() async {
    var onboardingComplete = false;
    try {
      onboardingComplete = await ref
          .read(tokenStorageProvider)
          .hasCompletedOnboarding();
      final user = await _repository.restoreSession();
      final hasCompletedOnboarding = onboardingComplete || user != null;
      if (user != null && !onboardingComplete) {
        await ref.read(tokenStorageProvider).markOnboardingComplete();
      }
      state = AuthState(
        user: user,
        loading: false,
        onboardingComplete: hasCompletedOnboarding,
      );
    } catch (error) {
      state = AuthState(
        loading: false,
        error: error.toString(),
        onboardingComplete: onboardingComplete,
      );
    }
  }

  Future<bool> login({required String email, required String password}) async {
    state = state.copyWith(loading: true, error: null);
    try {
      final session = await _repository.login(email: email, password: password);
      final onboardingComplete =
          state.onboardingComplete || session.user.role == UserRole.publicUser;
      if (onboardingComplete && !state.onboardingComplete) {
        await ref.read(tokenStorageProvider).markOnboardingComplete();
      }
      state = AuthState(
        user: session.user,
        loading: false,
        onboardingComplete: onboardingComplete,
      );
      return true;
    } catch (error) {
      state = AuthState(
        loading: false,
        error: error.toString(),
        onboardingComplete: state.onboardingComplete,
      );
      return false;
    }
  }

  Future<bool> register({
    required String fullName,
    required String email,
    required String phoneNumber,
    required String password,
  }) async {
    state = state.copyWith(loading: true, error: null);
    try {
      await _repository.register(
        fullName: fullName,
        email: email,
        phoneNumber: phoneNumber,
        password: password,
      );
      await ref.read(tokenStorageProvider).markOnboardingComplete();
      state = const AuthState(loading: false, onboardingComplete: true);
      return true;
    } catch (error) {
      state = AuthState(
        loading: false,
        error: error.toString(),
        onboardingComplete: state.onboardingComplete,
      );
      return false;
    }
  }

  Future<void> logout() async {
    await _repository.logout();
    state = AuthState(
      loading: false,
      loggedOut: true,
      onboardingComplete: state.onboardingComplete,
    );
  }
}

final authProvider = NotifierProvider<AuthNotifier, AuthState>(
  AuthNotifier.new,
);
