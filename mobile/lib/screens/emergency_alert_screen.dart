import 'dart:async';

import 'package:flutter/material.dart';

import '../core/config.dart';
import '../core/theme.dart';
import '../models/detection_history_record.dart';
import '../services/emergency_workflow.dart';
import '../widgets/incident_status_card.dart';
import 'auth_screen.dart';
import 'victim_assessment_screen.dart';

class EmergencyAlertScreen extends StatefulWidget {
  const EmergencyAlertScreen({
    required this.workflow,
    this.countdownDuration,
    this.clock,
    super.key,
  });

  final EmergencyWorkflow workflow;
  final Duration? countdownDuration;
  final DateTime Function()? clock;

  @override
  State<EmergencyAlertScreen> createState() => _EmergencyAlertScreenState();
}

class _EmergencyAlertScreenState extends State<EmergencyAlertScreen>
    with WidgetsBindingObserver {
  Timer? _countdownTimer;
  int _remainingSeconds = 0;
  bool _countdownExpired = false;
  bool _countdownReady = false;
  bool _actionInProgress = false;
  String? _actionError;
  DateTime? _pausedAt;
  DateTime get _now => widget.clock?.call() ?? DateTime.now();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _remainingSeconds = (widget.countdownDuration?.inSeconds ??
            AppConfig.emergencyCountdownSeconds)
        .clamp(0, 3600)
        .toInt();
    widget.workflow.start();
    unawaited(_prepareCountdown());
  }

  Future<void> _prepareCountdown() async {
    await widget.workflow.reportPreparation;
    if (!mounted) return;
    final workflow = widget.workflow;
    if (workflow.incidentId != null &&
        workflow.verificationStatus == 'pending' &&
        widget.countdownDuration == null) {
      final deadline = workflow.verificationExpiresAt;
      if (deadline != null) {
        _remainingSeconds = deadline.toUtc().difference(_now.toUtc()).inSeconds
            .clamp(0, 3600)
            .toInt();
      }
    }
    _countdownReady = workflow.incidentId != null &&
        workflow.verificationStatus == 'pending';
    if (_countdownReady) _resumeCountdown();
    setState(() {});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      if (_countdownReady) _resumeCountdown();
      widget.workflow.resumeStatusPolling();
      unawaited(widget.workflow.refreshServerStatus());
    } else {
      _countdownTimer?.cancel();
      _countdownTimer = null;
      _pausedAt = _now;
      widget.workflow.pauseStatusPolling();
    }
  }

  void _tick() {
    if (!mounted || _countdownExpired) return;
    if (_remainingSeconds <= 1) {
      _expireCountdown();
      return;
    }
    setState(() => _remainingSeconds--);
    _countdownTimer ??= Timer.periodic(
      const Duration(seconds: 1),
      (_) => _tick(),
    );
  }

  void _resumeCountdown() {
    if (_pausedAt != null) {
      final elapsed = _now.difference(_pausedAt!).inSeconds;
      _pausedAt = null;
      if (elapsed > 0) {
        _remainingSeconds =
            (_remainingSeconds - elapsed).clamp(0, 3600).toInt();
      }
    }
    if (_remainingSeconds == 0) {
      _expireCountdown();
    } else {
      _countdownTimer ??= Timer.periodic(
        const Duration(seconds: 1),
        (_) => _tick(),
      );
    }
  }

  void _expireCountdown() {
    if (_countdownExpired) return;
    _countdownTimer?.cancel();
    _countdownTimer = null;
    setState(() {
      _remainingSeconds = 0;
      _countdownExpired = true;
    });
    unawaited(widget.workflow.markUnanswered());
  }

  Future<void> _cancelAlert() async {
    setState(() {
      _actionInProgress = true;
      _actionError = null;
    });
    try {
      await widget.workflow.cancel();
    } on Exception catch (error) {
      _actionError = widget.workflow.actionError ?? error.toString();
    }
    if (!mounted) return;
    setState(() {
      _actionInProgress = false;
      _actionError = widget.workflow.actionError;
    });
  }

  Future<void> _retryReport() async {
    setState(() {
      _actionInProgress = true;
      _actionError = null;
    });
    try {
      await widget.workflow.retrySubmission();
    } on Exception catch (error) {
      _actionError = widget.workflow.submissionError ??
          widget.workflow.actionError ??
          error.toString();
    }
    if (!mounted) return;
    setState(() => _actionInProgress = false);
  }

  Future<void> _openAssessment() async {
    final id = widget.workflow.incidentId;
    if (id == null) return;
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute<bool>(
        builder: (_) => VictimAssessmentScreen(
          incidentId: id,
          onSubmit: widget.workflow.createVictimAssessment,
        ),
      ),
    );
    if (saved == true && mounted) {
      await widget.workflow.refreshServerStatus();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Assessment saved to the incident.')),
      );
    }
  }

  Future<void> _requestHelp() async {
    if (_actionInProgress) return;
    setState(() {
      _actionInProgress = true;
      _actionError = null;
    });
    String? feedback;
    try {
      await widget.workflow.requestHelp();
      if (widget.workflow.verificationStatus == 'confirmed') {
        feedback = _confirmationFeedback();
      }
    } on Exception catch (error) {
      _actionError = widget.workflow.actionError ?? error.toString();
      feedback = _actionError;
    }
    if (!mounted) return;
    setState(() => _actionInProgress = false);
    if (feedback != null) {
      final messenger = ScaffoldMessenger.of(context);
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(
            content: Text(feedback),
            behavior: SnackBarBehavior.floating,
            duration: const Duration(seconds: 6),
          ),
        );
    }
  }

  String _confirmationFeedback() {
    final workflow = widget.workflow;
    if (workflow.coordinationSyncError != null) {
      return 'Help request confirmed. Hospital coordination could not be '
          'refreshed: ${workflow.coordinationSyncError}';
    }
    if (workflow.syncError != null) {
      return 'Help request confirmed, but the latest incident status could '
          'not be refreshed: ${workflow.syncError}';
    }
    final requestCount = workflow.hospitalRequests.length;
    if (requestCount == 0) {
      return 'Help request confirmed. No eligible verified hospital request '
          'is currently available; dispatcher follow-up may be needed.';
    }
    return 'Help request confirmed. $requestCount hospital coordination '
        'request${requestCount == 1 ? '' : 's'} created.';
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _countdownTimer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: false,
      child: Scaffold(
        appBar: AppBar(
          automaticallyImplyLeading: false,
          title: const Text('Emergency verification'),
        ),
        body: SafeArea(
          child: AnimatedBuilder(
            animation: widget.workflow,
            builder: (context, _) {
              final workflow = widget.workflow;
              final resolved =
                  workflow.status == DetectionRecordStatus.cancelled ||
                      workflow.status == DetectionRecordStatus.confirmed ||
                      workflow.status == DetectionRecordStatus.expired;
              return ListView(
                padding: const EdgeInsets.fromLTRB(22, 18, 22, 24),
                children: [
                  Container(
                    padding: const EdgeInsets.all(21),
                    decoration: BoxDecoration(
                      color: RescueColors.warningBackground,
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(color: const Color(0xFFFCD34D)),
                    ),
                    child: Column(
                      children: [
                        const Icon(
                          Icons.warning_amber_rounded,
                          size: 46,
                          color: RescueColors.amber,
                        ),
                        const SizedBox(height: 12),
                        Text(
                          'Possible accident detected',
                          textAlign: TextAlign.center,
                          style: theme.textTheme.headlineSmall?.copyWith(
                            color: RescueColors.text,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 8),
                        const Text(
                          'This is a rule-based prototype alert, not proof that '
                          'an accident occurred.',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: RescueColors.secondaryText,
                            fontSize: 12,
                            height: 1.5,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 18),
                  _DetailRow(
                    label: 'Detected',
                    value:
                        widget.workflow.event.detectedAt.toLocal().toString(),
                    icon: Icons.schedule_rounded,
                  ),
                  _DetailRow(
                    label: 'GPS location',
                    value: workflow.location == null
                        ? 'Waiting for permission and a location fix'
                        : '${workflow.location!.latitude.toStringAsFixed(5)}, '
                            '${workflow.location!.longitude.toStringAsFixed(5)} '
                            '(±${workflow.location!.accuracyMeters.toStringAsFixed(0)} m)',
                    icon: Icons.location_on_outlined,
                  ),
                  _DetailRow(
                    label: 'Sensor summary',
                    value: widget.workflow.event.summary,
                    icon: Icons.sensors_rounded,
                  ),
                  _DetailRow(
                    label: 'Prototype confidence',
                    value:
                        '${(widget.workflow.event.confidence * 100).round()}%',
                    icon: Icons.analytics_outlined,
                  ),
                  if (workflow.incidentId != null) ...[
                    const SizedBox(height: 10),
                    IncidentStatusCard(
                      incidentId: workflow.incidentId!,
                      status: workflow.backendStatus,
                      verificationStatus: workflow.verificationStatus,
                      autoEscalatedAt: workflow.autoEscalatedAt,
                      lastSyncedAt: workflow.lastSyncedAt,
                      syncError: workflow.syncError,
                      coordinationSyncError: workflow.coordinationSyncError,
                      hospitalRequests: workflow.hospitalRequests,
                      incidentLatitude: workflow.incidentLatitude,
                      incidentLongitude: workflow.incidentLongitude,
                      smsDeliveries: workflow.smsDeliveries,
                      smsDeliveryError: workflow.smsDeliveryError,
                      selectedHospitalId: workflow.selectedHospitalId,
                      ambulanceId: workflow.ambulanceId,
                      ambulanceStatus: workflow.ambulanceStatus,
                      isSyncing: workflow.isSyncing,
                      onRefresh: workflow.refreshServerStatus,
                    ),
                  ],
                  if (workflow.isSubmitting) ...[
                    const SizedBox(height: 10),
                    const LinearProgressIndicator(),
                    const SizedBox(height: 8),
                    const Text(
                      'Preparing a pending report. It will not be confirmed '
                      'unless you request help.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: RescueColors.secondaryText,
                        fontSize: 11,
                      ),
                    ),
                  ],
                  if (workflow.isConfirming) ...[
                    const SizedBox(height: 10),
                    const LinearProgressIndicator(),
                    const SizedBox(height: 8),
                    const Text(
                      'Sending your help request and refreshing coordination status…',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        color: RescueColors.secondaryText,
                        fontSize: 11,
                      ),
                    ),
                  ],
                  if (workflow.submissionError != null)
                    _MessageCard(
                      message: 'The server has not confirmed this report: '
                          '${workflow.submissionError}',
                      color: RescueColors.red,
                    ),
                  if (workflow.incidentId == null &&
                      workflow.submissionError != null &&
                      workflow.status != DetectionRecordStatus.cancelled)
                    OutlinedButton.icon(
                      onPressed: _actionInProgress ? null : _retryReport,
                      icon: const Icon(Icons.sync_rounded),
                      label: const Text('Retry report safely'),
                    ),
                  if (workflow.canReconcileCancellation)
                    OutlinedButton.icon(
                      onPressed: _actionInProgress ? null : _retryReport,
                      icon: const Icon(Icons.sync_rounded),
                      label: const Text('Sync cancellation with server'),
                    ),
                  if ((_actionError ?? workflow.actionError) != null)
                    _MessageCard(
                      message: _actionError ?? workflow.actionError!,
                      color: RescueColors.red,
                    ),
                  if (_countdownExpired &&
                      workflow.status != DetectionRecordStatus.confirmed &&
                      workflow.status != DetectionRecordStatus.cancelled)
                    const _MessageCard(
                      message: 'No response recorded. Silence is not '
                          'confirmed on this device. The backend will escalate '
                          'at its own deadline if the server report is still pending.',
                      color: RescueColors.amber,
                    ),
                  if (workflow.status == DetectionRecordStatus.cancelled)
                    _MessageCard(
                      message: workflow.verificationStatus == 'cancelled'
                          ? 'Alert cancelled by the server. No accident was confirmed.'
                          : 'Cancelled on this device. The server has not confirmed '
                              'the cancellation yet.',
                      color: workflow.verificationStatus == 'cancelled'
                          ? RescueColors.safeText
                          : RescueColors.amber,
                    ),
                  if (workflow.status == DetectionRecordStatus.confirmed)
                    _MessageCard(
                      message: workflow.autoEscalatedAt != null
                          ? 'The server automatically escalated this report '
                              'after no response. This is not a human assessment; '
                              'no emergency call was placed.'
                          : 'Emergency request confirmed with the backend. '
                              'No emergency call was placed.',
                      color: RescueColors.red,
                    ),
                  if (workflow.status == DetectionRecordStatus.confirmed &&
                      workflow.coordinationSyncError != null)
                    _MessageCard(
                      message: 'Incident confirmed, but hospital coordination '
                          'could not be refreshed: '
                          '${workflow.coordinationSyncError}',
                      color: RescueColors.amber,
                    )
                  else if (workflow.status == DetectionRecordStatus.confirmed &&
                      workflow.hospitalRequests.isEmpty)
                    const _MessageCard(
                      message: 'No eligible verified hospital request is '
                          'currently available. Dispatcher follow-up may be needed.',
                      color: RescueColors.amber,
                    )
                  else if (workflow.status == DetectionRecordStatus.confirmed)
                    _MessageCard(
                      message: '${workflow.hospitalRequests.length} hospital '
                          'coordination request(s) created. Review their status below.',
                      color: RescueColors.safeText,
                    ),
                  if (workflow.status == DetectionRecordStatus.expired)
                    const _MessageCard(
                      message: 'The backend verification window expired. '
                          'The report was not confirmed.',
                      color: RescueColors.amber,
                    ),
                  const SizedBox(height: 20),
                  if (!_countdownExpired && !resolved)
                    Container(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      decoration: BoxDecoration(
                        color: RescueColors.warningBackground,
                        border: Border.all(color: const Color(0xFFFCD34D)),
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: Column(
                        children: [
                          const Text(
                            'Need help?',
                            style: TextStyle(
                              color: RescueColors.safeText,
                              fontSize: 12,
                            ),
                          ),
                          const SizedBox(height: 3),
                          Text(
                            _countdownReady ? '$_remainingSeconds' : '—',
                            style: theme.textTheme.displayMedium?.copyWith(
                              color: RescueColors.amber,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          Text(
                            _countdownReady
                                ? 'seconds'
                                : 'waiting for the server report',
                            style: TextStyle(
                              color: RescueColors.safeText,
                              fontSize: 11,
                            ),
                          ),
                        ],
                      ),
                    ),
                  const SizedBox(height: 16),
                  SizedBox(
                    height: 58,
                    child: FilledButton.icon(
                      style: FilledButton.styleFrom(
                        backgroundColor: RescueColors.green,
                        foregroundColor: Colors.white,
                      ),
                      onPressed: _actionInProgress ||
                              resolved ||
                              workflow.status ==
                                  DetectionRecordStatus.confirmed ||
                              workflow.status == DetectionRecordStatus.expired
                          ? null
                          : _cancelAlert,
                      icon: const Icon(Icons.check_circle_outline_rounded),
                      label: const Text(
                        'I am Safe – Cancel Alert',
                        style: TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  SizedBox(
                    height: 58,
                    child: FilledButton.icon(
                      style: FilledButton.styleFrom(
                        backgroundColor: RescueColors.red,
                        foregroundColor: Colors.white,
                      ),
                      onPressed: _actionInProgress ||
                              workflow.isConfirming ||
                              workflow.status ==
                                  DetectionRecordStatus.cancelled ||
                              workflow.status ==
                                  DetectionRecordStatus.confirmed ||
                              workflow.verificationStatus == 'confirmed' ||
                              workflow.status == DetectionRecordStatus.expired
                          ? null
                          : _requestHelp,
                      icon: _actionInProgress || workflow.isConfirming
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: Colors.white,
                              ),
                            )
                          : const Icon(Icons.sos_rounded),
                      label: Text(
                        workflow.status == DetectionRecordStatus.confirmed ||
                                workflow.verificationStatus == 'confirmed'
                            ? 'Help request confirmed'
                            : _actionInProgress || workflow.isConfirming
                                ? 'Sending help request…'
                                : 'I Need Help',
                        style: const TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  if (workflow.incidentId != null &&
                      workflow.verificationStatus == 'confirmed') ...[
                    SizedBox(
                      height: 54,
                      child: OutlinedButton.icon(
                        onPressed: _openAssessment,
                        icon: const Icon(Icons.assignment_outlined),
                        label: const Text('Record victim assessment'),
                      ),
                    ),
                    const SizedBox(height: 10),
                  ],
                  TextButton(
                    onPressed:
                        resolved ? () => Navigator.of(context).pop() : null,
                    child: const Text('Return to response center'),
                  ),
                  if (workflow.requiresSignIn)
                    TextButton.icon(
                      onPressed: () => Navigator.of(context).pushAndRemoveUntil(
                        MaterialPageRoute<void>(
                          builder: (_) => const AuthScreen(),
                        ),
                        (_) => false,
                      ),
                      icon: const Icon(Icons.login_rounded),
                      label: const Text('Sign in again to synchronize'),
                    ),
                  const SizedBox(height: 8),
                  const Text(
                    'This app does not call emergency services or contact '
                    'hospitals. If you need immediate assistance, use your '
                    'local emergency service directly.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: RescueColors.secondaryText,
                      fontSize: 10,
                      height: 1.5,
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _DetailRow extends StatelessWidget {
  const _DetailRow({
    required this.label,
    required this.value,
    required this.icon,
  });

  final String label;
  final String value;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: 18, color: RescueColors.secondaryText),
            const SizedBox(width: 11),
            SizedBox(
              width: 92,
              child: Text(
                label,
                style: const TextStyle(
                  color: RescueColors.secondaryText,
                  fontSize: 11,
                ),
              ),
            ),
            Expanded(
              child: Text(
                value,
                style: const TextStyle(
                  color: RescueColors.text,
                  fontSize: 11,
                  height: 1.45,
                ),
              ),
            ),
          ],
        ),
      );
}

class _MessageCard extends StatelessWidget {
  const _MessageCard({required this.message, required this.color});

  final String message;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(top: 12),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: color == RescueColors.safeText
              ? RescueColors.safeBackground
              : color == RescueColors.red
                  ? RescueColors.dangerBackground
                  : RescueColors.warningBackground,
          borderRadius: BorderRadius.circular(9),
          border: Border.all(color: color.withValues(alpha: .3)),
        ),
        child: Text(
          message,
          style: TextStyle(color: color, fontSize: 11, height: 1.45),
        ),
      );
}
