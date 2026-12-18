import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/detection_history_record.dart';
import 'package:rescuelpulse_ai/models/victim_assessment_input.dart';
import 'package:rescuelpulse_ai/services/api_service.dart';
import 'package:rescuelpulse_ai/services/emergency_workflow.dart';
import 'package:rescuelpulse_ai/services/location_service.dart';

import 'test_fakes.dart';

void main() {
  group('EmergencyWorkflow', () {
    late FakeIncidentApi api;
    late MemoryDetectionHistoryStore history;
    late MemoryIncidentOutboxStore outbox;
    late EmergencyWorkflow workflow;

    EmergencyWorkflow createWorkflow({
      FakeLocationPlatform? locationPlatform,
    }) =>
        EmergencyWorkflow(
          event: testDetection(),
          api: api,
          locationService: LocationService(
            platform: locationPlatform ?? FakeLocationPlatform(),
          ),
          historyStore: history,
          outboxStore: outbox,
        );

    setUp(() {
      api = FakeIncidentApi();
      history = MemoryDetectionHistoryStore();
      outbox = MemoryIncidentOutboxStore();
      workflow = createWorkflow();
    });

    tearDown(() {
      workflow.dispose();
    });

    test('cancel records local cancellation and calls existing cancel API',
        () async {
      workflow.start();
      await workflow.reportPreparation;

      await workflow.cancel();

      expect(workflow.status, DetectionRecordStatus.cancelled);
      expect(api.createRequests, 1);
      expect(api.cancelRequests, 1);
      expect(api.confirmRequests, 0);
      expect(history.records.single.status, DetectionRecordStatus.cancelled);
    });

    test('requesting help creates a pending report then confirms it', () async {
      workflow.start();

      await workflow.requestHelp();

      expect(api.createRequests, 1);
      expect(api.confirmRequests, 1);
      expect(workflow.status, DetectionRecordStatus.confirmed);
      expect(workflow.location?.latitude, 12.9716);
    });

    test('no response never confirms the pending report', () async {
      workflow.start();
      await workflow.reportPreparation;

      await workflow.markUnanswered();

      expect(workflow.status, DetectionRecordStatus.unanswered);
      expect(api.createRequests, 1);
      expect(api.confirmRequests, 0);
      expect(history.records.single.status, DetectionRecordStatus.unanswered);
    });

    test('backend verification expires only after its deadline', () async {
      api.verificationExpiresAt =
          DateTime.now().toUtc().subtract(const Duration(seconds: 1));
      workflow.start();
      await workflow.reportPreparation;
      await Future<void>.delayed(Duration.zero);
      await workflow.checkVerificationExpiry();

      expect(api.expireRequests, 1);
      expect(api.confirmRequests, 0);
      expect(workflow.status, DetectionRecordStatus.expired);
      expect(history.records.single.status, DetectionRecordStatus.expired);
    });

    test('network failure is saved and only retries after a user action',
        () async {
      api.createError = Exception('network unavailable');
      workflow.start();
      await workflow.reportPreparation;

      expect(workflow.status, DetectionRecordStatus.submissionFailed);
      expect(api.createRequests, 1);
      expect(api.confirmRequests, 0);
      expect(workflow.submissionError, contains('network unavailable'));
      expect(outbox.reports, contains('event-1'));

      api.createError = null;
      await workflow.retrySubmission();

      expect(api.createRequests, 2);
      expect(api.clientRequestIds, ['event-1', 'event-1']);
      expect(api.confirmRequests, 0);
      expect(workflow.incidentId, 45);
      expect(outbox.reports, isEmpty);
      expect(workflow.status, DetectionRecordStatus.pending);
    });

    test('ambiguous failed report can sync a cancellation without confirming',
        () async {
      api.createError = Exception('connection lost');
      workflow.start();
      await workflow.reportPreparation;

      await workflow.cancel();
      expect(workflow.canReconcileCancellation, isTrue);
      expect(outbox.reports['event-1']?.cancelRequested, isTrue);

      api.createError = null;
      await workflow.retrySubmission();

      expect(api.clientRequestIds, ['event-1', 'event-1']);
      expect(api.cancelRequests, 1);
      expect(api.confirmRequests, 0);
      expect(workflow.verificationStatus, 'cancelled');
      expect(outbox.reports, isEmpty);
    });

    test('expired authentication keeps report queued and asks for sign-in',
        () async {
      api.createError = ApiException(
        'Unauthorized',
        401,
        Uri.parse('http://localhost/api/v1/incidents'),
      );

      workflow.start();
      await workflow.reportPreparation;

      expect(workflow.requiresSignIn, isTrue);
      expect(workflow.status, DetectionRecordStatus.submissionFailed);
      expect(outbox.reports, contains('event-1'));
      expect(workflow.submissionError, contains('sign-in has expired'));
    });

    test('forbidden account is not mislabeled as an expired session', () async {
      api.createError = ApiException(
        'Forbidden',
        403,
        Uri.parse('http://localhost/api/v1/incidents'),
      );

      workflow.start();
      await workflow.reportPreparation;

      expect(workflow.requiresSignIn, isFalse);
      expect(workflow.submissionError, contains('not permitted'));
      expect(outbox.reports, contains('event-1'));
    });

    test('status refresh stores backend state and synchronization time',
        () async {
      workflow.start();
      await workflow.reportPreparation;
      api.currentStatus = 'ambulance_assigned';

      await workflow.refreshServerStatus();

      expect(workflow.backendStatus, 'ambulance_assigned');
      expect(workflow.lastSyncedAt, isNotNull);
      expect(history.records.single.incidentId, 45);
      expect(history.records.single.backendStatus, 'ambulance_assigned');
    });

    test('failed cancellation does not claim that backend cancelled', () async {
      workflow.start();
      await workflow.reportPreparation;
      api.cancelError = Exception('network unavailable');

      await expectLater(workflow.cancel(), throwsA(isA<Exception>()));

      expect(workflow.status, DetectionRecordStatus.pending);
      expect(workflow.verificationStatus, 'pending');
      expect(workflow.actionError, contains('not confirmed'));
    });

    test('assessment submits observations through the existing incident API',
        () async {
      workflow.start();
      await workflow.requestHelp();

      await workflow.createVictimAssessment(
        const VictimAssessmentInput(
          totalVictimCount: 3,
          consciousVictimCount: 1,
          unconsciousVictimCount: 1,
          accidentType: 'vehicle_collision',
        ),
      );

      expect(api.assessmentRequests, 1);
      expect(api.currentStatus, 'assessment_completed');
      expect(workflow.backendStatus, 'assessment_completed');
    });

    test('location denial creates only a local event', () async {
      final denied = FakeLocationPlatform()
        ..permission = DeviceLocationPermission.denied
        ..requestedPermission = DeviceLocationPermission.denied;
      workflow = createWorkflow(locationPlatform: denied);
      workflow.start();
      await workflow.reportPreparation;

      expect(api.createRequests, 0);
      expect(workflow.submissionError, contains('permission was denied'));
    });
  });
}
