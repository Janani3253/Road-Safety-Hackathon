import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:rescuelpulse_ai/models/detection_event.dart';
import 'package:rescuelpulse_ai/screens/home_screen.dart';
import 'package:rescuelpulse_ai/services/api_service.dart';
import 'package:rescuelpulse_ai/services/location_service.dart';
import 'package:rescuelpulse_ai/services/motion_sensor_service.dart';

import 'test_fakes.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const backgroundChannel = MethodChannel('rescuelpulse/background_monitoring');
  const secureStorageChannel =
      MethodChannel('plugins.it_nomads.com/flutter_secure_storage');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  testWidgets('motion monitoring stops in background and resumes in foreground',
      (tester) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    var backgroundRunning = false;
    final backgroundCalls = <String>[];
    messenger.setMockMethodCallHandler(secureStorageChannel, (call) async {
      if (call.method == 'read') return null;
      return null;
    });
    messenger.setMockMethodCallHandler(backgroundChannel, (call) async {
      backgroundCalls.add(call.method);
      if (call.method == 'start') backgroundRunning = true;
      if (call.method == 'stop') backgroundRunning = false;
      if (call.method == 'isRunning' || call.method == 'isEnabled') {
        return backgroundRunning;
      }
      if (call.method == 'isSubmissionConfigured') return false;
      return null;
    });
    tester.view.physicalSize = const Size(900, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final sensorSource = FakeMotionSensorSource();
    final sensorService = SensorMonitoringService(
      source: sensorSource,
      sensorStartupTimeout: const Duration(seconds: 1),
    );
    final apiService = ApiService(
      client: MockClient(
        (_) async => http.Response('{"status":"ok"}', 200),
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: HomeScreen(
          apiService: apiService,
          sensorMonitoringService: sensorService,
          locationService: LocationService(platform: FakeLocationPlatform()),
          historyStore: MemoryDetectionHistoryStore(),
          outboxStore: MemoryIncidentOutboxStore(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Start motion monitoring'));
    await tester.tap(find.text('Start motion monitoring'));
    await tester.pump();
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 50)),
    );
    expect(
      sensorService.isRunning,
      isTrue,
      reason: 'Sensor restart had not completed: $backgroundCalls',
    );
    sensorSource.accelerationController.add(const SensorVector(0, 0, 0));
    sensorSource.rotationController.add(const SensorVector(0, 0, 0));
    await tester.pumpAndSettle();
    expect(
      sensorService.isRunning,
      isTrue,
      reason: 'Background channel calls: $backgroundCalls',
    );

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump();
    expect(sensorService.isRunning, isFalse);

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 50)),
    );
    expect(
      sensorService.isRunning,
      isTrue,
      reason: 'Sensor restart had not completed: $backgroundCalls',
    );
    sensorSource.accelerationController.add(const SensorVector(0, 0, 0));
    sensorSource.rotationController.add(const SensorVector(0, 0, 0));
    await tester.pumpAndSettle();
    expect(
      sensorService.isRunning,
      isTrue,
      reason: 'Background channel calls: $backgroundCalls',
    );

    await tester.pumpWidget(const SizedBox.shrink());
    await sensorSource.close();
    messenger.setMockMethodCallHandler(backgroundChannel, null);
    messenger.setMockMethodCallHandler(secureStorageChannel, null);
    debugDefaultTargetPlatformOverride = null;
  });
}
