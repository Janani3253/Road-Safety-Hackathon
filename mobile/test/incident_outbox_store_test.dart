import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/detection_event.dart';
import 'package:rescuelpulse_ai/services/incident_outbox_store.dart';

import 'test_fakes.dart';

void main() {
  test('pending report serialization preserves retry and account scope', () {
    final pending = PendingIncidentReport(
      event: testDetection(),
      reporterScopeId: '27',
      location: const LocationFix(
        latitude: 12.9716,
        longitude: 77.5946,
        accuracyMeters: 8,
      ),
      requestAttempted: true,
      cancelRequested: true,
    );

    final restored = PendingIncidentReport.fromJson(
      jsonDecode(jsonEncode(pending.toJson())) as Map<String, dynamic>,
    );

    expect(restored.reporterScopeId, '27');
    expect(restored.clientRequestId, pending.clientRequestId);
    expect(restored.requestAttempted, isTrue);
    expect(restored.cancelRequested, isTrue);
    expect(restored.location?.latitude, 12.9716);
  });
}
