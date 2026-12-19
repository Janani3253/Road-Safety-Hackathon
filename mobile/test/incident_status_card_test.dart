import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:rescuelpulse_ai/models/incident_status_snapshot.dart';
import 'package:rescuelpulse_ai/widgets/incident_status_card.dart';

void main() {
  testWidgets('labels simulated ambulance position as DEMO-only', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: IncidentStatusCard(
            incidentId: 7,
            status: 'rescue_in_progress',
            verificationStatus: 'confirmed',
            lastSyncedAt: DateTime.utc(2026, 12, 19),
            syncError: null,
            hospitalRequests: const [
              HospitalRequestStatus(
                hospitalId: 3,
                hospitalName: 'DEMO ONLY - Test Hospital',
                status: 'accepted',
                assignmentStatus: 'en_route',
                assignedAmbulance: 'DEMO-AMB-01',
                demoTracking: true,
                ambulanceLatitude: 12.98,
                ambulanceLongitude: 77.59,
                distanceToIncidentKm: 1.24,
              ),
            ],
            isSyncing: false,
            onRefresh: () {},
          ),
        ),
      ),
    );

    expect(
        find.text('DEMO GPS SIMULATION · NOT LIVE TRACKING'), findsOneWidget);
    expect(find.textContaining('DEMO-AMB-01 · en route'), findsOneWidget);
    expect(find.textContaining('1.24 km direct to incident'), findsOneWidget);
  });
}
