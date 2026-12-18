import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/api_health.dart';
import '../models/detection_event.dart';
import '../models/incident_status_snapshot.dart';
import '../models/victim_assessment_input.dart';
import '../utils/api_url.dart';
import 'incident_api.dart';

class ApiException extends http.ClientException {
  ApiException(String message, this.statusCode, Uri uri) : super(message, uri);

  final int statusCode;
}

class ApiService implements IncidentApi {
  ApiService({http.Client? client, String? accessToken})
      : _client = client ?? http.Client(),
        _accessToken = accessToken;

  final http.Client _client;
  String? _accessToken;

  set accessToken(String? token) => _accessToken = token;

  @override
  String? get reporterScopeId {
    // This claim only partitions local outbox entries; the backend validates auth.
    final segments = _accessToken?.split('.');
    if (segments == null || segments.length != 3) return null;
    try {
      final claims = jsonDecode(
        utf8.decode(base64Url.decode(base64Url.normalize(segments[1]))),
      );
      if (claims is! Map<String, dynamic>) return null;
      final subject = claims['sub'];
      return subject is String && int.tryParse(subject) != null
          ? subject
          : null;
    } on FormatException {
      return null;
    }
  }

  Map<String, String> get _authorizedHeaders => {
        'content-type': 'application/json',
        if (_accessToken != null) 'authorization': 'Bearer $_accessToken',
      };

  Future<ApiHealth> checkHealth() async {
    final uri = apiUri('/health');
    final response = await _client.get(uri).timeout(const Duration(seconds: 5));
    if (response.statusCode != 200) {
      throw http.ClientException(
        'Backend health check failed (${response.statusCode})',
        uri,
      );
    }

    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    return ApiHealth.fromJson(payload);
  }

  @override
  Future<IncidentReceipt> createSensorIncident(
    DetectionEvent event,
    LocationFix location, {
    required String clientRequestId,
  }) async {
    final uri = apiUri('/api/v1/incidents');
    final response = await _client
        .post(
          uri,
          headers: _authorizedHeaders,
          body: jsonEncode({
            'latitude': location.latitude,
            'longitude': location.longitude,
            'detection_source': 'mobile_sensor',
            'client_request_id': clientRequestId,
            'notes': '${event.summary} Rule-based prototype confidence: '
                '${event.confidence.toStringAsFixed(2)}. '
                'Detected at ${event.detectedAt.toUtc().toIso8601String()}.',
          }),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 201) {
      throw ApiException(
          'Incident report submission failed', response.statusCode, uri);
    }
    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    final id = payload['id'];
    if (id is! int) {
      throw const FormatException('Incident response did not contain an ID.');
    }
    final expiry = payload['verification_expires_at'];
    return IncidentReceipt(
      id: id,
      verificationExpiresAt:
          expiry is String ? DateTime.tryParse(expiry) : null,
      status: payload['status'] as String? ?? 'verification_pending',
      verificationStatus:
          payload['verification_status'] as String? ?? 'pending',
    );
  }

  @override
  Future<IncidentStatusSnapshot> getIncidentStatus(int incidentId) async {
    final uri = apiUri('/api/v1/incidents/$incidentId');
    final response = await _client
        .get(uri, headers: _authorizedHeaders)
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 200) {
      throw ApiException(
        'Incident status refresh failed',
        response.statusCode,
        uri,
      );
    }
    final snapshot = _parseIncidentStatus(response.body, uri);
    try {
      final coordinationUri =
          apiUri('/api/v1/incidents/$incidentId/coordination');
      final coordinationResponse = await _client
          .get(coordinationUri, headers: _authorizedHeaders)
          .timeout(const Duration(seconds: 10));
      if (coordinationResponse.statusCode != 200) {
        return IncidentStatusSnapshot(
          id: snapshot.id,
          status: snapshot.status,
          verificationStatus: snapshot.verificationStatus,
          coordinationError:
              'Hospital and ambulance status unavailable '
              '(${coordinationResponse.statusCode}).',
        );
      }
      return _parseCoordinationStatus(snapshot, coordinationResponse.body);
    } on http.ClientException {
      return IncidentStatusSnapshot(
        id: snapshot.id,
        status: snapshot.status,
        verificationStatus: snapshot.verificationStatus,
        coordinationError:
            'Hospital and ambulance status could not be synchronized.',
      );
    } on TimeoutException {
      return IncidentStatusSnapshot(
        id: snapshot.id,
        status: snapshot.status,
        verificationStatus: snapshot.verificationStatus,
        coordinationError:
            'Hospital and ambulance status synchronization timed out.',
      );
    } on FormatException {
      return IncidentStatusSnapshot(
        id: snapshot.id,
        status: snapshot.status,
        verificationStatus: snapshot.verificationStatus,
        coordinationError:
            'Hospital and ambulance status response was incomplete.',
      );
    }
  }

  @override
  Future<IncidentStatusSnapshot> confirmIncident(int incidentId) =>
      _postIncidentAction(incidentId, 'confirm');

  @override
  Future<IncidentStatusSnapshot> cancelIncident(int incidentId) =>
      _postIncidentAction(incidentId, 'cancel');

  @override
  Future<IncidentStatusSnapshot> expireIncident(int incidentId) =>
      _postIncidentAction(incidentId, 'expire');

  Future<IncidentStatusSnapshot> _postIncidentAction(
    int incidentId,
    String action,
  ) async {
    final uri = apiUri('/api/v1/incidents/$incidentId/$action');
    final response = await _client
        .post(uri, headers: _authorizedHeaders)
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 200) {
      throw ApiException(
        'Incident $action failed',
        response.statusCode,
        uri,
      );
    }
    return _parseIncidentStatus(response.body, uri);
  }

  @override
  Future<void> createVictimAssessment(
    int incidentId,
    VictimAssessmentInput assessment,
  ) async {
    final uri = apiUri('/api/v1/incidents/$incidentId/assessments');
    final response = await _client
        .post(
          uri,
          headers: _authorizedHeaders,
          body: jsonEncode(assessment.toJson()),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 201) {
      throw ApiException(
        'Victim assessment could not be saved',
        response.statusCode,
        uri,
      );
    }
  }

  IncidentStatusSnapshot _parseIncidentStatus(String body, Uri uri) {
    final payload = jsonDecode(body) as Map<String, dynamic>;
    final id = payload['id'];
    final status = payload['status'];
    final verificationStatus = payload['verification_status'];
    if (id is! int || status is! String || verificationStatus is! String) {
      throw FormatException(
        'Incident response was incomplete.',
        uri.toString(),
      );
    }
    return IncidentStatusSnapshot(
      id: id,
      status: status,
      verificationStatus: verificationStatus,
    );
  }

  IncidentStatusSnapshot _parseCoordinationStatus(
    IncidentStatusSnapshot snapshot,
    String body,
  ) {
    final payload = jsonDecode(body) as Map<String, dynamic>;
    final rawRequests = payload['hospital_requests'];
    if (rawRequests is! List) {
      throw const FormatException("Coordination response omitted hospital requests.");
    }
    final requests = <HospitalRequestStatus>[];
    for (final rawRequest in rawRequests) {
      if (rawRequest is! Map<String, dynamic> ||
          rawRequest['hospital_id'] is! int ||
          rawRequest['hospital_name'] is! String ||
          rawRequest['status'] is! String) {
        throw const FormatException("Coordination response contained an invalid hospital request.");
      }
      requests.add(
        HospitalRequestStatus(
          hospitalId: rawRequest['hospital_id'] as int,
          hospitalName: rawRequest['hospital_name'] as String,
          status: rawRequest['status'] as String,
          responseReason: rawRequest['response_reason'] as String?,
          informationRequest: rawRequest['information_request'] as String?,
        ),
      );
    }
    final rawAssignments = payload['assignments'];
    if (rawAssignments is! List) {
      throw const FormatException("Coordination response omitted assignments.");
    }
    final currentAssignment =
        rawAssignments.isEmpty ? null : rawAssignments.first;
    if (currentAssignment != null &&
        (currentAssignment is! Map<String, dynamic> ||
            currentAssignment['ambulance_id'] is! int ||
            currentAssignment['status'] is! String ||
            (currentAssignment['hospital_id'] != null &&
                currentAssignment['hospital_id'] is! int))) {
      throw const FormatException("Coordination response contained an invalid assignment.");
    }
    final assignment = currentAssignment as Map<String, dynamic>?;
    return IncidentStatusSnapshot(
      id: snapshot.id,
      status: snapshot.status,
      verificationStatus: snapshot.verificationStatus,
      hospitalRequests: List.unmodifiable(requests),
      selectedHospitalId: assignment?['hospital_id'] as int?,
      ambulanceId: assignment?['ambulance_id'] as int?,
      ambulanceStatus: assignment?['status'] as String?,
    );
  }

  void close() => _client.close();
}
