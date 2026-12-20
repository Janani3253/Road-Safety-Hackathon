import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../models/hospital_monitoring.dart';
import '../services/auth_service.dart';
import '../services/hospital_monitoring_service.dart';
import '../widgets/pulse_mark.dart';
import 'registration_choice_screen.dart';

class HospitalMonitoringScreen extends StatefulWidget {
  const HospitalMonitoringScreen({
    required this.accessToken,
    this.monitoringService,
    super.key,
  });

  final String accessToken;
  final HospitalMonitoringService? monitoringService;

  @override
  State<HospitalMonitoringScreen> createState() =>
      _HospitalMonitoringScreenState();
}

class _HospitalMonitoringScreenState extends State<HospitalMonitoringScreen> {
  late final HospitalMonitoringService _service;
  late final bool _ownsService;
  final AuthService _authService = AuthService();

  HospitalMonitoringOverview? _overview;
  bool _loading = true;
  bool _busy = false;
  bool _wsConnected = false;
  bool _disposed = false;
  String? _error;
  String? _banner;

  Timer? _pollTimer;
  Timer? _reconnectTimer;
  WebSocket? _socket;
  StreamSubscription<dynamic>? _socketSub;

  @override
  void initState() {
    super.initState();
    _ownsService = widget.monitoringService == null;
    _service = widget.monitoringService ??
        HospitalMonitoringService(accessToken: widget.accessToken);
    _refresh();
    _startPolling();
    _connectSocket();
  }

  @override
  void dispose() {
    _disposed = true;
    _pollTimer?.cancel();
    _reconnectTimer?.cancel();
    _socketSub?.cancel();
    _socket?.close();
    if (_ownsService) _service.close();
    _authService.close();
    super.dispose();
  }

  void _startPolling() {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(
      Duration(seconds: _wsConnected ? 15 : 5),
      (_) => _refresh(),
    );
  }

  Future<void> _connectSocket() async {
    if (_disposed || widget.monitoringService != null) return;
    try {
      final ws = await _service.connectWebSocket();
      if (_disposed) {
        await ws.close();
        return;
      }
      _socket = ws;
      if (mounted) {
        setState(() => _wsConnected = true);
        _startPolling();
      }
      _socketSub = ws.listen(
        (_) => _refresh(),
        onDone: _handleSocketClosed,
        onError: (_) => _handleSocketClosed(),
        cancelOnError: true,
      );
    } on Object {
      _handleSocketClosed();
    }
  }

  void _handleSocketClosed() {
    if (_disposed) return;
    _socketSub?.cancel();
    _socketSub = null;
    _socket = null;
    if (mounted) {
      setState(() => _wsConnected = false);
      _startPolling();
    }
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(const Duration(seconds: 4), _connectSocket);
  }

  Future<void> _refresh() async {
    try {
      final overview = await _service.fetchOverview();
      if (!mounted) return;
      setState(() {
        _overview = overview;
        _loading = false;
        _error = null;
      });
    } on Exception catch (exc) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = exc.toString();
      });
    }
  }

  Future<void> _acceptIncident(SharedHospitalIncident incident) async {
    setState(() {
      _busy = true;
      _error = null;
      _banner = null;
    });
    try {
      await _service.acceptIncident(incident.id);
      if (!mounted) return;
      setState(
        () => _banner =
            'INC-${incident.id} accepted. Your hospital is now assigned.',
      );
      await _refresh();
    } on Exception catch (exc) {
      if (!mounted) return;
      setState(() => _error = exc.toString());
      await _refresh();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _updateStage(
    SharedHospitalIncident incident,
    String stage,
  ) async {
    setState(() {
      _busy = true;
      _error = null;
      _banner = null;
    });
    try {
      await _service.updateStage(incident.id, stage);
      if (!mounted) return;
      final label = hospitalResponseStageLabels[stage] ?? stage;
      setState(() => _banner = 'INC-${incident.id} updated to $label.');
      await _refresh();
    } on Exception catch (exc) {
      if (!mounted) return;
      setState(() => _error = exc.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _unableToRespond(SharedHospitalIncident incident) async {
    final controller = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Unable to respond — INC-${incident.id}'),
        content: TextField(
          controller: controller,
          maxLines: 3,
          decoration: const InputDecoration(
            labelText: 'Reason (required)',
            hintText: 'No ambulances currently available...',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Cancel'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: RescueColors.red),
            onPressed: () =>
                Navigator.of(context).pop(controller.text.trim()),
            child: const Text('Release incident'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (reason == null || reason.length < 3) return;
    setState(() {
      _busy = true;
      _error = null;
      _banner = null;
    });
    try {
      await _service.releaseIncident(incident.id, reason);
      if (!mounted) return;
      setState(
        () => _banner =
            'INC-${incident.id} released back to UNASSIGNED for other hospitals.',
      );
      await _refresh();
    } on Exception catch (exc) {
      if (!mounted) return;
      setState(() => _error = exc.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final overview = _overview;
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            const PulseMark(size: 28),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                overview?.hospitalName ?? 'Hospital Emergency Monitor',
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            onPressed: _refresh,
            icon: const Icon(Icons.refresh_rounded),
          ),
          IconButton(
            tooltip: 'Log out',
            onPressed: () async {
              await _authService.logout();
              if (!mounted) return;
              Navigator.of(context).pushAndRemoveUntil(
                MaterialPageRoute<void>(
                  builder: (_) => const RegistrationChoiceScreen(),
                ),
                (_) => false,
              );
            },
            icon: const Icon(Icons.logout_rounded),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _refresh,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Icon(
                  _wsConnected ? Icons.bolt_rounded : Icons.sync_rounded,
                  size: 16,
                  color: _wsConnected
                      ? RescueColors.safeText
                      : RescueColors.secondaryText,
                ),
                const SizedBox(width: 6),
                Text(
                  _wsConnected
                      ? 'Live WebSocket updates active'
                      : 'Auto-refreshing every 5 seconds',
                  style: const TextStyle(
                    fontSize: 12,
                    color: RescueColors.secondaryText,
                  ),
                ),
              ],
            ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: RescueColors.dangerBackground,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Text(
                  _error!,
                  style: const TextStyle(color: RescueColors.red),
                ),
              ),
            ],
            if (_banner != null) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFECFDF5),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: const Color(0xFFBBF7D0)),
                ),
                child: Text(
                  _banner!,
                  style: const TextStyle(color: RescueColors.safeText),
                ),
              ),
            ],
            const SizedBox(height: 14),
            if (overview != null) ...[
              _SummaryGrid(summary: overview.summary),
              const SizedBox(height: 18),
              const Text(
                'Live emergency incidents',
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w800,
                  color: RescueColors.text,
                ),
              ),
              const SizedBox(height: 10),
              if (overview.incidents.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 28),
                  child: Center(
                    child: Text('No active emergency incidents reported.'),
                  ),
                )
              else
                for (final incident in overview.incidents)
                  _IncidentCard(
                    incident: incident,
                    busy: _busy,
                    onAccept: () => _acceptIncident(incident),
                    onUpdateStage: (stage) => _updateStage(incident, stage),
                    onUnableToRespond: () => _unableToRespond(incident),
                  ),
            ] else if (_loading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 48),
                child: Center(child: CircularProgressIndicator()),
              ),
          ],
        ),
      ),
    );
  }
}

class _SummaryGrid extends StatelessWidget {
  const _SummaryGrid({required this.summary});

  final HospitalMonitoringSummary summary;

  @override
  Widget build(BuildContext context) {
    final cards = [
      ('Total', summary.totalIncidents, RescueColors.text),
      ('Unassigned', summary.unassignedIncidents, RescueColors.red),
      ('Assigned to us', summary.assignedToMe, RescueColors.safeText),
      ('Other hospitals', summary.assignedToOthers, RescueColors.secondaryText),
      ('Dispatched', summary.ambulancesDispatched, const Color(0xFF1D4ED8)),
      ('Resolved', summary.resolvedIncidents, RescueColors.safeText),
    ];
    return GridView.count(
      crossAxisCount: 3,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 8,
      crossAxisSpacing: 8,
      childAspectRatio: 1.25,
      children: [
        for (final (label, count, color) in cards)
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: RescueColors.white,
              border: Border.all(color: RescueColors.border),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  '$count',
                  style: TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    color: color,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  label,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    fontSize: 10,
                    color: RescueColors.secondaryText,
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _IncidentCard extends StatelessWidget {
  const _IncidentCard({
    required this.incident,
    required this.busy,
    required this.onAccept,
    required this.onUpdateStage,
    required this.onUnableToRespond,
  });

  final SharedHospitalIncident incident;
  final bool busy;
  final VoidCallback onAccept;
  final ValueChanged<String> onUpdateStage;
  final VoidCallback onUnableToRespond;

  @override
  Widget build(BuildContext context) {
    final isUnassigned = incident.assignmentStatus == 'unassigned';
    final isMine = incident.assignmentStatus == 'assigned_to_me';
    final badgeColor = isUnassigned
        ? RescueColors.red
        : isMine
            ? RescueColors.safeText
            : RescueColors.secondaryText;
    final stageLabel = incident.responseStage != null
        ? hospitalResponseStageLabels[incident.responseStage] ??
            incident.responseStage!
        : incident.status.replaceAll('_', ' ');
    final time = incident.reportedAt.toLocal();
    final timeText =
        '${time.year}-${time.month.toString().padLeft(2, '0')}-${time.day.toString().padLeft(2, '0')} '
        '${time.hour.toString().padLeft(2, '0')}:${time.minute.toString().padLeft(2, '0')}';

    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: RescueColors.white,
        border: Border.all(
          color: isMine ? RescueColors.safeText : RescueColors.border,
        ),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                'INC${incident.id.toString().padLeft(3, '0')}',
                style: const TextStyle(
                  fontWeight: FontWeight.w800,
                  fontSize: 14,
                  color: RescueColors.text,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  incident.displayAssignment,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 12,
                    color: badgeColor,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Location: ${incident.displayLocation}',
            style: const TextStyle(fontSize: 12, color: RescueColors.text),
          ),
          if (incident.latitude != null && incident.longitude != null)
            Text(
              'GPS: ${incident.latitude!.toStringAsFixed(5)}, ${incident.longitude!.toStringAsFixed(5)}'
              '${incident.distanceKm != null ? ' · ${incident.distanceKm!.toStringAsFixed(1)} km away' : ''}',
              style: const TextStyle(
                fontSize: 11,
                color: RescueColors.secondaryText,
              ),
            ),
          Text(
            'Time: $timeText · Status: $stageLabel',
            style: const TextStyle(
              fontSize: 11,
              color: RescueColors.secondaryText,
            ),
          ),
          if (isMine && incident.reporter != null) ...[
            const Divider(height: 18),
            Text(
              'Victim: ${incident.reporter!.fullName} (${incident.reporter!.phoneNumber ?? 'No phone'})',
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
            ),
            Text(
              'Emergency contact: ${incident.reporter!.emergencyContactName ?? 'Not provided'}'
              '${incident.reporter!.emergencyContactRelationship != null ? ' (${incident.reporter!.emergencyContactRelationship})' : ''}'
              ' · ${incident.reporter!.emergencyContactPhone ?? 'Not provided'}',
              style: const TextStyle(
                fontSize: 11,
                color: RescueColors.secondaryText,
              ),
            ),
          ],
          if (isUnassigned) ...[
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: RescueColors.safeText,
                ),
                onPressed: busy ? null : onAccept,
                icon: const Icon(Icons.local_hospital_rounded, size: 18),
                label: const Text('Accept Incident & Provide Ambulance'),
              ),
            ),
          ],
          if (isMine && !incident.isResolved) ...[
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              initialValue: incident.responseStage ?? 'accepted',
              decoration: const InputDecoration(
                labelText: 'Update emergency response status',
                isDense: true,
              ),
              items: [
                for (final entry in hospitalResponseStageLabels.entries)
                  DropdownMenuItem(
                    value: entry.key,
                    child: Text(entry.value, style: const TextStyle(fontSize: 12)),
                  ),
              ],
              onChanged: busy
                  ? null
                  : (value) {
                      if (value != null && value != incident.responseStage) {
                        onUpdateStage(value);
                      }
                    },
            ),
            const SizedBox(height: 6),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                onPressed: busy ? null : onUnableToRespond,
                child: const Text(
                  'Unable to Respond',
                  style: TextStyle(color: RescueColors.red),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
