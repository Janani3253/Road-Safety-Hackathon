import 'dart:async';

import 'package:sensors_plus/sensors_plus.dart';

import '../models/detection_event.dart';
import 'detection_engine.dart';

abstract interface class MotionSensorSource {
  Stream<SensorVector> accelerationEvents(Duration samplingPeriod);
  Stream<SensorVector> rotationEvents(Duration samplingPeriod);
}

class PluginMotionSensorSource implements MotionSensorSource {
  @override
  Stream<SensorVector> accelerationEvents(Duration samplingPeriod) =>
      userAccelerometerEventStream(samplingPeriod: samplingPeriod).map(
        (event) => SensorVector(event.x, event.y, event.z),
      );

  @override
  Stream<SensorVector> rotationEvents(Duration samplingPeriod) =>
      gyroscopeEventStream(samplingPeriod: samplingPeriod).map(
        (event) => SensorVector(event.x, event.y, event.z),
      );
}

class SensorUnavailableException implements Exception {
  const SensorUnavailableException(this.message);

  final String message;

  @override
  String toString() => message;
}

class SensorMonitoringService {
  SensorMonitoringService({
    required MotionSensorSource source,
    AccidentDetectionEngine? engine,
    this.sensorStartupTimeout = const Duration(seconds: 4),
    this.staleGyroscopeAfter = const Duration(seconds: 1),
  })  : _source = source,
        _engine = engine ?? AccidentDetectionEngine();

  final MotionSensorSource _source;
  final AccidentDetectionEngine _engine;
  final Duration sensorStartupTimeout;
  final Duration staleGyroscopeAfter;

  StreamSubscription<SensorVector>? _accelerationSubscription;
  StreamSubscription<SensorVector>? _rotationSubscription;
  Completer<void>? _accelerationReady;
  Completer<void>? _rotationReady;
  SensorVector? _latestRotation;
  DateTime? _rotationTimestamp;
  bool _running = false;
  bool _disposed = false;

  bool get isRunning => _running;

  Future<void> start({
    required void Function(DetectionEvent) onDetection,
    required void Function(Object) onError,
  }) async {
    if (_disposed) {
      throw const SensorUnavailableException(
        'The sensor monitoring service has been disposed.',
      );
    }
    if (_running) return;
    _running = true;
    _accelerationReady = Completer<void>();
    _rotationReady = Completer<void>();

    _accelerationSubscription =
        _source.accelerationEvents(_engine.config.samplingPeriod).listen(
      (sample) {
        if (!_running) return;
        if (!(_accelerationReady?.isCompleted ?? true)) {
          _accelerationReady!.complete();
        }
        final now = DateTime.now();
        final rotation = _rotationTimestamp != null &&
                now.difference(_rotationTimestamp!) <= staleGyroscopeAfter
            ? _latestRotation!
            : const SensorVector(0, 0, 0);
        final event = _engine.addReading(
          MotionReading(
            timestamp: now,
            acceleration: sample,
            rotation: rotation,
          ),
        );
        if (event != null) onDetection(event);
      },
      onError: (Object error, StackTrace stackTrace) {
        unawaited(_fail(error, onError));
      },
      onDone: () => unawaited(
        _fail(
          const SensorUnavailableException(
            'The accelerometer stream stopped.',
          ),
          onError,
        ),
      ),
    );

    _rotationSubscription =
        _source.rotationEvents(_engine.config.samplingPeriod).listen(
      (sample) {
        if (!_running) return;
        _latestRotation = sample;
        _rotationTimestamp = DateTime.now();
        if (!(_rotationReady?.isCompleted ?? true)) {
          _rotationReady!.complete();
        }
      },
      onError: (Object error, StackTrace stackTrace) {
        unawaited(_fail(error, onError));
      },
      onDone: () => unawaited(
        _fail(
          const SensorUnavailableException(
            'The gyroscope stream stopped.',
          ),
          onError,
        ),
      ),
    );

    try {
      await Future.wait([
        _accelerationReady!.future,
        _rotationReady!.future,
      ]).timeout(sensorStartupTimeout);
    } on TimeoutException {
      await stop();
      throw const SensorUnavailableException(
        'The device accelerometer or gyroscope did not provide readings.',
      );
    } catch (_) {
      await stop();
      rethrow;
    } finally {
      _accelerationReady = null;
      _rotationReady = null;
    }
  }

  Future<void> _fail(Object error, void Function(Object) onError) async {
    if (!_running) return;
    if (!(_accelerationReady?.isCompleted ?? true)) {
      _accelerationReady!.completeError(error);
    }
    if (!(_rotationReady?.isCompleted ?? true)) {
      _rotationReady!.completeError(error);
    }
    _running = false;
    _engine.resetAfterAlert(DateTime.now());
    await _cancelSubscriptions();
    onError(error);
  }

  Future<void> stop() async {
    _running = false;
    _engine.resetAfterAlert(DateTime.now());
    _latestRotation = null;
    _rotationTimestamp = null;
    await _cancelSubscriptions();
  }

  Future<void> _cancelSubscriptions() async {
    final accelerationSubscription = _accelerationSubscription;
    final rotationSubscription = _rotationSubscription;
    _accelerationSubscription = null;
    _rotationSubscription = null;
    await Future.wait([
      if (accelerationSubscription != null) accelerationSubscription.cancel(),
      if (rotationSubscription != null) rotationSubscription.cancel(),
    ]);
  }

  Future<void> dispose() async {
    _disposed = true;
    await stop();
  }
}
