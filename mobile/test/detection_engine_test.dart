import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/detection_event.dart';
import 'package:rescuelpulse_ai/services/detection_engine.dart';

void main() {
  group('AccidentDetectionEngine', () {
    final start = DateTime.utc(2026, 12, 16, 22);

    MotionReading reading(
      int milliseconds, {
      double acceleration = 0,
      double rotation = 0,
    }) =>
        MotionReading(
          timestamp: start.add(Duration(milliseconds: milliseconds)),
          acceleration: SensorVector(acceleration, 0, 0),
          rotation: SensorVector(rotation, 0, 0),
        );

    test('normal movement does not create an alert', () {
      final engine = AccidentDetectionEngine();

      expect(
          engine.addReading(reading(0, acceleration: 1, rotation: .2)), isNull);
      expect(engine.addReading(reading(100, acceleration: 2, rotation: .4)),
          isNull);
      expect(engine.addReading(reading(200, acceleration: 3, rotation: .7)),
          isNull);
    });

    test('strong impact-like acceleration with rotation is detected', () {
      final engine = AccidentDetectionEngine();

      engine.addReading(reading(0));
      final event = engine.addReading(
        reading(100, acceleration: 28, rotation: 3.5),
      );

      expect(event, isNotNull);
      expect(event!.confidence, inInclusiveRange(.5, .95));
      expect(event.summary, contains('m/s²'));
    });

    test('sudden acceleration and gyroscope combination is detected', () {
      final engine = AccidentDetectionEngine();

      engine.addReading(reading(0));
      final event = engine.addReading(
        reading(100, acceleration: 14, rotation: 3.4),
      );

      expect(event, isNotNull);
    });

    test('invalid and extreme values are ignored', () {
      final engine = AccidentDetectionEngine();

      expect(
        engine.addReading(
          MotionReading(
            timestamp: start,
            acceleration: const SensorVector(double.nan, 0, 0),
            rotation: const SensorVector(4, 0, 0),
          ),
        ),
        isNull,
      );
      expect(engine.addReading(reading(100, acceleration: 101, rotation: 40)),
          isNull);
    });

    test('one event is latched to prevent duplicate alerts', () {
      final engine = AccidentDetectionEngine();

      expect(engine.addReading(reading(0, acceleration: 28, rotation: 3.5)),
          isNotNull);
      expect(engine.addReading(reading(100, acceleration: 30, rotation: 4)),
          isNull);
      engine.resetAfterAlert(start.add(const Duration(milliseconds: 200)));
      expect(
        engine.addReading(reading(300, acceleration: 28, rotation: 3.5)),
        isNull,
      );
    });

    test('thresholds are configurable', () {
      final engine = AccidentDetectionEngine(
        config: const DetectionConfig(
          impactThreshold: 40,
          repeatedImpactThreshold: 35,
          combinedAccelerationThreshold: 35,
          rotationThreshold: 8,
        ),
      );

      expect(engine.addReading(reading(0, acceleration: 28, rotation: 3.5)),
          isNull);
    });
  });
}
