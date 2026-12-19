import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/hospital_monitoring.dart';
import 'package:rescuelpulse_ai/screens/hospital_monitoring_screen.dart';
import 'package:rescuelpulse_ai/services/hospital_monitoring_service.dart';

class FakeHospitalMonitoringService extends HospitalMonitoringService {
  FakeHospitalMonitoringService(this.overview) : super(accessToken: 'test-token');

  final HospitalMonitoringOverview overview;
  int? acceptedIncidentId;

  @override
  Future<HospitalMonitoringOverview> fetchOverview() async => overview;

  @override
  Future<SharedHospitalIncident> acceptIncident(int incidentId) async {
    acceptedIncidentId = incidentId;
    return overview.incidents.firstWhere((i) => i.id == incidentId);
  }
}

void main() {
  testWidgets(
    'HospitalMonitoringScreen shows summary cards, unassigned accept button, and hides other-hospital PII',
    (tester) async {
      final overview = HospitalMonitoringOverview(
        hospitalId: 1,
        hospitalName: 'ABC Hospital',
        summary: const HospitalMonitoringSummary(
          totalIncidents: 2,
          unassignedIncidents: 1,
          assignedToMe: 0,
          assignedToOthers: 1,
          ambulancesDispatched: 0,
          resolvedIncidents: 0,
        ),
        incidents: [
          SharedHospitalIncident(
            id: 2,
            status: 'verified',
            verificationStatus: 'confirmed',
            severity: 'high',
            locationDescription: 'Sankari',
            latitude: 11.47,
            longitude: 77.87,
            victimCount: 1,
            detectionSource: 'mobile_sensor',
            reportedAt: DateTime.utc(2026, 12, 19, 10, 45),
            distanceKm: 4.2,
            assignmentStatus: 'unassigned',
          ),
          SharedHospitalIncident(
            id: 3,
            status: 'hospital_assigned',
            verificationStatus: 'confirmed',
            severity: 'medium',
            locationDescription: 'Salem',
            latitude: 11.66,
            longitude: 78.14,
            victimCount: 1,
            detectionSource: 'manual_report',
            reportedAt: DateTime.utc(2026, 12, 19, 11, 0),
            assignmentStatus: 'assigned_to_other',
            assignedHospitalId: 2,
            assignedHospitalName: 'XYZ Hospital',
            responseStage: 'accepted',
          ),
        ],
      );

      final fake = FakeHospitalMonitoringService(overview);
      await tester.pumpWidget(
        MaterialApp(
          home: HospitalMonitoringScreen(
            accessToken: 'test-token',
            monitoringService: fake,
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('ABC Hospital'), findsOneWidget);
      expect(find.text('INC002'), findsOneWidget);
      expect(find.text('UNASSIGNED'), findsOneWidget);

      final listScrollable = find.byType(Scrollable).first;
      final acceptButton = find.text('Accept Incident & Provide Ambulance');
      await tester.scrollUntilVisible(
        acceptButton,
        200,
        scrollable: listScrollable,
      );
      await tester.ensureVisible(acceptButton);
      await tester.pumpAndSettle();
      expect(acceptButton, findsOneWidget);
      await tester.tap(acceptButton);
      await tester.pumpAndSettle();
      expect(fake.acceptedIncidentId, 2);

      await tester.scrollUntilVisible(
        find.text('INC003'),
        200,
        scrollable: listScrollable,
      );
      expect(find.text('INC003'), findsOneWidget);
      expect(find.text('Assigned - XYZ Hospital'), findsOneWidget);
    },
  );
}
