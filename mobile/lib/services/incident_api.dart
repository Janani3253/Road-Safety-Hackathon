import '../models/detection_event.dart';
import '../models/incident_status_snapshot.dart';
import '../models/victim_assessment_input.dart';

class IncidentReceipt {
  const IncidentReceipt({
    required this.id,
    required this.verificationExpiresAt,
    required this.status,
    required this.verificationStatus,
  });

  final int id;
  final DateTime? verificationExpiresAt;
  final String status;
  final String verificationStatus;
}

abstract interface class IncidentApi {
  String? get reporterScopeId;

  Future<IncidentReceipt> createSensorIncident(
      DetectionEvent event, LocationFix location,
      {required String clientRequestId});

  Future<IncidentStatusSnapshot> getIncidentStatus(int incidentId);
  Future<IncidentStatusSnapshot> confirmIncident(int incidentId);
  Future<IncidentStatusSnapshot> cancelIncident(int incidentId);
  Future<IncidentStatusSnapshot> expireIncident(int incidentId);
  Future<void> createVictimAssessment(
    int incidentId,
    VictimAssessmentInput assessment,
  );
}
