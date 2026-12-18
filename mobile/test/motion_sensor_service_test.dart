import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/detection_event.dart';
import 'package:rescuelpulse_ai/services/detection_engine.dart';
import 'package:rescuelpulse_ai/services/motion_sensor_service.dart';

import 'test_fakes.dart';

void main() {
  test('simulated sensor streams produce one detection and stop cleanly',
      () async {
    final source = FakeMotionSensorSource();
    final service = SensorMonitoringService(
      source: source,
      engine: AccidentDetectionEngine(),
    );
    final detections = <DetectionEvent>[];
    final errors = <Object>[];
    final started = service.start(
      onDetection: detections.add,
      onError: errors.add,
    );
    source.accelerationController.add(const SensorVector(0, 0, 0));
    source.rotationController.add(const SensorVector(0, 0, 0));
    await started;

    source.rotationController.add(const SensorVector(3.5, 0, 0));
    source.accelerationController.add(const SensorVector(28, 0, 0));

    expect(detections, hasLength(1));
    expect(errors, isEmpty);
    await service.stop();
    expect(service.isRunning, isFalse);
    await source.close();
  });

  test('missing device sensor readings are reported as unavailable', () async {
    final source = FakeMotionSensorSource();
    final service = SensorMonitoringService(
      source: source,
      sensorStartupTimeout: const Duration(milliseconds: 5),
    );

    await expectLater(
      service.start(onDetection: (_) {}, onError: (_) {}),
      throwsA(isA<SensorUnavailableException>()),
    );
    expect(service.isRunning, isFalse);
    await source.close();
  });

  test('sensor stream errors are surfaced to the monitor', () async {
    final source = FakeMotionSensorSource();
    final service = SensorMonitoringService(
      source: source,
      sensorStartupTimeout: const Duration(seconds: 1),
    );
    final errors = <Object>[];
    final started = service.start(
      onDetection: (_) {},
      onError: errors.add,
    );
    source.accelerationController.add(const SensorVector(0, 0, 0));
    source.rotationController.add(const SensorVector(0, 0, 0));
    await started;

    source.accelerationController.addError(StateError('sensor disconnected'));
    await Future<void>.delayed(Duration.zero);

    expect(errors, hasLength(1));
    expect(service.isRunning, isFalse);
    await Future<void>.delayed(Duration.zero);
    expect(source.accelerationCancelCount, 1);
    expect(source.rotationCancelCount, 1);
    await service.stop();
    await source.close();
  });

  test('stop and restart cancel old subscriptions before starting again',
      () async {
    final source = FakeMotionSensorSource();
    final service = SensorMonitoringService(
      source: source,
      sensorStartupTimeout: const Duration(seconds: 1),
    );

    final started = service.start(onDetection: (_) {}, onError: (_) {});
    source.accelerationController.add(const SensorVector(0, 0, 0));
    source.rotationController.add(const SensorVector(0, 0, 0));
    await started;

    await service.stop();
    expect(service.isRunning, isFalse);
    expect(source.accelerationCancelCount, 1);
    expect(source.rotationCancelCount, 1);

    final startedAgain = service.start(onDetection: (_) {}, onError: (_) {});
    source.accelerationController.add(const SensorVector(0, 0, 0));
    source.rotationController.add(const SensorVector(0, 0, 0));
    await startedAgain;

    expect(service.isRunning, isTrue);
    expect(source.accelerationCancelCount, 1);
    expect(source.rotationCancelCount, 1);

    await service.dispose();
    expect(source.accelerationCancelCount, 2);
    expect(source.rotationCancelCount, 2);
    await expectLater(
      service.start(onDetection: (_) {}, onError: (_) {}),
      throwsA(isA<SensorUnavailableException>()),
    );
    await source.close();
  });

  test('timeout disposal cancels both sensor subscriptions', () async {
    final source = FakeMotionSensorSource();
    final service = SensorMonitoringService(
      source: source,
      sensorStartupTimeout: const Duration(milliseconds: 5),
    );

    await expectLater(
      service.start(onDetection: (_) {}, onError: (_) {}),
      throwsA(isA<SensorUnavailableException>()),
    );
    await service.dispose();

    expect(source.accelerationCancelCount, 1);
    expect(source.rotationCancelCount, 1);
    await source.close();
  });
}
