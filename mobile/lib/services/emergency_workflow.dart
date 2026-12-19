import 'dart:async';

import 'package:flutter/foundation.dart';

import '../models/detection_event.dart';
import '../models/detection_history_record.dart';
import '../models/incident_status_snapshot.dart';
import '../models/victim_assessment_input.dart';
import 'api_service.dart';
import 'detection_history_store.dart';
import 'incident_api.dart';
import 'incident_outbox_store.dart';
import 'location_service.dart';

class EmergencyWorkflow extends ChangeNotifier {
  EmergencyWorkflow({
    required this.event,
    required IncidentApi api,
    required LocationService locationService,
    required DetectionHistoryStore historyStore,
    required IncidentOutboxStore outboxStore,
    this.existingReceipt,
    this.cancelPendingDetection,
    this.backgroundSubmissionPending = false,
  })  : _api = api,
        _locationService = locationService,
        _historyStore = historyStore,
        _outboxStore = outboxStore {
    if (existingReceipt != null) {
      incidentId = existingReceipt!.id;
      verificationExpiresAt = existingReceipt!.verificationExpiresAt;
      backendStatus = existingReceipt!.status;
      verificationStatus = existingReceipt!.verificationStatus;
    }
  }

  final DetectionEvent event;
  final IncidentApi _api;
  final LocationService _locationService;
  final DetectionHistoryStore _historyStore;
  final IncidentOutboxStore _outboxStore;
  final IncidentReceipt? existingReceipt;
  final Future<void> Function()? cancelPendingDetection;
  final bool backgroundSubmissionPending;

  LocationFix? location;
  int? incidentId;
  DateTime? verificationExpiresAt;
  DateTime? lastSyncedAt;
  String? backendStatus;
  String? verificationStatus;
  DateTime? autoEscalatedAt;
  List<HospitalRequestStatus> hospitalRequests = const [];
  int? selectedHospitalId;
  int? ambulanceId;
  String? ambulanceStatus;
  double? incidentLatitude;
  double? incidentLongitude;
  List<SmsDeliveryStatus> smsDeliveries = const [];
  String? smsDeliveryError;
  String? coordinationSyncError;
  String? submissionError;
  String? actionError;
  String? syncError;
  DetectionRecordStatus status = DetectionRecordStatus.detected;
  bool isSubmitting = false;
  bool isConfirming = false;
  bool isSyncing = false;
  bool requiresSignIn = false;
  bool _createRequestAttempted = false;
  bool _helpRequestInProgress = false;
  bool _disposed = false;
  Timer? _verificationExpiryTimer;
  Timer? _statusSyncTimer;
  Future<void>? _preparation;
  Future<void>? _statusRefreshFuture;
  int _statusRevision = 0;

  bool get canReconcileCancellation =>
      status == DetectionRecordStatus.cancelled &&
      incidentId == null &&
      _createRequestAttempted;

  void start() {
    _preparation ??= _startAndPrepare();
  }

  Future<void> get reportPreparation => _preparation ?? Future<void>.value();

  Future<void> _startAndPrepare() async {
    await _saveStatus(DetectionRecordStatus.detected);
    final receipt = existingReceipt;
    if (receipt != null) {
      await _saveStatus(_localStatusFor(receipt.verificationStatus));
      _startStatusPolling();
      _scheduleVerificationExpiry();
      await refreshServerStatus();
      return;
    }
    await _createPendingReport();
  }

  Future<void> _createPendingReport() async {
    isSubmitting = true;
    submissionError = null;
    notifyListeners();
    try {
      final reporterScopeId = _requireReporterScopeId();
      var pending = await _outboxStore.read(
        event.id,
        reporterScopeId: reporterScopeId,
      );
      if (pending == null) {
        pending = PendingIncidentReport(
          event: event,
          reporterScopeId: reporterScopeId,
          requestAttempted: backgroundSubmissionPending,
        );
        await _outboxStore.save(pending);
      }
      _createRequestAttempted = pending.requestAttempted;

      location = pending.location;
      if (location == null) {
        location = await _locationService.requestCurrentFix();
        pending = pending.copyWith(location: location);
        await _outboxStore.save(pending);
      }

      if (status == DetectionRecordStatus.cancelled &&
          !pending.cancelRequested &&
          !_createRequestAttempted) {
        await _outboxStore.remove(
          event.id,
          reporterScopeId: reporterScopeId,
        );
        return;
      }

      pending = pending.copyWith(requestAttempted: true);
      await _outboxStore.save(pending);
      _createRequestAttempted = true;
      final receipt = await _api.createSensorIncident(
        event,
        location!,
        clientRequestId: pending.clientRequestId,
      );
      incidentId = receipt.id;
      backendStatus = receipt.status;
      verificationStatus = receipt.verificationStatus;
      lastSyncedAt = DateTime.now();
      verificationExpiresAt = receipt.verificationExpiresAt;

      if (pending.cancelRequested ||
          status == DetectionRecordStatus.cancelled) {
        await _saveStatus(DetectionRecordStatus.cancelled);
        await _cancelCreatedIncident(pending);
        return;
      }

      await _saveStatus(_localStatusFor(receipt.verificationStatus));
      try {
        await _outboxStore.remove(
          event.id,
          reporterScopeId: reporterScopeId,
        );
      } on Exception catch (error) {
        actionError =
            'Incident #$incidentId reached the server, but its secure queued '
            'copy could not be cleared. ${error.toString()}';
      }
      _startStatusPolling();
      _scheduleVerificationExpiry();
    } on Exception catch (error) {
      submissionError = _friendlyError(error, 'report');
      if (status != DetectionRecordStatus.cancelled) {
        await _saveStatus(DetectionRecordStatus.submissionFailed);
      } else {
        actionError =
            'Cancelled on this device. The server result is not confirmed; '
            'sync the cancellation when your connection is available.';
        notifyListeners();
      }
    } finally {
      isSubmitting = false;
      notifyListeners();
    }
  }

  Future<void> retrySubmission() async {
    final preparation = _preparation;
    if (preparation != null) await preparation;
    if (incidentId != null) {
      await refreshServerStatus();
      return;
    }
    final pending = await _outboxStore.read(
      event.id,
      reporterScopeId: _requireReporterScopeId(),
    );
    if (status == DetectionRecordStatus.cancelled &&
        pending?.cancelRequested != true) {
      throw StateError(
          'This alert was cancelled and has no pending server report.');
    }
    _preparation = _createPendingReport();
    await _preparation;
    if (incidentId == null ||
        (status == DetectionRecordStatus.cancelled &&
            verificationStatus != 'cancelled')) {
      throw StateError(
          submissionError ?? actionError ?? 'Report is not synchronized.');
    }
  }

  Future<void> cancel() async {
    if (status == DetectionRecordStatus.confirmed ||
        status == DetectionRecordStatus.expired ||
        verificationStatus == 'cancelled') {
      return;
    }
    final preparation = _preparation;
    if (incidentId == null && preparation != null) {
      await preparation;
    }
    actionError = null;
    if (incidentId == null) {
      await cancelPendingDetection?.call();
      final reporterScopeId = _requireReporterScopeId();
      final pending = await _outboxStore.read(
        event.id,
        reporterScopeId: reporterScopeId,
      );
      if (pending?.requestAttempted != true) {
        await _outboxStore.remove(
          event.id,
          reporterScopeId: reporterScopeId,
        );
        await _saveStatus(DetectionRecordStatus.cancelled);
        return;
      }
      if (pending != null) {
        await _outboxStore.save(pending.copyWith(cancelRequested: true));
      }
      await _saveStatus(DetectionRecordStatus.cancelled);
      if (pending?.requestAttempted == true) {
        _preparation = _createPendingReport();
        await _preparation;
        if (verificationStatus == 'cancelled') return;
      }
      actionError =
          'Cancelled on this device. The server result is not confirmed; '
          'sync the cancellation when your connection is available.';
      notifyListeners();
      return;
    }

    try {
      final snapshot = await _api.cancelIncident(incidentId!);
      _applySnapshot(snapshot);
      if (snapshot.verificationStatus != 'cancelled') {
        throw StateError('The backend did not confirm cancellation.');
      }
      await _saveStatus(DetectionRecordStatus.cancelled);
    } on Exception catch (error) {
      actionError =
          'The server has not confirmed cancellation. The report may still be '
          'pending. ${_friendlyError(error, 'cancel')}';
      notifyListeners();
      rethrow;
    }
  }

  Future<void> _cancelCreatedIncident(PendingIncidentReport pending) async {
    try {
      final snapshot = await _api.cancelIncident(incidentId!);
      _applySnapshot(snapshot);
      if (snapshot.verificationStatus != 'cancelled') {
        throw StateError('The backend did not confirm cancellation.');
      }
      await _saveStatus(DetectionRecordStatus.cancelled);
      await _outboxStore.remove(
        event.id,
        reporterScopeId: pending.reporterScopeId,
      );
    } on Exception catch (error) {
      await _outboxStore.save(pending.copyWith(cancelRequested: true));
      actionError =
          'Cancelled on this device, but the server has not confirmed it. '
          '${_friendlyError(error, 'cancel')}';
      notifyListeners();
    }
  }

  Future<void> requestHelp() async {
    if (_helpRequestInProgress) return;
    if (status == DetectionRecordStatus.cancelled) {
      throw StateError('This alert was cancelled.');
    }
    if (status == DetectionRecordStatus.expired ||
        verificationStatus == 'expired') {
      throw StateError('This report has passed its verification deadline.');
    }
    if (status == DetectionRecordStatus.confirmed ||
        verificationStatus == 'confirmed') {
      return;
    }
    _helpRequestInProgress = true;
    isConfirming = true;
    actionError = null;
    _statusRevision++;
    notifyListeners();
    try {
      if (incidentId == null) await retrySubmission();
      if (incidentId == null) {
        throw StateError(
            submissionError ?? 'The pending report could not be submitted.');
      }

      if (status == DetectionRecordStatus.confirmed ||
          verificationStatus == 'confirmed') {
        await _refreshAfterConfirmation();
        return;
      }

      final snapshot = await _api.confirmIncident(incidentId!);
      _applySnapshot(snapshot);
      if (snapshot.verificationStatus != 'confirmed') {
        throw StateError('The backend did not confirm this emergency request.');
      }
      await _saveStatus(DetectionRecordStatus.confirmed);
      _verificationExpiryTimer?.cancel();
      await _refreshAfterConfirmation();
    } on Exception catch (error) {
      actionError = _friendlyError(error, 'confirm');
      await _refreshAfterConfirmation();
      if (verificationStatus == 'confirmed') {
        actionError = null;
      } else {
        if (syncError != null) {
          actionError = '$actionError Status refresh also failed: $syncError';
        }
        notifyListeners();
        rethrow;
      }
      notifyListeners();
    } finally {
      isConfirming = false;
      _helpRequestInProgress = false;
      notifyListeners();
    }
  }

  Future<void> createVictimAssessment(VictimAssessmentInput assessment) async {
    final id = incidentId;
    if (id == null || verificationStatus != 'confirmed') {
      throw StateError('Confirm the incident before recording an assessment.');
    }
    await _api.createVictimAssessment(id, assessment);
    await refreshServerStatus();
  }

  Future<void> markUnanswered() async {
    if (status == DetectionRecordStatus.detected ||
        status == DetectionRecordStatus.pending ||
        status == DetectionRecordStatus.submissionFailed) {
      await _saveStatus(DetectionRecordStatus.unanswered);
      _scheduleVerificationExpiry();
      notifyListeners();
    }
  }

  Future<void> refreshServerStatus() {
    final id = incidentId;
    if (_disposed || id == null) return Future<void>.value();
    final inFlight = _statusRefreshFuture;
    if (inFlight != null) return inFlight;

    final revision = _statusRevision;
    late final Future<void> refresh;
    refresh = _performServerStatusRefresh(id, revision).whenComplete(() {
      if (identical(_statusRefreshFuture, refresh)) {
        _statusRefreshFuture = null;
      }
    });
    _statusRefreshFuture = refresh;
    return refresh;
  }

  Future<void> _performServerStatusRefresh(int id, int revision) async {
    isSyncing = true;
    notifyListeners();
    try {
      final snapshot = await _api.getIncidentStatus(id);
      if (_disposed || revision != _statusRevision) return;
      _applySnapshot(snapshot);
      syncError = null;
      lastSyncedAt = DateTime.now();
      await _saveStatus(_localStatusFor(snapshot.verificationStatus));
    } on Exception catch (error) {
      if (!_disposed && revision == _statusRevision) {
        syncError = _friendlyError(error, 'status');
      }
    } finally {
      isSyncing = false;
      notifyListeners();
    }
  }

  Future<void> _refreshAfterConfirmation() async {
    final previousRefresh = _statusRefreshFuture;
    if (previousRefresh != null) await previousRefresh;
    await refreshServerStatus();
  }

  void resumeStatusPolling() {
    if (incidentId == null || _disposed) return;
    _statusSyncTimer?.cancel();
    unawaited(refreshServerStatus());
    _statusSyncTimer = Timer.periodic(
      const Duration(seconds: 10),
      (_) => unawaited(refreshServerStatus()),
    );
  }

  void pauseStatusPolling() {
    _statusSyncTimer?.cancel();
    _statusSyncTimer = null;
  }

  Future<void> checkVerificationExpiry() async {
    final deadline = verificationExpiresAt;
    if (_disposed ||
        incidentId == null ||
        deadline == null ||
        (status != DetectionRecordStatus.pending &&
            status != DetectionRecordStatus.unanswered)) {
      return;
    }
    final remaining = deadline.toUtc().difference(DateTime.now().toUtc());
    if (remaining > Duration.zero) {
      _scheduleVerificationExpiry();
      return;
    }
    _verificationExpiryTimer?.cancel();
    await refreshServerStatus();
    if (verificationStatus == 'pending' && !_disposed) {
      actionError =
          'Waiting for the server to confirm the response deadline. This device '
          'will not cancel or confirm the incident by itself.';
      notifyListeners();
      _verificationExpiryTimer = Timer(
        const Duration(seconds: 3),
        () => unawaited(checkVerificationExpiry()),
      );
    }
  }

  void _scheduleVerificationExpiry() {
    final deadline = verificationExpiresAt;
    if (_disposed ||
        incidentId == null ||
        deadline == null ||
        (status != DetectionRecordStatus.pending &&
            status != DetectionRecordStatus.unanswered)) {
      return;
    }
    _verificationExpiryTimer?.cancel();
    final remaining = deadline.toUtc().difference(DateTime.now().toUtc());
    if (remaining <= Duration.zero) {
      unawaited(checkVerificationExpiry());
    } else {
      _verificationExpiryTimer = Timer(
        remaining,
        () => unawaited(checkVerificationExpiry()),
      );
    }
  }

  void _applySnapshot(IncidentStatusSnapshot snapshot) {
    incidentId = snapshot.id;
    backendStatus = snapshot.status;
    verificationStatus = snapshot.verificationStatus;
    autoEscalatedAt = snapshot.autoEscalatedAt;
    hospitalRequests = snapshot.hospitalRequests;
    selectedHospitalId = snapshot.selectedHospitalId;
    ambulanceId = snapshot.ambulanceId;
    ambulanceStatus = snapshot.ambulanceStatus;
    incidentLatitude = snapshot.incidentLatitude;
    incidentLongitude = snapshot.incidentLongitude;
    smsDeliveries = snapshot.smsDeliveries;
    smsDeliveryError = snapshot.smsDeliveryError;
    coordinationSyncError = snapshot.coordinationError;
    lastSyncedAt = DateTime.now();
  }

  DetectionRecordStatus _localStatusFor(String remoteVerificationStatus) =>
      remoteVerificationStatus == 'pending' &&
              status == DetectionRecordStatus.unanswered
          ? DetectionRecordStatus.unanswered
          : switch (remoteVerificationStatus) {
              'confirmed' => DetectionRecordStatus.confirmed,
              'cancelled' => DetectionRecordStatus.cancelled,
              'expired' => DetectionRecordStatus.expired,
              _ => DetectionRecordStatus.pending,
            };

  String _requireReporterScopeId() {
    final reporterScopeId = _api.reporterScopeId;
    if (reporterScopeId == null) {
      requiresSignIn = true;
      throw StateError(
          'A valid signed-in account is required to synchronize this report.');
    }
    return reporterScopeId;
  }

  String _friendlyError(Object error, String operation) {
    if (error is ApiException && error.statusCode == 401) {
      requiresSignIn = true;
      return 'Your sign-in has expired. This incident is saved on this device; '
          'sign in again before retrying.';
    }
    if (error is ApiException && error.statusCode == 403) {
      return 'Your account is not permitted to $operation this incident. '
          'The saved report has not been changed.';
    }
    if (error is ApiException) {
      final detail = error.detail;
      final detailText = detail == null ? '' : ' Server detail: $detail';
      if (error.statusCode >= 500) {
        return 'The server could not complete $operation '
            '(HTTP ${error.statusCode}). Check the incident status before '
            'retrying.$detailText';
      }
      return 'The server rejected $operation (HTTP ${error.statusCode}). '
          'Check the incident status before retrying.$detailText';
    }
    if (error is TimeoutException) {
      return 'The request timed out. Your incident details are saved securely; '
          'the server may still have processed it. Check the incident status '
          'before retrying.';
    }
    return 'Could not $operation the incident right now. Your local details '
        'are preserved. ${error.toString()}';
  }

  Future<void> _saveStatus(DetectionRecordStatus nextStatus) async {
    status = nextStatus;
    await _historyStore.save(
      DetectionHistoryRecord(
        id: event.id,
        detectedAt: event.detectedAt,
        confidence: event.confidence,
        summary: event.summary,
        status: nextStatus,
        incidentId: incidentId,
        backendStatus: backendStatus,
        verificationStatus: verificationStatus,
        autoEscalatedAt: autoEscalatedAt,
        lastSyncedAt: lastSyncedAt,
      ),
    );
  }

  void _startStatusPolling() {
    if (_disposed || incidentId == null) return;
    _statusSyncTimer?.cancel();
    _statusSyncTimer = Timer.periodic(
      const Duration(seconds: 10),
      (_) => unawaited(refreshServerStatus()),
    );
  }

  @override
  void dispose() {
    _disposed = true;
    _verificationExpiryTimer?.cancel();
    pauseStatusPolling();
    super.dispose();
  }
}
