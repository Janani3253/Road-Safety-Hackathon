import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/detection_history_record.dart';
import 'package:rescuelpulse_ai/screens/emergency_alert_screen.dart';
import 'package:rescuelpulse_ai/services/emergency_workflow.dart';
import 'package:rescuelpulse_ai/services/location_service.dart';

import 'test_fakes.dart';

void main() {
  setUp(() {
    TestWidgetsFlutterBinding.ensureInitialized();
  });

  testWidgets('countdown expiration records unanswered without confirmation',
      (tester) async {
    tester.view.physicalSize = const Size(900, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = FakeIncidentApi();
    final history = MemoryDetectionHistoryStore();
    final workflow = EmergencyWorkflow(
      event: testDetection(),
      api: api,
      locationService: LocationService(platform: FakeLocationPlatform()),
      historyStore: history,
      outboxStore: MemoryIncidentOutboxStore(),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: EmergencyAlertScreen(
          workflow: workflow,
          countdownDuration: const Duration(seconds: 30),
        ),
      ),
    );
    await workflow.reportPreparation;

    await tester.pump(const Duration(seconds: 30));
    await tester.pump();

    expect(find.textContaining('No response recorded.'), findsOneWidget);
    expect(workflow.status, DetectionRecordStatus.unanswered);
    expect(api.confirmRequests, 0);
    expect(find.text('Request Emergency Help'), findsOneWidget);
    workflow.dispose();
  });

  testWidgets('safe action cancels without confirming', (tester) async {
    tester.view.physicalSize = const Size(900, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = FakeIncidentApi();
    final workflow = EmergencyWorkflow(
      event: testDetection(),
      api: api,
      locationService: LocationService(platform: FakeLocationPlatform()),
      historyStore: MemoryDetectionHistoryStore(),
      outboxStore: MemoryIncidentOutboxStore(),
    );
    await tester.pumpWidget(
      MaterialApp(home: EmergencyAlertScreen(workflow: workflow)),
    );
    await workflow.reportPreparation;
    await tester.pump();

    await tester.tap(find.text('I am Safe – Cancel Alert'));
    await tester.pump();
    await tester.pump();

    expect(
        find.textContaining('Alert cancelled by the server.'), findsOneWidget);
    expect(api.cancelRequests, 1);
    expect(api.confirmRequests, 0);
    workflow.dispose();
  });

  testWidgets('countdown accounts for time spent in the background',
      (tester) async {
    tester.view.physicalSize = const Size(900, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var now = DateTime.utc(2026, 12, 16, 22);
    final workflow = EmergencyWorkflow(
      event: testDetection(),
      api: FakeIncidentApi(),
      locationService: LocationService(platform: FakeLocationPlatform()),
      historyStore: MemoryDetectionHistoryStore(),
      outboxStore: MemoryIncidentOutboxStore(),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: EmergencyAlertScreen(
          workflow: workflow,
          countdownDuration: const Duration(seconds: 30),
          clock: () => now,
        ),
      ),
    );
    await workflow.reportPreparation;

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump();
    now = now.add(const Duration(seconds: 31));
    await tester.pump(const Duration(seconds: 31));
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();

    expect(workflow.status, DetectionRecordStatus.unanswered);
    expect(find.textContaining('No response recorded.'), findsOneWidget);
    workflow.dispose();
  });
}
