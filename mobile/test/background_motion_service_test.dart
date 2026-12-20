import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/services/background_motion_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('rescuelpulse/background_monitoring');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  tearDown(() {
    messenger.setMockMethodCallHandler(channel, null);
    debugDefaultTargetPlatformOverride = null;
  });

  test('starts native monitoring with the configured detection thresholds',
      () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    final calls = <MethodCall>[];
    messenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call);
      if (call.method == 'isRunning') return true;
      return null;
    });

    await BackgroundMotionService().start(
      samplingPeriod: const Duration(milliseconds: 100),
      impactThreshold: 24,
      combinedAccelerationThreshold: 12,
      rotationThreshold: 3,
      demoMode: false,
    );

    expect(calls.first.method, 'start');
    expect(calls.first.arguments, {
      'sampleIntervalUs': 100000,
      'impactThreshold': 24.0,
      'combinedThreshold': 12.0,
      'rotationThreshold': 3.0,
      'demoMode': false,
    });
  });

  test('reads and consumes background impact events from the native service',
      () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    messenger.setMockMethodCallHandler(channel, (call) async {
      if (call.method == 'consumeDetection') {
        return {
          'timestamp': 1800000000000,
          'acceleration': 26.5,
          'rotation': 3.4,
        };
      }
      return null;
    });

    final event = await BackgroundMotionService().consumeDetection();

    expect(event, isNotNull);
    expect(event!.event.peakAcceleration, 26.5);
    expect(event.event.peakRotation, 3.4);
    expect(event.event.summary, contains('background'));
  });

  test('requests native reconciliation when a pending detection is cancelled',
      () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    final calls = <String>[];
    messenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call.method);
      return null;
    });

    await BackgroundMotionService().cancelPendingDetection();

    expect(calls, ['cancelPendingDetection']);
  });
}
