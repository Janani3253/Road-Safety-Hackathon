import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../models/incident_status_snapshot.dart';

class IncidentStatusCard extends StatelessWidget {
  const IncidentStatusCard({
    required this.incidentId,
    required this.status,
    required this.verificationStatus,
    this.autoEscalatedAt,
    required this.lastSyncedAt,
    required this.syncError,
    this.coordinationSyncError,
    this.hospitalRequests = const [],
    this.incidentLatitude,
    this.incidentLongitude,
    this.smsDeliveries = const [],
    this.smsDeliveryError,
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
  final DateTime? autoEscalatedAt;
  final DateTime? lastSyncedAt;
  final String? syncError;
  final String? coordinationSyncError;
  final List<HospitalRequestStatus> hospitalRequests;
  final double? incidentLatitude;
  final double? incidentLongitude;
  final List<SmsDeliveryStatus> smsDeliveries;
  final String? smsDeliveryError;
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
      autoEscalatedAt,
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
                  autoEscalatedAt != null
                      ? 'AUTO-ESCALATED'
                      : verificationStatus?.toUpperCase() ?? 'UNKNOWN',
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
          if (autoEscalatedAt != null)
            Text(
              'Automatically escalated after no response at '
              '${autoEscalatedAt!.toLocal()}',
              style: const TextStyle(
                color: RescueColors.amber,
                fontSize: 10,
                fontWeight: FontWeight.w600,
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
          if (smsDeliveryError != null)
            Text(
              'Emergency contact status: $smsDeliveryError',
              style: const TextStyle(color: RescueColors.red, fontSize: 10),
            )
          else if (smsDeliveries.isEmpty)
            const Text(
              'Emergency contact notification: no delivery record yet.',
              style: TextStyle(
                color: RescueColors.secondaryText,
                fontSize: 10,
              ),
            )
          else
            ...smsDeliveries.map(
              (delivery) => Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      delivery.provider == 'mock'
                          ? 'Emergency contact notification: MOCK MODE · '
                              '${delivery.status.replaceAll('_', ' ')} · NOT SENT'
                          : 'Emergency contact notification: '
                              '${delivery.status.replaceAll('_', ' ')}',
                      style: TextStyle(
                        color: delivery.provider == 'mock' ||
                                delivery.status == 'failed' ||
                                delivery.status == 'not_configured'
                            ? RescueColors.amber
                            : delivery.status == 'delivered'
                                ? RescueColors.safeText
                                : RescueColors.secondaryText,
                        fontSize: 10,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    if (delivery.lastErrorCode != null)
                      Text(
                        'Notification detail: ${delivery.lastErrorCode}',
                        style: const TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 9,
                        ),
                      ),
                    if (delivery.submittedAt != null)
                      Text(
                        'Submitted: ${delivery.submittedAt!.toLocal()}',
                        style: const TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 9,
                        ),
                      ),
                    if (delivery.deliveredAt != null)
                      Text(
                        'Delivered: ${delivery.deliveredAt!.toLocal()}',
                        style: const TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 9,
                        ),
                      ),
                  ],
                ),
              ),
            ),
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
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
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
                    if (request.demoTracking &&
                        request.ambulanceLatitude != null &&
                        request.ambulanceLongitude != null) ...[
                      const SizedBox(height: 3),
                      const Text(
                        'DEMO GPS SIMULATION · NOT LIVE TRACKING',
                        style: TextStyle(
                          color: RescueColors.amber,
                          fontSize: 9,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                      Text(
                        'Vehicle: ${request.assignedAmbulance ?? 'DEMO ambulance'} · '
                        '${request.assignmentStatus?.replaceAll('_', ' ') ?? 'status unavailable'}',
                        style: const TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 10,
                        ),
                      ),
                        if (request.assignmentCreatedAt != null)
                          Text(
                            'Assigned: ${request.assignmentCreatedAt!.toLocal()}',
                            style: const TextStyle(
                              color: RescueColors.secondaryText,
                              fontSize: 10,
                            ),
                          ),
                        if (request.ambulanceLocationUpdatedAt != null)
                          Text(
                            'Last location update: '
                            '${request.ambulanceLocationUpdatedAt!.toLocal()}',
                            style: const TextStyle(
                              color: RescueColors.secondaryText,
                              fontSize: 10,
                            ),
                          ),
                      Text(
                        'Location: ${request.ambulanceLatitude!.toStringAsFixed(5)}, '
                        '${request.ambulanceLongitude!.toStringAsFixed(5)}'
                        '${request.distanceToIncidentKm == null ? '' : ' · ${request.distanceToIncidentKm!.toStringAsFixed(2)} km direct to incident'}',
                        style: const TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 10,
                        ),
                      ),
                      if (incidentLatitude != null &&
                          incidentLongitude != null &&
                          request.ambulanceLatitude != null &&
                          request.ambulanceLongitude != null) ...[
                        const SizedBox(height: 8),
                        _DemoCoordinatePlot(
                          incidentLatitude: incidentLatitude!,
                          incidentLongitude: incidentLongitude!,
                          ambulanceLatitude: request.ambulanceLatitude!,
                          ambulanceLongitude: request.ambulanceLongitude!,
                        ),
                      ],
                    ],
                  ],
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
    DateTime? autoEscalatedAt,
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
    if (autoEscalatedAt != null) {
      return (
        'Automatically escalated',
        RescueColors.red,
        RescueColors.dangerBackground
      );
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

class _DemoCoordinatePlot extends StatelessWidget {
  const _DemoCoordinatePlot({
    required this.incidentLatitude,
    required this.incidentLongitude,
    required this.ambulanceLatitude,
    required this.ambulanceLongitude,
  });

  final double incidentLatitude;
  final double incidentLongitude;
  final double ambulanceLatitude;
  final double ambulanceLongitude;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(8),
        decoration: BoxDecoration(
          color: RescueColors.canvas,
          borderRadius: BorderRadius.circular(9),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'DEMO ONLY · schematic coordinates, not a road map or live tracking',
              style: TextStyle(
                color: RescueColors.amber,
                fontSize: 9,
                fontWeight: FontWeight.w800,
              ),
            ),
            const SizedBox(height: 6),
            SizedBox(
              height: 90,
              width: double.infinity,
              child: CustomPaint(
                painter: _DemoCoordinatePlotPainter(
                  incidentLatitude: incidentLatitude,
                  incidentLongitude: incidentLongitude,
                  ambulanceLatitude: ambulanceLatitude,
                  ambulanceLongitude: ambulanceLongitude,
                ),
              ),
            ),
            const Row(
              children: [
                Icon(Icons.location_on, color: RescueColors.red, size: 14),
                Text(' Incident'),
                SizedBox(width: 14),
                Icon(Icons.local_hospital, color: RescueColors.blue, size: 14),
                Text(' DEMO vehicle'),
              ],
            ),
          ],
        ),
      );
}

class _DemoCoordinatePlotPainter extends CustomPainter {
  const _DemoCoordinatePlotPainter({
    required this.incidentLatitude,
    required this.incidentLongitude,
    required this.ambulanceLatitude,
    required this.ambulanceLongitude,
  });

  final double incidentLatitude;
  final double incidentLongitude;
  final double ambulanceLatitude;
  final double ambulanceLongitude;

  @override
  void paint(Canvas canvas, Size size) {
    final deltaX = ambulanceLongitude - incidentLongitude;
    final deltaY = ambulanceLatitude - incidentLatitude;
    final rawScale =
        deltaX.abs() > deltaY.abs() ? deltaX.abs() : deltaY.abs();
    final scale = rawScale < 0.0001 ? 0.0001 : rawScale;
    final start = Offset(18, size.height - 18);
    final end = rawScale < 0.0001
        ? start
        : Offset(
            (size.width - 18 * 2) * (deltaX / scale + 1) / 2 + 18,
            size.height -
                18 -
                (size.height - 18 * 2) * (deltaY / scale + 1) / 2,
          );
    canvas.drawLine(
      start,
      end,
      Paint()
        ..color = RescueColors.secondaryText
        ..strokeWidth = 2,
    );
    canvas.drawCircle(start, 7, Paint()..color = RescueColors.red);
    canvas.drawCircle(end, 7, Paint()..color = RescueColors.blue);
  }

  @override
  bool shouldRepaint(_DemoCoordinatePlotPainter oldDelegate) =>
      incidentLatitude != oldDelegate.incidentLatitude ||
      incidentLongitude != oldDelegate.incidentLongitude ||
      ambulanceLatitude != oldDelegate.ambulanceLatitude ||
      ambulanceLongitude != oldDelegate.ambulanceLongitude;
}
