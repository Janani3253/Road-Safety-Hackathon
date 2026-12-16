import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:lifelink_ai/app/router.dart';
import 'package:lifelink_ai/core/storage/token_storage.dart';
import 'package:lifelink_ai/features/auth/domain/auth_repository.dart';
import 'package:lifelink_ai/features/auth/domain/auth_user.dart';
import 'package:lifelink_ai/features/auth/presentation/pages/public_home_page.dart';
import 'package:lifelink_ai/features/auth/presentation/providers/auth_providers.dart';

void main() {
  testWidgets('fresh install registers then opens public login without login', (
    tester,
  ) async {
    final storage = _MemoryTokenStorage();
    final repository = _MemoryAuthRepository(storage);
    final container = _container(storage, repository);
    addTearDown(container.dispose);

    await _pumpApp(tester, container);
    expect(find.text('Create account'), findsOneWidget);

    await _fillRegistrationForm(tester);
    await tester.tap(find.text('Register'));
    await tester.pumpAndSettle();

    expect(find.text('Account sign in'), findsOneWidget);
    expect(repository.registrationCount, 1);
    expect(repository.loginCount, 0);
    expect(storage.onboardingComplete, isTrue);
    expect(storage.token, isNull);
  });

  testWidgets('successful public login navigates to Emergency Help', (
    tester,
  ) async {
    final storage = _MemoryTokenStorage()..onboardingComplete = true;
    final repository = _MemoryAuthRepository(storage);
    final container = _container(storage, repository);
    addTearDown(container.dispose);

    await _pumpApp(tester, container);
    expect(find.text('Account sign in'), findsOneWidget);

    await tester.enterText(
      find.byType(TextFormField).at(0),
      'person@example.com',
    );
    await tester.enterText(find.byType(TextFormField).at(1), 'password123');
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();

    expect(find.byType(PublicHomePage), findsOneWidget);
    expect(find.byKey(const Key('public-sos-button')), findsOneWidget);
    expect(repository.loginCount, 1);
    expect(storage.token, 'test-access-token');
  });

  testWidgets('valid saved session restores Emergency Help after restart', (
    tester,
  ) async {
    final storage = _MemoryTokenStorage()
      ..onboardingComplete = true
      ..token = 'test-access-token';
    final restartedContainer = _container(
      storage,
      _MemoryAuthRepository(storage),
    );
    addTearDown(restartedContainer.dispose);

    await _pumpApp(tester, restartedContainer);

    expect(find.byType(PublicHomePage), findsOneWidget);
    expect(find.byKey(const Key('public-sos-button')), findsOneWidget);
  });

  testWidgets(
    'manual logout confirms, clears credentials, preserves onboarding',
    (tester) async {
      final storage = _MemoryTokenStorage()
        ..onboardingComplete = true
        ..token = 'test-access-token';
      final repository = _MemoryAuthRepository(storage);
      final container = _container(storage, repository);
      addTearDown(container.dispose);

      await _pumpApp(tester, container);
      await tester.tap(find.byKey(const Key('public-account-button')));
      await tester.pumpAndSettle();
      expect(find.text('Account'), findsOneWidget);
      expect(find.text('person@example.com'), findsOneWidget);

      await tester.tap(find.text('Log out'));
      await tester.pumpAndSettle();
      expect(find.text('Log out?'), findsOneWidget);

      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(find.text('Account'), findsOneWidget);
      expect(storage.token, 'test-access-token');

      await tester.tap(find.text('Log out'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton, 'Log out'));
      await tester.pumpAndSettle();

      expect(find.text('Account sign in'), findsOneWidget);
      expect(storage.token, isNull);
      expect(storage.sessionJson, isNull);
      expect(storage.onboardingComplete, isTrue);
    },
  );

  testWidgets('reopening after manual logout shows login, not registration', (
    tester,
  ) async {
    final storage = _MemoryTokenStorage()..onboardingComplete = true;
    final container = _container(storage, _MemoryAuthRepository(storage));
    addTearDown(container.dispose);

    await _pumpApp(tester, container);

    expect(find.text('Account sign in'), findsOneWidget);
    expect(find.text('Create account'), findsNothing);
  });

  testWidgets('already onboarded users cannot return to registration', (
    tester,
  ) async {
    final storage = _MemoryTokenStorage()..onboardingComplete = true;
    final container = _container(storage, _MemoryAuthRepository(storage));
    final router = container.read(appRouterProvider);
    router.go('/register');
    addTearDown(container.dispose);

    await _pumpApp(tester, container);

    expect(find.text('Account sign in'), findsOneWidget);
    expect(find.text('Create account'), findsNothing);
  });

  testWidgets(
    'invalid or expired saved token is not restored as authenticated',
    (tester) async {
      final storage = _MemoryTokenStorage()
        ..onboardingComplete = true
        ..token = 'expired-token';
      final repository = _MemoryAuthRepository(storage, tokenValid: false);
      final container = _container(storage, repository);
      addTearDown(container.dispose);

      await _pumpApp(tester, container);

      expect(find.text('Account sign in'), findsOneWidget);
      expect(find.byType(PublicHomePage), findsNothing);
    },
  );
}

Future<void> _pumpApp(WidgetTester tester, ProviderContainer container) async {
  await tester.pumpWidget(
    UncontrolledProviderScope(
      container: container,
      child: const _AuthRouterApp(),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> _fillRegistrationForm(WidgetTester tester) async {
  final fields = find.byType(TextFormField);
  await tester.enterText(fields.at(0), 'Public User');
  await tester.enterText(fields.at(1), 'person@example.com');
  await tester.enterText(fields.at(2), '9876543210');
  await tester.enterText(fields.at(3), 'password123');
  await tester.enterText(fields.at(4), 'password123');
}

ProviderContainer _container(
  _MemoryTokenStorage storage,
  _MemoryAuthRepository repository,
) {
  return ProviderContainer(
    overrides: [
      tokenStorageProvider.overrideWithValue(storage),
      authRepositoryProvider.overrideWithValue(repository),
    ],
  );
}

class _MemoryTokenStorage extends TokenStorage {
  String? token;
  String? sessionJson;
  bool onboardingComplete = false;

  @override
  Future<String?> readToken() async => token;

  @override
  Future<void> saveToken(String value) async => token = value;

  @override
  Future<String?> readSession() async => sessionJson;

  @override
  Future<void> saveSession(String value) async => sessionJson = value;

  @override
  Future<bool> hasCompletedOnboarding() async => onboardingComplete;

  @override
  Future<void> markOnboardingComplete() async => onboardingComplete = true;

  @override
  Future<void> clearSession() async {
    token = null;
    sessionJson = null;
  }
}

class _MemoryAuthRepository implements AuthRepository {
  _MemoryAuthRepository(this.storage, {this.tokenValid = true});

  final _MemoryTokenStorage storage;
  final bool tokenValid;
  int registrationCount = 0;
  int loginCount = 0;

  static const _user = AuthUser(
    id: 'public-user-id',
    fullName: 'Public User',
    email: 'person@example.com',
    phoneNumber: '9876543210',
    role: UserRole.publicUser,
  );

  @override
  Future<void> register({
    required String fullName,
    required String email,
    required String phoneNumber,
    required String password,
  }) async {
    registrationCount++;
  }

  @override
  Future<AuthSession> login({
    required String email,
    required String password,
  }) async {
    loginCount++;
    const session = AuthSession(token: 'test-access-token', user: _user);
    await storage.saveToken(session.token);
    await storage.saveSession('{"token":"test-access-token"}');
    return session;
  }

  @override
  Future<AuthUser?> restoreSession() async {
    if (storage.token == null || !tokenValid) return null;
    return _user;
  }

  @override
  Future<void> logout() => storage.clearSession();
}

class _AuthRouterApp extends ConsumerWidget {
  const _AuthRouterApp();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MaterialApp.router(routerConfig: ref.watch(appRouterProvider));
  }
}
