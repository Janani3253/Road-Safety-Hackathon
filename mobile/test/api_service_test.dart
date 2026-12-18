import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:rescuelpulse_ai/models/detection_event.dart';
import 'package:rescuelpulse_ai/models/victim_assessment_input.dart';
import 'package:rescuelpulse_ai/services/api_service.dart';
import 'package:rescuelpulse_ai/core/config.dart';

import 'test_fakes.dart';

void main() {
  test('Android debug uses emulator host without explicit API URL', () {
    expect(
      AppConfig.resolveApiBaseUrl(
        explicitUrl: '',
        platform: TargetPlatform.android,
        isRelease: false,
      ),
      'http://10.0.2.2:8000',
    );
  });

  test('explicit LAN or HTTPS API URL is preserved', () {
    expect(
      AppConfig.resolveApiBaseUrl(
        explicitUrl: 'http://192.168.1.25:8000',
        platform: TargetPlatform.android,
        isRelease: false,
      ),
      'http://192.168.1.25:8000',
    );
    expect(
      AppConfig.resolveApiBaseUrl(
        explicitUrl: 'https://api.example.com',
        platform: TargetPlatform.android,
        isRelease: true,
      ),
      'https://api.example.com',
    );
  });

  test('Android release refuses a missing explicit API URL', () {
    expect(
      () => AppConfig.resolveApiBaseUrl(
        explicitUrl: '',
        platform: TargetPlatform.android,
        isRelease: true,
      ),
      throwsA(isA<StateError>()),
    );
  });

  test('sensor report uses the existing incident request contract', () async {
    late http.Request captured;
    final client = MockClient((request) async {
      captured = request;
      return http.Response(
        jsonEncode({
          'id': 27,
          'status': 'verification_pending',
          'verification_status': 'pending',
          'verification_expires_at': '2026-12-16T23:00:00Z',
        }),
        201,
        headers: {'content-type': 'application/json'},
      );
    });
    final api = ApiService(client: client);

    final receipt = await api.createSensorIncident(
      testDetection(),
      const LocationFix(
        latitude: 12.9716,
        longitude: 77.5946,
        accuracyMeters: 8,
      ),
      clientRequestId: 'event-1',
    );
    final body = jsonDecode(captured.body) as Map<String, dynamic>;

    expect(captured.method, 'POST');
    expect(captured.url.path, '/api/v1/incidents');
    expect(body['detection_source'], 'mobile_sensor');
    expect(body['latitude'], 12.9716);
    expect(body['longitude'], 77.5946);
    expect(body['client_request_id'], 'event-1');
    expect(body.containsKey('victim_count'), isFalse);
    expect(body.containsKey('severity'), isFalse);
    expect(receipt.id, 27);
    expect(receipt.verificationExpiresAt, isNotNull);
    expect(receipt.status, 'verification_pending');
    api.close();
  });

  test('verification actions use the existing Phase 2 routes', () async {
    final paths = <String>[];
    final api = ApiService(
      client: MockClient((request) async {
        paths.add('${request.method} ${request.url.path}');
        return http.Response(
          jsonEncode({
            'id': 27,
            'status': 'cancelled',
            'verification_status': 'cancelled',
          }),
          200,
        );
      }),
    );

    await api.confirmIncident(27);
    await api.cancelIncident(27);
    await api.expireIncident(27);

    expect(paths, [
      'POST /api/v1/incidents/27/confirm',
      'POST /api/v1/incidents/27/cancel',
      'POST /api/v1/incidents/27/expire',
    ]);
    api.close();
  });

  test('incident status lookup uses the authenticated detail endpoint',
      () async {
    final paths = <String>[];
    final api = ApiService(
      accessToken: 'test-token',
      client: MockClient((request) async {
        paths.add(request.url.path);
        if (request.url.path.endsWith('/coordination')) {
          expect(request.headers['authorization'], 'Bearer test-token');
          return http.Response(
            '{"assignments":[],"hospital_calls":[],"timeline":[],"hospital_requests":[]}',
            200,
          );
        }
        return http.Response('{"id":27,"status":"verified","verification_status":"confirmed"}', 200);
      }),
    );

    final snapshot = await api.getIncidentStatus(27);

    expect(paths, [
      '/api/v1/incidents/27',
      '/api/v1/incidents/27/coordination',
    ]);
    expect(snapshot.status, 'verified');
    expect(snapshot.verificationStatus, 'confirmed');
    expect(snapshot.hospitalRequests, isEmpty);
    api.close();
  });

  test('incident status includes server-confirmed hospital response states',
      () async {
    final api = ApiService(
      accessToken: 'test-token',
      client: MockClient((request) async {
        if (request.url.path.endsWith('/coordination')) {
          return http.Response(
            jsonEncode({
              'assignments': [
                {
                  'ambulance_id': 9,
                  'hospital_id': 14,
                  'status': 'assigned',
                },
              ],
              'hospital_requests': [
                {
                  'hospital_id': 14,
                  'hospital_name': 'Verified Hospital',
                  'status': 'accepted',
                },
              ],
            }),
            200,
          );
        }
        return http.Response(
          '{"id":27,"status":"hospital_assigned","verification_status":"confirmed"}',
          200,
        );
      }),
    );

    final snapshot = await api.getIncidentStatus(27);

    expect(snapshot.hospitalRequests.single.hospitalName, 'Verified Hospital');
    expect(snapshot.hospitalRequests.single.status, 'accepted');
    expect(snapshot.selectedHospitalId, 14);
    expect(snapshot.ambulanceId, 9);
    expect(snapshot.ambulanceStatus, 'assigned');
    expect(snapshot.coordinationError, isNull);
    api.close();
  });

  test('reporter scope reads the JWT subject only for local outbox isolation',
      () {
    final claims =
        base64Url.encode(utf8.encode('{"sub":"27"}')).replaceAll('=', '');
    final api = ApiService(accessToken: 'header.$claims.signature');

    expect(api.reporterScopeId, '27');
    api.close();
  });

  test('victim assessment uses the existing assessment endpoint contract',
      () async {
    late http.Request captured;
    final api = ApiService(
      accessToken: 'test-token',
      client: MockClient((request) async {
        captured = request;
        return http.Response('{}', 201);
      }),
    );

    await api.createVictimAssessment(
      27,
      const VictimAssessmentInput(
        totalVictimCount: 3,
        consciousVictimCount: 1,
        unconsciousVictimCount: 1,
        accidentType: 'vehicle_collision',
        requiredFacilities: ['trauma_center'],
      ),
    );
    final body = jsonDecode(captured.body) as Map<String, dynamic>;

    expect(captured.method, 'POST');
    expect(captured.url.path, '/api/v1/incidents/27/assessments');
    expect(captured.headers['authorization'], 'Bearer test-token');
    expect(body['total_victim_count'], 3);
    expect(body['conscious_victim_count'], 1);
    expect(body['unconscious_victim_count'], 1);
    expect(body['accident_type'], 'vehicle_collision');
    expect(body['required_facilities'], ['trauma_center']);
    api.close();
  });

  test('submission HTTP errors are surfaced', () async {
    final api = ApiService(
      client: MockClient((_) async => http.Response('unavailable', 503)),
    );

    await expectLater(
      api.createSensorIncident(
        testDetection(),
        const LocationFix(
          latitude: 12.9716,
          longitude: 77.5946,
          accuracyMeters: 8,
        ),
        clientRequestId: 'event-1',
      ),
      throwsA(isA<http.ClientException>()),
    );
    api.close();
  });
}
