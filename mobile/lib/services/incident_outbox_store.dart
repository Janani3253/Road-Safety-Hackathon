import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../models/detection_event.dart';

class PendingIncidentReport {
  const PendingIncidentReport({
    required this.event,
    required this.reporterScopeId,
    this.location,
    this.requestAttempted = false,
    this.cancelRequested = false,
  });

  final DetectionEvent event;
  final String reporterScopeId;
  final LocationFix? location;
  final bool requestAttempted;
  final bool cancelRequested;

  String get clientRequestId => event.id;

  PendingIncidentReport copyWith({
    LocationFix? location,
    bool? requestAttempted,
    bool? cancelRequested,
  }) =>
      PendingIncidentReport(
        event: event,
        reporterScopeId: reporterScopeId,
        location: location ?? this.location,
        requestAttempted: requestAttempted ?? this.requestAttempted,
        cancelRequested: cancelRequested ?? this.cancelRequested,
      );

  Map<String, Object?> toJson() => {
        'event': {
          'id': event.id,
          'detected_at': event.detectedAt.toUtc().toIso8601String(),
          'confidence': event.confidence,
          'peak_acceleration': event.peakAcceleration,
          'peak_rotation': event.peakRotation,
          'summary': event.summary,
          'detection_source': event.detectionSource,
        },
        'reporter_scope_id': reporterScopeId,
        'location': location == null
            ? null
            : {
                'latitude': location!.latitude,
                'longitude': location!.longitude,
                'accuracy_meters': location!.accuracyMeters,
              },
        'request_attempted': requestAttempted,
        'cancel_requested': cancelRequested,
      };

  factory PendingIncidentReport.fromJson(Map<String, dynamic> json) {
    final event = json['event'] as Map<String, dynamic>;
    final locationJson = json['location'] as Map<String, dynamic>?;
    return PendingIncidentReport(
      event: DetectionEvent(
        id: event['id'] as String,
        detectedAt: DateTime.parse(event['detected_at'] as String),
        confidence: (event['confidence'] as num).toDouble(),
        peakAcceleration: (event['peak_acceleration'] as num).toDouble(),
        peakRotation: (event['peak_rotation'] as num).toDouble(),
        summary: event['summary'] as String,
        detectionSource:
            event['detection_source'] as String? ?? 'mobile_sensor',
      ),
      reporterScopeId: json['reporter_scope_id'] as String,
      location: locationJson == null
          ? null
          : LocationFix(
              latitude: (locationJson['latitude'] as num).toDouble(),
              longitude: (locationJson['longitude'] as num).toDouble(),
              accuracyMeters:
                  (locationJson['accuracy_meters'] as num).toDouble(),
            ),
      requestAttempted: json['request_attempted'] as bool? ?? false,
      cancelRequested: json['cancel_requested'] as bool? ?? false,
    );
  }
}

abstract interface class IncidentOutboxStore {
  Future<List<PendingIncidentReport>> loadAll({
    required String reporterScopeId,
  });
  Future<PendingIncidentReport?> read(
    String eventId, {
    required String reporterScopeId,
  });
  Future<void> save(PendingIncidentReport report);
  Future<void> remove(
    String eventId, {
    required String reporterScopeId,
  });
}

class FlutterSecureIncidentOutboxStore implements IncidentOutboxStore {
  FlutterSecureIncidentOutboxStore({
    FlutterSecureStorage? storage,
  }) : _storage = storage ?? const FlutterSecureStorage();

  static const _keyPrefix = 'rescuelpulse_pending_incident_';
  final FlutterSecureStorage _storage;

  @override
  Future<List<PendingIncidentReport>> loadAll({
    required String reporterScopeId,
  }) async {
    final prefix = _scopedPrefix(reporterScopeId);
    final values = await _storage.readAll();
    return values.entries
        .where((entry) => entry.key.startsWith(prefix))
        .map(
          (entry) => PendingIncidentReport.fromJson(
            jsonDecode(entry.value) as Map<String, dynamic>,
          ),
        )
        .toList(growable: false);
  }

  @override
  Future<PendingIncidentReport?> read(
    String eventId, {
    required String reporterScopeId,
  }) async {
    final value = await _storage.read(
      key: '${_scopedPrefix(reporterScopeId)}$eventId',
    );
    if (value == null) return null;
    return PendingIncidentReport.fromJson(
      jsonDecode(value) as Map<String, dynamic>,
    );
  }

  @override
  Future<void> save(PendingIncidentReport report) => _storage.write(
        key: '${_scopedPrefix(report.reporterScopeId)}${report.event.id}',
        value: jsonEncode(report.toJson()),
      );

  @override
  Future<void> remove(
    String eventId, {
    required String reporterScopeId,
  }) =>
      _storage.delete(key: '${_scopedPrefix(reporterScopeId)}$eventId');

  String _scopedPrefix(String reporterScopeId) =>
      '$_keyPrefix${reporterScopeId}_';
}
