import 'package:flutter/foundation.dart';

class AppConfig {
  AppConfig._();

  static const _configuredApiBaseUrl = String.fromEnvironment('API_BASE_URL');
  static const demoModeEnabled = bool.fromEnvironment(
    'DEMO_MODE_ENABLED',
    defaultValue: false,
  );

  static String get apiBaseUrl => resolveApiBaseUrl(
        explicitUrl: _configuredApiBaseUrl,
        platform: defaultTargetPlatform,
        isRelease: kReleaseMode,
      );

  static String resolveApiBaseUrl({
    required String explicitUrl,
    required TargetPlatform platform,
    required bool isRelease,
  }) {
    final trimmed = explicitUrl.trim();
    if (trimmed.isNotEmpty) return trimmed;
    if (platform == TargetPlatform.android) {
      if (isRelease) {
        throw StateError(
          'API_BASE_URL must be configured with --dart-define for Android release builds.',
        );
      }
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  static const sensorSampleIntervalMs = int.fromEnvironment(
    'SENSOR_SAMPLE_INTERVAL_MS',
    defaultValue: 100,
  );
  static const _impactThreshold = String.fromEnvironment(
    'ACCIDENT_IMPACT_THRESHOLD',
    defaultValue: '24',
  );
  static const _combinedAccelerationThreshold = String.fromEnvironment(
    'ACCIDENT_COMBINED_ACCEL_THRESHOLD',
    defaultValue: '12',
  );
  static const _rotationThreshold = String.fromEnvironment(
    'ACCIDENT_ROTATION_THRESHOLD',
    defaultValue: '3',
  );
  static final impactThreshold = _positiveThreshold(_impactThreshold, 24);
  static final combinedAccelerationThreshold =
      _positiveThreshold(_combinedAccelerationThreshold, 12);
  static final rotationThreshold = _positiveThreshold(_rotationThreshold, 3);
  static const _emergencyCountdownSeconds = int.fromEnvironment(
    'EMERGENCY_COUNTDOWN_SECONDS',
    defaultValue: 60,
  );
  static final emergencyCountdownSeconds =
      _emergencyCountdownSeconds.clamp(5, 120).toInt();

  static double _positiveThreshold(String value, double fallback) {
    final parsed = double.tryParse(value);
    return parsed != null && parsed.isFinite && parsed > 0 ? parsed : fallback;
  }
}
