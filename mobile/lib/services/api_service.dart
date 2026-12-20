import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/api_health.dart';
import '../models/detection_event.dart';
import '../models/incident_status_snapshot.dart';
import '../models/victim_assessment_input.dart';
import '../core/config.dart';
import '../utils/api_url.dart';
import 'incident_api.dart';

class ApiException extends http.ClientException {
  ApiException(String message, this.statusCode, Uri uri, {this.detail})
      : super(message, uri);

  final int statusCode;
  final String? detail;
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
            'detection_source': event.detectionSource,
            'client_request_id': clientRequestId,
            'notes': '${AppConfig.demoModeEnabled ? '[DEMO ONLY] ' : ''}'
                '${event.summary} Rule-based prototype confidence: '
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
    var coordinated = snapshot;
    try {
      final coordinationUri =
          apiUri('/api/v1/incidents/$incidentId/coordination');
      final coordinationResponse = await _client
          .get(coordinationUri, headers: _authorizedHeaders)
          .timeout(const Duration(seconds: 10));
      if (coordinationResponse.statusCode != 200) {
        coordinated = snapshot.copyWith(
          coordinationError: 'Hospital and ambulance status unavailable '
              '(${coordinationResponse.statusCode}).',
        );
      } else {
        coordinated = _parseCoordinationStatus(
          snapshot,
          coordinationResponse.body,
          coordinationUri,
        );
      }
    } on http.ClientException {
      coordinated = snapshot.copyWith(
        coordinationError: 'Hospital and ambulance status could not be '
            'synchronized.',
      );
    } on TimeoutException {
      coordinated = snapshot.copyWith(
        coordinationError: 'Hospital and ambulance status synchronization '
            'timed out.',
      );
    } on FormatException {
      coordinated = snapshot.copyWith(
        coordinationError: 'Hospital and ambulance status response was '
            'incomplete.',
      );
    }

    try {
      final deliveryUri =
          apiUri('/api/v1/sms/incidents/$incidentId/delivery-status');
      final deliveryResponse = await _client
          .get(deliveryUri, headers: _authorizedHeaders)
          .timeout(const Duration(seconds: 10));
      if (deliveryResponse.statusCode != 200) {
        return coordinated.copyWith(
          smsDeliveryError: 'Emergency contact notification status unavailable '
              '(${deliveryResponse.statusCode}).',
        );
      }
      final rawDeliveries = jsonDecode(deliveryResponse.body);
      if (rawDeliveries is! List) {
        throw const FormatException(
            'Emergency contact status response was incomplete.');
      }
      final deliveries = <SmsDeliveryStatus>[];
      for (final item in rawDeliveries) {
        if (item is! Map<String, dynamic> ||
            item['provider'] is! String ||
            item['status'] is! String ||
            (item['last_error_code'] != null &&
                item['last_error_code'] is! String) ||
            (item['submitted_at'] != null && item['submitted_at'] is! String) ||
            (item['delivered_at'] != null && item['delivered_at'] is! String)) {
          throw const FormatException(
              'Emergency contact status response contained invalid data.');
        }
        deliveries.add(
          SmsDeliveryStatus(
            provider: item['provider'] as String,
            status: item['status'] as String,
            lastErrorCode: item['last_error_code'] as String?,
            submittedAt: _parseOptionalDateTime(
              item['submitted_at'],
              'notification submission timestamp',
              deliveryUri,
            ),
            deliveredAt: _parseOptionalDateTime(
              item['delivered_at'],
              'notification delivery timestamp',
              deliveryUri,
            ),
          ),
        );
      }
      coordinated = coordinated.copyWith(
        smsDeliveries: List.unmodifiable(deliveries),
      );
    } on http.ClientException {
      coordinated = coordinated.copyWith(
        smsDeliveryError: 'Emergency contact notification status could not '
            'be synchronized.',
      );
    } on TimeoutException {
      coordinated = coordinated.copyWith(
        smsDeliveryError: 'Emergency contact notification status '
            'synchronization timed out.',
      );
    } on FormatException {
      coordinated = coordinated.copyWith(
        smsDeliveryError: 'Emergency contact notification status response '
            'was incomplete.',
      );
    }
    return coordinated;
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
        detail: _errorDetail(response.body),
      );
    }
    return _parseIncidentStatus(response.body, uri);
  }

  String? _errorDetail(String body) {
    try {
      final payload = jsonDecode(body);
      if (payload is Map<String, dynamic> && payload['detail'] is String) {
        final detail = (payload['detail'] as String).trim();
        return detail.isEmpty ? null : detail;
      }
    } on FormatException {
      return null;
    }
    return null;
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
    final autoEscalatedAt = payload['auto_escalated_at'];
    if (id is! int || status is! String || verificationStatus is! String) {
      throw FormatException(
        'Incident response was incomplete.',
        uri.toString(),
      );
    }
    if (autoEscalatedAt != null && autoEscalatedAt is! String) {
      throw FormatException(
        'Incident response contained an invalid escalation timestamp.',
        uri.toString(),
      );
    }
    final parsedAutoEscalatedAt =
        autoEscalatedAt is String ? DateTime.tryParse(autoEscalatedAt) : null;
    if (autoEscalatedAt is String && parsedAutoEscalatedAt == null) {
      throw FormatException(
        'Incident response contained an invalid escalation timestamp.',
        uri.toString(),
      );
    }
    final latitude = _parseIncidentCoordinate(
      payload['latitude'],
      field: 'latitude',
      minimum: -90,
      maximum: 90,
      uri: uri,
    );
    final longitude = _parseIncidentCoordinate(
      payload['longitude'],
      field: 'longitude',
      minimum: -180,
      maximum: 180,
      uri: uri,
    );
    return IncidentStatusSnapshot(
      id: id,
      status: status,
      verificationStatus: verificationStatus,
      autoEscalatedAt: parsedAutoEscalatedAt,
      incidentLatitude: latitude,
      incidentLongitude: longitude,
    );
  }

  double? _parseIncidentCoordinate(
    Object? value, {
    required String field,
    required double minimum,
    required double maximum,
    required Uri uri,
  }) {
    if (value == null) return null;

    final coordinate = switch (value) {
      num number => number.toDouble(),
      String text => double.tryParse(text.trim()),
      _ => null,
    };
    if (coordinate == null ||
        !coordinate.isFinite ||
        coordinate < minimum ||
        coordinate > maximum) {
      throw FormatException(
        'Incident response contained an invalid $field coordinate.',
        uri.toString(),
      );
    }
    return coordinate;
  }

  IncidentStatusSnapshot _parseCoordinationStatus(
    IncidentStatusSnapshot snapshot,
    String body,
    Uri uri,
  ) {
    final payload = jsonDecode(body) as Map<String, dynamic>;
    final rawRequests = payload['hospital_requests'];
    if (rawRequests is! List) {
      throw const FormatException(
          "Coordination response omitted hospital requests.");
    }
    final requests = <HospitalRequestStatus>[];
    for (final rawRequest in rawRequests) {
      if (rawRequest is! Map<String, dynamic> ||
          rawRequest['hospital_id'] is! int ||
          rawRequest['hospital_name'] is! String ||
          rawRequest['status'] is! String ||
          (rawRequest['demo_tracking'] != null &&
              rawRequest['demo_tracking'] is! bool) ||
          (rawRequest['assigned_ambulance_latitude'] != null &&
              rawRequest['assigned_ambulance_latitude'] is! num) ||
          (rawRequest['assigned_ambulance_longitude'] != null &&
              rawRequest['assigned_ambulance_longitude'] is! num) ||
          (rawRequest['distance_to_incident_km'] != null &&
              rawRequest['distance_to_incident_km'] is! num) ||
          (rawRequest['assignment_status'] != null &&
              rawRequest['assignment_status'] is! String) ||
          (rawRequest['assigned_ambulance'] != null &&
              rawRequest['assigned_ambulance'] is! String) ||
          (rawRequest['assignment_created_at'] != null &&
              rawRequest['assignment_created_at'] is! String) ||
          (rawRequest['ambulance_location_updated_at'] != null &&
              rawRequest['ambulance_location_updated_at'] is! String)) {
        throw const FormatException(
            "Coordination response contained an invalid hospital request.");
      }
      requests.add(
        HospitalRequestStatus(
          hospitalId: rawRequest['hospital_id'] as int,
          hospitalName: rawRequest['hospital_name'] as String,
          status: rawRequest['status'] as String,
          responseReason: rawRequest['response_reason'] as String?,
          informationRequest: rawRequest['information_request'] as String?,
          assignmentStatus: rawRequest['assignment_status'] as String?,
          assignedAmbulance: rawRequest['assigned_ambulance'] as String?,
          demoTracking: rawRequest['demo_tracking'] as bool? ?? false,
          ambulanceLatitude:
              (rawRequest['assigned_ambulance_latitude'] as num?)?.toDouble(),
          ambulanceLongitude:
              (rawRequest['assigned_ambulance_longitude'] as num?)?.toDouble(),
          distanceToIncidentKm:
              (rawRequest['distance_to_incident_km'] as num?)?.toDouble(),
          assignmentCreatedAt: _parseOptionalDateTime(
            rawRequest['assignment_created_at'],
            'assignment timestamp',
            uri,
          ),
          ambulanceLocationUpdatedAt: _parseOptionalDateTime(
            rawRequest['ambulance_location_updated_at'],
            'ambulance location timestamp',
            uri,
          ),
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
      throw const FormatException(
          "Coordination response contained an invalid assignment.");
    }
    final assignment = currentAssignment as Map<String, dynamic>?;
    return IncidentStatusSnapshot(
      id: snapshot.id,
      status: snapshot.status,
      verificationStatus: snapshot.verificationStatus,
      autoEscalatedAt: snapshot.autoEscalatedAt,
      incidentLatitude: snapshot.incidentLatitude,
      incidentLongitude: snapshot.incidentLongitude,
      hospitalRequests: List.unmodifiable(requests),
      selectedHospitalId: assignment?['hospital_id'] as int?,
      ambulanceId: assignment?['ambulance_id'] as int?,
      ambulanceStatus: assignment?['status'] as String?,
    );
  }

  DateTime? _parseOptionalDateTime(
    Object? value,
    String description,
    Uri uri,
  ) {
    if (value == null) return null;
    final parsed = DateTime.tryParse(value as String);
    if (parsed == null) {
      throw FormatException(
        'Coordination response contained an invalid $description.',
        uri.toString(),
      );
    }
    return parsed;
  }

  void close() => _client.close();
}
