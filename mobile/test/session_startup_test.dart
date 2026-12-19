import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:rescuelpulse_ai/screens/splash_screen.dart';
import 'package:rescuelpulse_ai/services/auth_service.dart';

void main() {
  testWidgets('valid saved session navigates directly to the home destination',
      (tester) async {
    final store = _MemoryTokenStore()..token = 'saved-token';
    final service = AuthService.withTokenStore(
      tokenStore: store,
      client: MockClient((_) async => http.Response('{"id":1}', 200)),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: SplashScreen(
          authService: service,
          authenticatedHomeBuilder: (_) => const Scaffold(
            body: Text('Home destination'),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Home destination'), findsOneWidget);
    expect(find.text('Help is closer'), findsNothing);
    service.close();
  });

  testWidgets('expired saved session clears token and opens sign-in',
      (tester) async {
    final store = _MemoryTokenStore()..token = 'expired-token';
    final service = AuthService.withTokenStore(
      tokenStore: store,
      client: MockClient((_) async => http.Response('{}', 401)),
    );
    await tester.pumpWidget(
      MaterialApp(home: SplashScreen(authService: service)),
    );
    await tester.pumpAndSettle();

    expect(store.token, isNull);
    expect(find.text('Authorized login'), findsOneWidget);
    expect(find.text('Register as User or Hospital'), findsOneWidget);
    service.close();
  });

  testWidgets('unauthenticated startup shows Register as User and Register as Hospital',
      (tester) async {
    final store = _MemoryTokenStore();
    final service = AuthService.withTokenStore(
      tokenStore: store,
      client: MockClient((_) async => http.Response('{}', 200)),
    );
    await tester.pumpWidget(
      MaterialApp(home: SplashScreen(authService: service)),
    );
    await tester.pumpAndSettle();

    expect(find.text('Register as User'), findsOneWidget);
    expect(find.text('Register as Hospital'), findsOneWidget);
    expect(find.text('Already have an account? Sign in'), findsOneWidget);
    service.close();
  });

  testWidgets('valid hospital saved session navigates to HospitalMonitoringScreen',
      (tester) async {
    final store = _MemoryTokenStore()..token = 'hospital-token';
    final service = AuthService.withTokenStore(
      tokenStore: store,
      client: MockClient(
        (_) async => http.Response('{"id":4,"role":"hospital"}', 200),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(home: SplashScreen(authService: service)),
    );
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(find.text('Hospital Emergency Monitor'), findsOneWidget);
    service.close();
  });
}

class _MemoryTokenStore implements AccessTokenStore {
  String? token;

  @override
  Future<void> clear() async => token = null;

  @override
  Future<String?> read() async => token;

  @override
  Future<void> write(String value) async => token = value;
}
