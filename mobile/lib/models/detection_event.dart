import 'dart:math' as math;

class SensorVector {
  const SensorVector(this.x, this.y, this.z);

  final double x;
  final double y;
  final double z;

  bool get isFinite => x.isFinite && y.isFinite && z.isFinite;

  double get magnitude => math.sqrt(x * x + y * y + z * z);
}

class MotionReading {
  const MotionReading({
    required this.timestamp,
    required this.acceleration,
    required this.rotation,
  });

  final DateTime timestamp;
  final SensorVector acceleration;
  final SensorVector rotation;

  double get accelerationMagnitude => acceleration.magnitude;
  double get rotationMagnitude => rotation.magnitude;

  bool get isValid =>
      acceleration.isFinite &&
      rotation.isFinite &&
      accelerationMagnitude <= 100 &&
      rotationMagnitude <= 35;
}

class DetectionEvent {
  const DetectionEvent({
    required this.id,
    required this.detectedAt,
    required this.confidence,
    required this.peakAcceleration,
    required this.peakRotation,
    required this.summary,
    this.detectionSource = 'mobile_sensor',
  });

  final String id;
  final DateTime detectedAt;
  final double confidence;
  final double peakAcceleration;
  final double peakRotation;
  final String summary;
  final String detectionSource;
}

class LocationFix {
  const LocationFix({
    required this.latitude,
    required this.longitude,
    required this.accuracyMeters,
  });

  final double latitude;
  final double longitude;
  final double accuracyMeters;
}
