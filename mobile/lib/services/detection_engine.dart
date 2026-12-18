import '../models/detection_event.dart';

class DetectionConfig {
  const DetectionConfig({
    this.samplingPeriod = const Duration(milliseconds: 100),
    this.window = const Duration(seconds: 2),
    this.impactThreshold = 24,
    this.repeatedImpactThreshold = 18,
    this.combinedAccelerationThreshold = 12,
    this.suddenAccelerationChangeThreshold = 8,
    this.rotationThreshold = 3,
    this.strongImpactRotationThreshold = 2.2,
    this.impactPairWindow = const Duration(milliseconds: 350),
    this.combinationWindow = const Duration(seconds: 1),
    this.duplicateCooldown = const Duration(minutes: 2),
  });

  final Duration samplingPeriod;
  final Duration window;
  final double impactThreshold;
  final double repeatedImpactThreshold;
  final double combinedAccelerationThreshold;
  final double suddenAccelerationChangeThreshold;
  final double rotationThreshold;
  final double strongImpactRotationThreshold;
  final Duration impactPairWindow;
  final Duration combinationWindow;
  final Duration duplicateCooldown;
}

class AccidentDetectionEngine {
  AccidentDetectionEngine({this.config = const DetectionConfig()});

  final DetectionConfig config;
  final List<MotionReading> _readings = [];
  DateTime? _cooldownUntil;
  bool _latched = false;

  DetectionEvent? addReading(MotionReading reading) {
    if (!reading.isValid) return null;

    _readings.add(reading);
    _readings.removeWhere(
      (sample) =>
          reading.timestamp.difference(sample.timestamp) > config.window,
    );

    if (_latched ||
        (_cooldownUntil != null &&
            reading.timestamp.isBefore(_cooldownUntil!))) {
      return null;
    }

    final recent = _readings
        .where(
          (sample) =>
              reading.timestamp.difference(sample.timestamp) <=
              config.combinationWindow,
        )
        .toList(growable: false);
    final peakAcceleration = recent
        .map((sample) => sample.accelerationMagnitude)
        .fold<double>(0, _max);
    final peakRotation =
        recent.map((sample) => sample.rotationMagnitude).fold<double>(0, _max);
    final accelerationChange = _largestAccelerationChange(recent);

    final strongImpactWithRotation = recent.any(
      (sample) =>
          sample.accelerationMagnitude >= config.impactThreshold &&
          recent.any(
            (rotationSample) =>
                sample.timestamp
                        .difference(rotationSample.timestamp)
                        .inMilliseconds
                        .abs() <=
                    config.combinationWindow.inMilliseconds &&
                rotationSample.rotationMagnitude >=
                    config.strongImpactRotationThreshold,
          ),
    );
    final repeatedImpacts = _hasRepeatedImpactPair(reading.timestamp);
    final unusualCombination =
        peakAcceleration >= config.combinedAccelerationThreshold &&
            peakRotation >= config.rotationThreshold &&
            accelerationChange >= config.suddenAccelerationChangeThreshold;

    if (!strongImpactWithRotation && !repeatedImpacts && !unusualCombination) {
      return null;
    }

    _latched = true;
    final confidence = (0.50 +
            0.18 * (peakAcceleration / config.impactThreshold).clamp(0, 1.5) +
            0.12 * (peakRotation / config.rotationThreshold).clamp(0, 1.5))
        .clamp(0.50, 0.95)
        .toDouble();
    return DetectionEvent(
      id: reading.timestamp.toUtc().microsecondsSinceEpoch.toString(),
      detectedAt: reading.timestamp,
      confidence: confidence,
      peakAcceleration: peakAcceleration,
      peakRotation: peakRotation,
      summary:
          'Impact-like acceleration ${peakAcceleration.toStringAsFixed(1)} m/s² '
          'and rotation ${peakRotation.toStringAsFixed(1)} rad/s in a short window.',
    );
  }

  bool _hasRepeatedImpactPair(DateTime now) {
    final impacts = _readings
        .where(
          (sample) =>
              sample.accelerationMagnitude >= config.repeatedImpactThreshold &&
              sample.rotationMagnitude >=
                  config.strongImpactRotationThreshold &&
              now.difference(sample.timestamp) <= config.window,
        )
        .toList(growable: false);
    for (var first = 0; first < impacts.length; first++) {
      for (var second = first + 1; second < impacts.length; second++) {
        if (impacts[second].timestamp.difference(impacts[first].timestamp) <=
            config.impactPairWindow) {
          return true;
        }
      }
    }
    return false;
  }

  double _largestAccelerationChange(List<MotionReading> readings) {
    var largest = 0.0;
    for (var index = 1; index < readings.length; index++) {
      final change = (readings[index].accelerationMagnitude -
              readings[index - 1].accelerationMagnitude)
          .abs();
      largest = _max(largest, change);
    }
    return largest;
  }

  void resetAfterAlert(DateTime now) {
    _readings.clear();
    if (_latched) {
      _latched = false;
      _cooldownUntil = now.add(config.duplicateCooldown);
    }
  }

  void clearWindow() => _readings.clear();
}

double _max(double first, double second) => first > second ? first : second;
