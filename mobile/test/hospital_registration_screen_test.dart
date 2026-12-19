import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:rescuelpulse_ai/screens/hospital_registration_screen.dart';
import 'package:rescuelpulse_ai/services/auth_service.dart';

void main() {
  testWidgets('submits a schema-compatible hospital application',
      (tester) async {
    late Map<String, dynamic> submittedPayload;
    final service = AuthService.withTokenStore(
      tokenStore: _MemoryTokenStore(),
      client: MockClient((request) async {
        submittedPayload = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(
          '{"application_id":17,"status":"pending_verification"}',
          202,
        );
      }),
    );
    addTearDown(service.close);

    await tester.pumpWidget(
      MaterialApp(home: HospitalRegistrationScreen(authService: service)),
    );

    await _enterField(tester, 'Hospital name', 'Northside Hospital');
    await _enterField(tester, 'Street address', '10 Main Road');
    await _enterField(tester, 'City', 'Bengaluru');
    await _enterField(tester, 'State / region', 'Karnataka');
    await _enterField(tester, 'PIN / postal code', '560001');
    await _enterField(tester, 'Hospital contact phone', '+14155552670');
    await _enterField(
      tester,
      'Emergency department phone',
      '+14155552671',
    );
    await _enterField(
      tester,
      'Administrator full name',
      'Hospital Administrator',
    );
    await _enterField(tester, 'Email', 'hospital@example.com');
    await _enterField(tester, 'Password', 'StrongPass1!');
    await _enterField(tester, 'Confirm password', 'StrongPass1!');
    await _enterField(
      tester,
      'Available facilities (comma separated)',
      'Emergency department, Imaging',
    );
    await _enterField(tester, 'Ambulance count (self-reported)', '2');

    final readiness = find.byType(DropdownButtonFormField<String>);
    await tester.ensureVisible(readiness);
    await tester.tap(readiness);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Ready').last);
    await tester.pumpAndSettle();

    final submit = find.text('Submit for verification');
    await tester.ensureVisible(submit);
    await tester.tap(submit);
    await tester.pumpAndSettle();

    expect(find.text('Application submitted'), findsOneWidget);
    expect(submittedPayload['registration_license_id'], isNull);
    expect(submittedPayload['latitude'], isNull);
    expect(submittedPayload['longitude'], isNull);
    expect(submittedPayload['facilities'], [
      'Emergency department',
      'Imaging',
    ]);
    expect(submittedPayload['reported_ambulance_count'], 2);
    expect(submittedPayload['emergency_department_status'], 'ready');
    expect(submittedPayload.keys, {
      'hospital_name',
      'registration_license_id',
      'address',
      'city',
      'state',
      'postal_code',
      'phone',
      'emergency_department_phone',
      'administrator_name',
      'email',
      'password',
      'latitude',
      'longitude',
      'facilities',
      'reported_ambulance_count',
      'emergency_department_status',
    });
  });
}

Future<void> _enterField(
  WidgetTester tester,
  String label,
  String value,
) async {
  final field = find.ancestor(
    of: find.text(label),
    matching: find.byType(TextFormField),
  );
  await tester.ensureVisible(field);
  await tester.pumpAndSettle();
  await tester.enterText(field, value);
}

class _MemoryTokenStore implements AccessTokenStore {
  @override
  Future<void> clear() async {}

  @override
  Future<String?> read() async => null;

  @override
  Future<void> write(String token) async {}
}
