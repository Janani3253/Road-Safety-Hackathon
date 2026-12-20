import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../models/detection_event.dart';
import 'incident_api.dart';

class BackgroundMotionService {
  static const MethodChannel _channel =
      MethodChannel('rescuelpulse/background_monitoring');

  bool get isSupported => defaultTargetPlatform == TargetPlatform.android;

  Future<bool> start({
    required Duration samplingPeriod,
    required double impactThreshold,
    required double combinedAccelerationThreshold,
    required double rotationThreshold,
    required bool demoMode,
    String? accessToken,
    String? incidentEndpoint,
  }) async {
    if (!isSupported) return false;
    final endpoint =
        incidentEndpoint == null ? null : Uri.tryParse(incidentEndpoint);
    final canSubmitInBackground = accessToken != null &&
        accessToken.isNotEmpty &&
        endpoint?.scheme == 'https' &&
        endpoint?.host.isNotEmpty == true;
    await _channel.invokeMethod<void>('start', {
      'sampleIntervalUs': samplingPeriod.inMicroseconds,
      'impactThreshold': impactThreshold,
      'combinedThreshold': combinedAccelerationThreshold,
      'rotationThreshold': rotationThreshold,
      'demoMode': demoMode,
      if (canSubmitInBackground) 'accessToken': accessToken,
      if (canSubmitInBackground) 'incidentEndpoint': endpoint.toString(),
    });
    for (var attempt = 0; attempt < 10; attempt++) {
      if (await isRunning()) return canSubmitInBackground;
      await Future<void>.delayed(const Duration(milliseconds: 100));
    }
    throw PlatformException(
      code: 'foreground_service_not_ready',
      message: 'Android did not confirm that motion monitoring started.',
    );
  }

  Future<bool> isRunning() async {
    if (!isSupported) return false;
    return await _channel.invokeMethod<bool>('isRunning') ?? false;
  }

  Future<bool> isEnabled() async {
    if (!isSupported) return false;
    return await _channel.invokeMethod<bool>('isEnabled') ?? false;
  }

  Future<bool> isSubmissionConfigured() async {
    if (!isSupported) return false;
    return await _channel.invokeMethod<bool>('isSubmissionConfigured') ?? false;
  }

  Future<bool> configureSubmission({
    required String? accessToken,
    required String incidentEndpoint,
  }) async {
    if (!isSupported) return false;
    final endpoint = Uri.tryParse(incidentEndpoint);
    final canSubmit = accessToken != null &&
        accessToken.isNotEmpty &&
        endpoint?.scheme == 'https' &&
        endpoint?.host.isNotEmpty == true;
    return await _channel.invokeMethod<bool>('configureSubmission', {
          if (canSubmit) 'accessToken': accessToken,
          if (canSubmit) 'incidentEndpoint': endpoint.toString(),
        }) ??
        false;
  }

  Future<BackgroundDetection?> consumeDetection() async {
    if (!isSupported) return null;
    final result =
        await _channel.invokeMapMethod<String, Object?>('consumeDetection');
    if (result == null) return null;
    final timestamp = result['timestamp'] as int?;
    final acceleration = (result['acceleration'] as num?)?.toDouble() ?? 0;
    final rotation = (result['rotation'] as num?)?.toDouble() ?? 0;
    final detectedAt = DateTime.fromMillisecondsSinceEpoch(
      timestamp ?? DateTime.now().millisecondsSinceEpoch,
    );
    final id = result['incidentId'];
    final clientRequestId = result['clientRequestId'];
    final expiry = result['verificationExpiresAt'];
    final receipt = id is int && id > 0
        ? IncidentReceipt(
            id: id,
            verificationExpiresAt:
                expiry is String ? DateTime.tryParse(expiry) : null,
            status: 'verification_pending',
            verificationStatus: 'pending',
          )
        : null;
    return BackgroundDetection(
      event: DetectionEvent(
        id: clientRequestId is String && clientRequestId.isNotEmpty
            ? 'background_$clientRequestId'
            : detectedAt.toUtc().microsecondsSinceEpoch.toString(),
        detectedAt: detectedAt,
        confidence: 0.75,
        peakAcceleration: acceleration,
        peakRotation: rotation,
        summary:
            'Potential impact-like movement was detected while the app was in the background. Please verify this alert.',
      ),
      receipt: receipt,
      submissionError: result['submissionError'] as String?,
    );
  }

  Future<void> clearDetection() async {
    if (isSupported) await _channel.invokeMethod<void>('clearDetection');
  }

  Future<void> cancelPendingDetection() async {
    if (isSupported) {
      await _channel.invokeMethod<void>('cancelPendingDetection');
    }
  }

  Future<void> stop() async {
    if (isSupported) await _channel.invokeMethod<void>('stop');
  }

  Future<void> clearSubmissionConfig() async {
    if (isSupported) {
      await _channel.invokeMethod<void>('clearSubmissionConfig');
    }
  }
}

class BackgroundDetection {
  const BackgroundDetection({
    required this.event,
    this.receipt,
    this.submissionError,
  });

  final DetectionEvent event;
  final IncidentReceipt? receipt;
  final String? submissionError;
}
