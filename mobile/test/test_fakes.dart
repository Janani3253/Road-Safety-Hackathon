import 'dart:async';

import 'package:rescuelpulse_ai/models/detection_event.dart';
import 'package:rescuelpulse_ai/models/detection_history_record.dart';
import 'package:rescuelpulse_ai/models/incident_status_snapshot.dart';
import 'package:rescuelpulse_ai/models/victim_assessment_input.dart';
import 'package:rescuelpulse_ai/services/detection_history_store.dart';
import 'package:rescuelpulse_ai/services/incident_api.dart';
import 'package:rescuelpulse_ai/services/incident_outbox_store.dart';
import 'package:rescuelpulse_ai/services/location_service.dart';
import 'package:rescuelpulse_ai/services/motion_sensor_service.dart';

class FakeLocationPlatform implements LocationPlatform {
  bool enabled = true;
  DeviceLocationPermission permission = DeviceLocationPermission.granted;
  DeviceLocationPermission requestedPermission =
      DeviceLocationPermission.granted;
  bool backgroundPermissionGranted = true;
  LocationFix fix = const LocationFix(
    latitude: 12.9716,
    longitude: 77.5946,
    accuracyMeters: 8,
  );
  int locationRequests = 0;

  @override
  Future<DeviceLocationPermission> checkPermission() async => permission;

  @override
  Future<LocationFix> getCurrentFix() async {
    locationRequests++;
    return fix;
  }

  @override
  Future<bool> isServiceEnabled() async => enabled;

  @override
  Future<DeviceLocationPermission> requestPermission() async =>
      requestedPermission;

  @override
  Future<bool> hasBackgroundPermission() async => backgroundPermissionGranted;

  @override
  Future<bool> openAppSettings() async => true;
}

class FakeIncidentApi implements IncidentApi {
  int createRequests = 0;
  int confirmRequests = 0;
  int cancelRequests = 0;
  int expireRequests = 0;
  int statusRequests = 0;
  int assessmentRequests = 0;
  Completer<void>? confirmGate;
  Completer<IncidentStatusSnapshot>? nextStatusResponse;
  List<HospitalRequestStatus> hospitalRequests = [];
  final List<String> clientRequestIds = [];
  Exception? createError;
  Exception? confirmError;
  Exception? cancelError;
  Exception? expireError;
  Exception? statusError;
  Exception? assessmentError;
  String currentStatus = 'verification_pending';
  String currentVerificationStatus = 'pending';
  DateTime? verificationExpiresAt =
      DateTime.now().toUtc().add(const Duration(minutes: 5));

  @override
  String? get reporterScopeId => 'test-user';

  @override
  Future<IncidentReceipt> createSensorIncident(
      DetectionEvent event, LocationFix location,
      {required String clientRequestId}) async {
    createRequests++;
    clientRequestIds.add(clientRequestId);
    if (createError != null) throw createError!;
    return IncidentReceipt(
      id: 45,
      verificationExpiresAt: verificationExpiresAt,
      status: currentStatus,
      verificationStatus: currentVerificationStatus,
    );
  }

  @override
  Future<IncidentStatusSnapshot> getIncidentStatus(int incidentId) async {
    statusRequests++;
    if (statusError != null) throw statusError!;
    final deferredResponse = nextStatusResponse;
    if (deferredResponse != null) {
      nextStatusResponse = null;
      return deferredResponse.future;
    }
    return IncidentStatusSnapshot(
      id: incidentId,
      status: currentStatus,
      verificationStatus: currentVerificationStatus,
      hospitalRequests: hospitalRequests,
    );
  }

  @override
  Future<IncidentStatusSnapshot> confirmIncident(int incidentId) async {
    confirmRequests++;
    final gate = confirmGate;
    if (gate != null) await gate.future;
    if (confirmError != null) throw confirmError!;
    currentStatus = 'verified';
    currentVerificationStatus = 'confirmed';
    return IncidentStatusSnapshot(
      id: incidentId,
      status: currentStatus,
      verificationStatus: currentVerificationStatus,
      hospitalRequests: hospitalRequests,
    );
  }

  @override
  Future<IncidentStatusSnapshot> cancelIncident(int incidentId) async {
    cancelRequests++;
    if (cancelError != null) throw cancelError!;
    currentStatus = 'cancelled';
    currentVerificationStatus = 'cancelled';
    return IncidentStatusSnapshot(
      id: incidentId,
      status: currentStatus,
      verificationStatus: currentVerificationStatus,
    );
  }

  @override
  Future<IncidentStatusSnapshot> expireIncident(int incidentId) async {
    expireRequests++;
    if (expireError != null) throw expireError!;
    currentStatus = 'cancelled';
    currentVerificationStatus = 'expired';
    return IncidentStatusSnapshot(
      id: incidentId,
      status: currentStatus,
      verificationStatus: currentVerificationStatus,
    );
  }

  @override
  Future<void> createVictimAssessment(
    int incidentId,
    VictimAssessmentInput assessment,
  ) async {
    assessmentRequests++;
    if (assessmentError != null) throw assessmentError!;
    currentStatus = 'assessment_completed';
  }
}

class MemoryIncidentOutboxStore implements IncidentOutboxStore {
  final Map<String, PendingIncidentReport> reports = {};

  @override
  Future<List<PendingIncidentReport>> loadAll({
    required String reporterScopeId,
  }) async =>
      List.unmodifiable(
        reports.values
            .where((report) => report.reporterScopeId == reporterScopeId),
      );

  @override
  Future<PendingIncidentReport?> read(
    String eventId, {
    required String reporterScopeId,
  }) async {
    final report = reports[eventId];
    return report?.reporterScopeId == reporterScopeId ? report : null;
  }

  @override
  Future<void> save(PendingIncidentReport report) async {
    reports[report.event.id] = report;
  }

  @override
  Future<void> remove(
    String eventId, {
    required String reporterScopeId,
  }) async {
    if (reports[eventId]?.reporterScopeId == reporterScopeId) {
      reports.remove(eventId);
    }
  }
}

class MemoryDetectionHistoryStore implements DetectionHistoryStore {
  final List<DetectionHistoryRecord> records = [];

  @override
  Future<List<DetectionHistoryRecord>> load() async =>
      List.unmodifiable(records);

  @override
  Future<void> save(DetectionHistoryRecord record) async {
    records.removeWhere((value) => value.id == record.id);
    records.insert(0, record);
  }
}

class FakeMotionSensorSource implements MotionSensorSource {
  FakeMotionSensorSource() {
    accelerationController = StreamController<SensorVector>.broadcast(
      sync: true,
      onCancel: () {
        accelerationCancelCount++;
      },
    );
    rotationController = StreamController<SensorVector>.broadcast(
      sync: true,
      onCancel: () {
        rotationCancelCount++;
      },
    );
  }

  late final StreamController<SensorVector> accelerationController;
  late final StreamController<SensorVector> rotationController;
  int accelerationCancelCount = 0;
  int rotationCancelCount = 0;

  @override
  Stream<SensorVector> accelerationEvents(Duration samplingPeriod) =>
      accelerationController.stream;

  @override
  Stream<SensorVector> rotationEvents(Duration samplingPeriod) =>
      rotationController.stream;

  Future<void> close() async {
    await accelerationController.close();
    await rotationController.close();
  }
}

DetectionEvent testDetection({
  String id = 'event-1',
  DateTime? detectedAt,
}) =>
    DetectionEvent(
      id: id,
      detectedAt: detectedAt ?? DateTime.utc(2026, 12, 16, 22),
      confidence: 0.78,
      peakAcceleration: 28,
      peakRotation: 3.4,
      summary: 'Test motion event summary.',
    );
