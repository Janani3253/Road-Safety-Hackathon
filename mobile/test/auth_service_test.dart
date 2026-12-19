import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:rescuelpulse_ai/core/config.dart';
import 'package:rescuelpulse_ai/services/auth_service.dart';

void main() {
  group('AuthService', () {
    late MemoryTokenStore tokenStore;

    setUp(() => tokenStore = MemoryTokenStore());

    test('register submits contact details without a selectable role',
        () async {
      late Map<String, dynamic> body;
      late http.Request capturedRequest;
      final service = AuthService.withTokenStore(
        tokenStore: tokenStore,
        client: MockClient((request) async {
          capturedRequest = request;
          body = jsonDecode(request.body) as Map<String, dynamic>;
          return http.Response('{}', 201);
        }),
      );

      await service.register(
        fullName: 'Alex Example',
        phoneNumber: '+14155552671',
        email: 'alex@example.com',
        password: 'StrongPass1!',
        emergencyContactName: 'Casey Example',
        emergencyContactPhone: '+14155552672',
        emergencyContactConsent: true,
      );

      expect(body['full_name'], 'Alex Example');
      expect(body['phone_number'], '+14155552671');
      expect(body['emergency_contact_name'], 'Casey Example');
      expect(body['emergency_contact_phone'], '+14155552672');
      expect(body['emergency_contact_consent'], isTrue);
      expect(body.containsKey('role'), isFalse);
      expect(body['password'], 'StrongPass1!');
      expect(capturedRequest.method, 'POST');
      expect(capturedRequest.url.host, Uri.parse(AppConfig.apiBaseUrl).host);
      expect(capturedRequest.url.path, '/api/v1/auth/register');
      expect(capturedRequest.headers['content-type'], 'application/json');
      service.close();
    });

    test('hospital application sends the request schema with optional GPS null',
        () async {
      late http.Request capturedRequest;
      final service = AuthService.withTokenStore(
        tokenStore: tokenStore,
        client: MockClient((request) async {
          capturedRequest = request;
          return http.Response(
              '{"application_id":17,"status":"pending_verification"}', 202);
        }),
      );

      final applicationId = await service.submitHospitalApplication(
        details: {
          'hospital_name': 'Northside Hospital',
          'registration_license_id': null,
          'address': '10 Main Road',
          'city': 'Bengaluru',
          'state': 'Karnataka',
          'postal_code': '560001',
          'phone': '+14155552670',
          'emergency_department_phone': '+14155552671',
          'administrator_name': 'Hospital Administrator',
          'email': 'hospital@example.com',
          'password': 'StrongPass1!',
          'latitude': null,
          'longitude': null,
          'facilities': <String>['Emergency department', 'Imaging'],
          'reported_ambulance_count': 2,
          'emergency_department_status': 'ready',
        },
      );

      expect(applicationId, 17);
      expect(capturedRequest.method, 'POST');
      expect(capturedRequest.url.path, '/api/v1/hospitals/applications');
      expect(capturedRequest.headers['content-type'], 'application/json');
      expect(jsonDecode(capturedRequest.body), {
        'hospital_name': 'Northside Hospital',
        'registration_license_id': null,
        'address': '10 Main Road',
        'city': 'Bengaluru',
        'state': 'Karnataka',
        'postal_code': '560001',
        'phone': '+14155552670',
        'emergency_department_phone': '+14155552671',
        'administrator_name': 'Hospital Administrator',
        'email': 'hospital@example.com',
        'password': 'StrongPass1!',
        'latitude': null,
        'longitude': null,
        'facilities': ['Emergency department', 'Imaging'],
        'reported_ambulance_count': 2,
        'emergency_department_status': 'ready',
      });
      service.close();
    });

    test('hospital application validation error omits submitted values',
        () async {
      const password = 'TopSecretPass1!';
      final service = AuthService.withTokenStore(
        tokenStore: tokenStore,
        client: MockClient(
          (_) async => http.Response(
            jsonEncode({
              'detail': [
                {
                  'loc': ['body', 'password'],
                  'msg': 'Value error, invalid password',
                  'type': 'value_error',
                  'input': password,
                },
                {
                  'loc': ['body', 'reported_ambulance_count'],
                  'msg': 'Input should be less than or equal to 10000',
                  'type': 'less_than_equal',
                  'input': 10001,
                },
              ],
            }),
            422,
          ),
        ),
      );

      await expectLater(
        service.submitHospitalApplication(details: {'password': password}),
        throwsA(
          isA<HospitalApplicationValidationException>()
              .having(
                  (error) => error.toString(), 'message', contains('Password'))
              .having(
                (error) => error.toString(),
                'message',
                contains('Ambulance count'),
              )
              .having(
                (error) => error.toString(),
                'message',
                isNot(contains(password)),
              ),
        ),
      );
      service.close();
    });

    test('login saves the token and logout clears it', () async {
      late http.Request capturedRequest;
      final service = AuthService.withTokenStore(
        tokenStore: tokenStore,
        client: MockClient((request) async {
          capturedRequest = request;
          return http.Response(
            jsonEncode({'access_token': 'jwt-token', 'expires_in': 900}),
            200,
          );
        }),
      );

      final result = await service.login('alex@example.com', 'StrongPass1!');

      expect(result.accessToken, 'jwt-token');
      expect(await tokenStore.read(), 'jwt-token');
      expect(capturedRequest.method, 'POST');
      expect(capturedRequest.url.path, '/api/v1/auth/login');
      expect(capturedRequest.headers['content-type'], 'application/json');
      expect(jsonDecode(capturedRequest.body), {
        'email': 'alex@example.com',
        'password': 'StrongPass1!',
      });
      await service.logout();
      expect(await tokenStore.read(), isNull);
      service.close();
    });

    test('valid saved session restores and validates with auth me', () async {
      tokenStore.token = 'valid-token';
      late http.Request request;
      final service = AuthService.withTokenStore(
        tokenStore: tokenStore,
        client: MockClient((captured) async {
          request = captured;
          return http.Response('{"id":1}', 200);
        }),
      );

      expect(await service.restoreSession(), 'valid-token');
      expect(request.url.path, '/api/v1/auth/me');
      expect(request.headers['authorization'], 'Bearer valid-token');
      expect(await tokenStore.read(), 'valid-token');
      service.close();
    });

    test('expired session clears its saved token', () async {
      tokenStore.token = 'expired-token';
      final service = AuthService.withTokenStore(
        tokenStore: tokenStore,
        client: MockClient((_) async => http.Response('{}', 401)),
      );

      expect(await service.restoreSession(), isNull);
      expect(await tokenStore.read(), isNull);
      service.close();
    });
  });
}

class MemoryTokenStore implements AccessTokenStore {
  String? token;

  @override
  Future<void> clear() async => token = null;

  @override
  Future<String?> read() async => token;

  @override
  Future<void> write(String value) async => token = value;
}
