import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lifelink_ai/app/router.dart';
import 'package:lifelink_ai/features/auth/domain/auth_user.dart';
import 'package:lifelink_ai/features/auth/domain/auth_repository.dart';
import 'package:lifelink_ai/features/auth/presentation/pages/login_page.dart';
import 'package:lifelink_ai/features/auth/presentation/pages/register_page.dart';
import 'package:lifelink_ai/features/auth/presentation/pages/public_home_page.dart';
import 'package:lifelink_ai/features/auth/presentation/providers/auth_providers.dart';

void main() {
  testWidgets('login form displays required validation errors', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authProvider.overrideWith(
            () => _FixedAuthNotifier(const AuthState(loading: false)),
          ),
        ],
        child: const MaterialApp(home: LoginPage()),
      ),
    );
    await tester.pump();
    await tester.tap(find.text('Sign in'));
    await tester.pump();

    expect(find.text('Enter your email'), findsOneWidget);
    expect(find.text('Enter your password'), findsOneWidget);
  });

  testWidgets('registration form validates all required fields', (
    tester,
  ) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authProvider.overrideWith(
            () => _FixedAuthNotifier(const AuthState(loading: false)),
          ),
        ],
        child: const MaterialApp(home: RegisterPage()),
      ),
    );
    await tester.pump();
    await tester.tap(find.text('Register'));
    await tester.pump();

    expect(find.text('Enter your full name'), findsOneWidget);
    expect(find.text('Enter your email'), findsOneWidget);
    expect(find.text('Enter your phone number'), findsOneWidget);
  });

  test('all supported role values are recognized', () {
    expect(UserRole.fromValue('public_user'), UserRole.publicUser);
    expect(
      UserRole.fromValue('emergency_operator'),
      UserRole.emergencyOperator,
    );
    expect(UserRole.fromValue('ambulance_staff'), UserRole.ambulanceStaff);
    expect(UserRole.fromValue('hospital_staff'), UserRole.hospitalStaff);
    expect(UserRole.fromValue('unknown'), isNull);
  });

  test('backend login response maps token and contract user fields', () {
    final session = AuthSession.fromJson({
      'access_token': 'signed-token',
      'token_type': 'bearer',
      'user': {
        'id': 42,
        'name': 'Staff Member',
        'email': 'staff@example.com',
        'phone': '9876543210',
        'role': 'emergency_operator',
      },
    });

    expect(session.token, 'signed-token');
    expect(session.user.id, '42');
    expect(session.user.fullName, 'Staff Member');
    expect(session.user.phoneNumber, '9876543210');
    expect(session.user.role, UserRole.emergencyOperator);
  });

  testWidgets('fresh app opens to public registration', (tester) async {
    final container = _routerContainer(
      const AuthState(loading: false, onboardingComplete: false),
    );
    addTearDown(container.dispose);
    container.read(appRouterProvider);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const _RouterTestApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Create account'), findsOneWidget);
  });

  testWidgets('existing public user can choose login on first installation', (
    tester,
  ) async {
    final container = _routerContainer(const AuthState(loading: false));
    addTearDown(container.dispose);
    final router = container.read(appRouterProvider);
    router.go('/account/login');

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const _RouterTestApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Account sign in'), findsOneWidget);
  });

  testWidgets('anonymous user is redirected from staff routes to staff login', (
    tester,
  ) async {
    final container = _routerContainer(const AuthState(loading: false));
    addTearDown(container.dispose);
    final router = container.read(appRouterProvider);
    router.go('/operator');

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const _RouterTestApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Staff access'), findsOneWidget);
  });

  testWidgets('public account cannot enter staff routes', (tester) async {
    final container = _routerContainer(
      const AuthState(
        loading: false,
        onboardingComplete: true,
        user: AuthUser(
          id: 'public-id',
          fullName: 'Public User',
          email: 'public@example.com',
          role: UserRole.publicUser,
        ),
      ),
    );
    addTearDown(container.dispose);
    final router = container.read(appRouterProvider);
    router.go('/hospital');

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const _RouterTestApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.byType(PublicHomePage), findsOneWidget);
    expect(find.text('Hospital Staff'), findsNothing);
  });

  testWidgets('staff session opens role home and logout returns staff login', (
    tester,
  ) async {
    final container = _routerContainer(
      const AuthState(
        loading: false,
        user: AuthUser(
          id: 'staff-id',
          fullName: 'Operator',
          email: 'operator@example.com',
          role: UserRole.emergencyOperator,
        ),
      ),
    );
    addTearDown(container.dispose);
    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const _RouterTestApp(),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Emergency Operator'), findsOneWidget);
    await tester.tap(find.byTooltip('Logout'));
    await tester.pumpAndSettle();

    expect(find.text('Staff access'), findsOneWidget);
  });

  testWidgets('restored staff session exits startup state to its role home', (
    tester,
  ) async {
    final container = ProviderContainer(
      overrides: [authProvider.overrideWith(_RestoringStaffNotifier.new)],
    );
    addTearDown(container.dispose);

    await tester.pumpWidget(
      UncontrolledProviderScope(
        container: container,
        child: const _RouterTestApp(),
      ),
    );
    expect(find.byType(CircularProgressIndicator), findsOneWidget);

    await tester.pump();
    await tester.pumpAndSettle();
    expect(find.text('Ambulance Staff'), findsNWidgets(2));
  });
}

ProviderContainer _routerContainer(AuthState state) {
  return ProviderContainer(
    overrides: [authProvider.overrideWith(() => _FixedAuthNotifier(state))],
  );
}

class _FixedAuthNotifier extends AuthNotifier {
  _FixedAuthNotifier(this.initialState);

  final AuthState initialState;

  @override
  AuthState build() => initialState;

  @override
  Future<void> logout() async {
    state = const AuthState(loading: false, loggedOut: true);
  }
}

class _RestoringStaffNotifier extends AuthNotifier {
  @override
  AuthState build() {
    Future<void>.microtask(() {
      state = const AuthState(
        loading: false,
        user: AuthUser(
          id: 'ambulance-id',
          fullName: 'Ambulance Staff',
          email: 'staff@example.com',
          role: UserRole.ambulanceStaff,
        ),
      );
    });
    return const AuthState(loading: true);
  }
}

class _RouterTestApp extends ConsumerWidget {
  const _RouterTestApp();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MaterialApp.router(routerConfig: ref.watch(appRouterProvider));
  }
}
