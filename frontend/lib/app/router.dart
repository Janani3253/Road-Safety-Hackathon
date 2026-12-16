import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../features/auth/domain/auth_user.dart';
import '../features/auth/presentation/pages/login_page.dart';
import '../features/auth/presentation/pages/register_page.dart';
import '../features/auth/presentation/pages/public_home_page.dart';
import '../features/auth/presentation/pages/integration_placeholder_page.dart';
import '../features/auth/presentation/pages/first_aid_page.dart';
import '../features/auth/presentation/pages/public_account_page.dart';
import '../features/auth/presentation/pages/role_home_page.dart';
import '../features/auth/presentation/providers/auth_providers.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final router = GoRouter(
    initialLocation: '/',
    refreshListenable: RouterRefresh(ref),
    redirect: (context, state) {
      final auth = ref.read(authProvider);
      final location = state.matchedLocation;
      if (auth.loading) return location == '/starting' ? null : '/starting';

      final loginRoute =
          location == '/staff/login' ||
          location == '/account/login' ||
          location == '/login';
      final registering = location == '/register';

      if (location == '/starting') {
        if (auth.user != null) return _rolePath(auth.user!.role);
        return auth.onboardingComplete ? '/account/login' : '/register';
      }

      final staffRole = auth.user?.role;
      final staffDestination =
          staffRole == null || staffRole == UserRole.publicUser
          ? null
          : _rolePath(staffRole);
      final requestedStaffDestination = _protectedDestination(location);

      if (requestedStaffDestination != null) {
        if (staffDestination == null) {
          return auth.user == null ? '/staff/login' : '/';
        }
        return requestedStaffDestination == staffDestination
            ? null
            : staffDestination;
      }

      if (loginRoute || registering) {
        if (staffDestination != null) return staffDestination;
        if (auth.user != null) return '/';
        if (registering && auth.onboardingComplete) {
          return '/account/login';
        }
        return null;
      }

      if (location == '/') {
        if (auth.user?.role == UserRole.publicUser) return null;
        if (staffDestination != null) return staffDestination;
        return _publicEntryPath(auth);
      }

      if (auth.user == null) {
        return _publicEntryPath(auth);
      }
      if (staffDestination != null) {
        return staffDestination;
      }

      return null;
    },
    routes: [
      GoRoute(
        path: '/starting',
        builder: (context, state) =>
            const Scaffold(body: Center(child: CircularProgressIndicator())),
      ),
      GoRoute(path: '/', builder: (context, state) => const PublicHomePage()),
      GoRoute(
        path: '/staff/login',
        builder: (context, state) => const LoginPage(title: 'Staff access'),
      ),
      GoRoute(
        path: '/account/login',
        builder: (context, state) => const LoginPage(title: 'Account sign in'),
      ),
      GoRoute(path: '/login', redirect: (context, state) => '/staff/login'),
      GoRoute(
        path: '/register',
        builder: (context, state) => const RegisterPage(),
      ),
      GoRoute(
        path: '/account',
        builder: (context, state) => const PublicAccountPage(),
      ),
      GoRoute(
        path: '/integration/:feature',
        builder: (context, state) => IntegrationPlaceholderPage(
          feature: state.pathParameters['feature']!,
        ),
      ),
      GoRoute(
        path: '/first-aid',
        builder: (context, state) => const FirstAidPage(),
      ),
      GoRoute(
        path: '/operator',
        builder: (context, state) =>
            const RoleHomePage(role: UserRole.emergencyOperator),
      ),
      GoRoute(
        path: '/ambulance',
        builder: (context, state) =>
            const RoleHomePage(role: UserRole.ambulanceStaff),
      ),
      GoRoute(
        path: '/hospital',
        builder: (context, state) =>
            const RoleHomePage(role: UserRole.hospitalStaff),
      ),
    ],
  );
  ref.onDispose(router.dispose);
  return router;
});

String _publicEntryPath(AuthState auth) =>
    auth.onboardingComplete ? '/account/login' : '/register';

String _rolePath(UserRole role) {
  return switch (role) {
    UserRole.publicUser => '/',
    UserRole.emergencyOperator => '/operator',
    UserRole.ambulanceStaff => '/ambulance',
    UserRole.hospitalStaff => '/hospital',
  };
}

String? _protectedDestination(String location) {
  if (location == '/operator') return '/operator';
  if (location == '/ambulance') return '/ambulance';
  if (location == '/hospital') return '/hospital';
  return null;
}

class RouterRefresh extends ChangeNotifier {
  RouterRefresh(this._ref) {
    _ref.listen<AuthState>(authProvider, (_, _) => notifyListeners());
  }

  final Ref _ref;
}
