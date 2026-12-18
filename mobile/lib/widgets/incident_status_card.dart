import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../models/incident_status_snapshot.dart';

class IncidentStatusCard extends StatelessWidget {
  const IncidentStatusCard({
    required this.incidentId,
    required this.status,
    required this.verificationStatus,
    required this.lastSyncedAt,
    required this.syncError,
    this.coordinationSyncError,
    this.hospitalRequests = const [],
    this.selectedHospitalId,
    this.ambulanceId,
    this.ambulanceStatus,
    required this.isSyncing,
    required this.onRefresh,
    super.key,
  });

  final int incidentId;
  final String? status;
  final String? verificationStatus;
  final DateTime? lastSyncedAt;
  final String? syncError;
  final String? coordinationSyncError;
  final List<HospitalRequestStatus> hospitalRequests;
  final int? selectedHospitalId;
  final int? ambulanceId;
  final String? ambulanceStatus;
  final bool isSyncing;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    String? selectedHospitalName;
    for (final request in hospitalRequests) {
      if (request.hospitalId == selectedHospitalId) {
        selectedHospitalName = request.hospitalName;
        break;
      }
    }
    final (label, color, background) = _statusPresentation(
      status,
      verificationStatus,
    );
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: RescueColors.white,
        border: Border.all(color: RescueColors.border),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.cloud_done_outlined,
                color: RescueColors.secondaryText,
                size: 19,
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Incident #$incidentId · $label',
                  style: TextStyle(
                    color: color,
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: background,
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  verificationStatus?.toUpperCase() ?? 'UNKNOWN',
                  style: TextStyle(
                    color: color,
                    fontSize: 9,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            lastSyncedAt == null
                ? 'Waiting for the first status update.'
                : 'Last synchronized ${lastSyncedAt!.toLocal()}',
            style: const TextStyle(
              color: RescueColors.secondaryText,
              fontSize: 11,
            ),
          ),
          Text(
            'Backend status: ${status ?? 'unknown'}',
            style: const TextStyle(
              color: RescueColors.secondaryText,
              fontSize: 10,
            ),
          ),
          const SizedBox(height: 8),
          const Divider(height: 1),
          const SizedBox(height: 8),
          const Text(
            'Rescue coordination',
            style: TextStyle(
              color: RescueColors.text,
              fontSize: 11,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            ambulanceId == null
                ? 'Ambulance: no assignment reported'
                : 'Ambulance #$ambulanceId · ${ambulanceStatus ?? 'status unavailable'}',
            style: const TextStyle(
              color: RescueColors.secondaryText,
              fontSize: 10,
            ),
          ),
          if (coordinationSyncError != null)
            Text(
              coordinationSyncError!,
              style: const TextStyle(color: RescueColors.red, fontSize: 10),
            )
          else if (hospitalRequests.isEmpty)
            const Text(
              'Hospital response: no request reported by dispatch yet.',
              style: TextStyle(
                color: RescueColors.secondaryText,
                fontSize: 10,
              ),
            )
          else
            ...hospitalRequests.map(
              (request) => Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(
                  'Hospital: ${request.hospitalName} · '
                  '${request.status.replaceAll('_', ' ')}',
                  style: TextStyle(
                    color: request.status == 'accepted'
                        ? RescueColors.safeText
                        : request.status == 'rejected' ||
                                request.status == 'cancelled'
                            ? RescueColors.red
                            : RescueColors.amber,
                    fontSize: 10,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ),
          for (final request in hospitalRequests)
            if (request.responseReason != null)
              Padding(
                padding: const EdgeInsets.only(top: 3),
                child: Text(
                  'Hospital response: ${request.responseReason}',
                  style: const TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 10,
                  ),
                ),
              ),
          for (final request in hospitalRequests)
            if (request.informationRequest != null)
              Padding(
                padding: const EdgeInsets.only(top: 3),
                child: Text(
                  'Hospital requested information: ${request.informationRequest}',
                  style: const TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 10,
                  ),
                ),
              ),
          if (selectedHospitalId != null)
            Text(
              'Selected hospital: ${selectedHospitalName ?? 'Hospital #$selectedHospitalId'}',
              style: const TextStyle(
                color: RescueColors.secondaryText,
                fontSize: 10,
              ),
            ),
          if (syncError != null) ...[
            const SizedBox(height: 6),
            Semantics(
              liveRegion: true,
              child: Text(
                syncError!,
                style: const TextStyle(
                  color: RescueColors.red,
                  fontSize: 11,
                  height: 1.4,
                ),
              ),
            ),
          ],
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              onPressed: isSyncing ? null : onRefresh,
              icon: isSyncing
                  ? const SizedBox(
                      width: 15,
                      height: 15,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.refresh_rounded, size: 17),
              label: Text(isSyncing ? 'Syncing…' : 'Refresh status'),
            ),
          ),
        ],
      ),
    );
  }

  (String, Color, Color) _statusPresentation(
    String? incidentStatus,
    String? verification,
  ) {
    if (verification == 'expired') {
      return (
        'Expired without confirmation',
        RescueColors.amber,
        RescueColors.warningBackground
      );
    }
    if (verification == 'cancelled') {
      return ('Cancelled', RescueColors.safeText, RescueColors.safeBackground);
    }
    return switch (incidentStatus) {
      'verification_pending' => (
          'Pending verification',
          RescueColors.amber,
          RescueColors.warningBackground,
        ),
      'verified' => (
          'Confirmed',
          RescueColors.red,
          RescueColors.dangerBackground,
        ),
      'assessment_completed' => (
          'Assessment recorded',
          RescueColors.amber,
          RescueColors.warningBackground,
        ),
      'ambulance_assigned' => (
          'Ambulance assigned',
          RescueColors.red,
          RescueColors.dangerBackground,
        ),
      'hospital_assigned' => (
          'Hospital selected',
          RescueColors.red,
          RescueColors.dangerBackground,
        ),
      'rescue_in_progress' => (
          'Rescue in progress',
          RescueColors.red,
          RescueColors.dangerBackground,
        ),
      'completed' => (
          'Completed',
          RescueColors.safeText,
          RescueColors.safeBackground,
        ),
      'cancelled' => (
          'Cancelled',
          RescueColors.safeText,
          RescueColors.safeBackground,
        ),
      _ => (
          'Status unavailable',
          RescueColors.secondaryText,
          RescueColors.canvas,
        ),
    };
  }
}
