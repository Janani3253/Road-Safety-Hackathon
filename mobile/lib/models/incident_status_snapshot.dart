class HospitalRequestStatus {
  const HospitalRequestStatus({
    required this.hospitalId,
    required this.hospitalName,
    required this.status,
    this.responseReason,
    this.informationRequest,
    this.assignmentStatus,
    this.assignedAmbulance,
    this.demoTracking = false,
    this.ambulanceLatitude,
    this.ambulanceLongitude,
    this.distanceToIncidentKm,
    this.assignmentCreatedAt,
    this.ambulanceLocationUpdatedAt,
  });

  final int hospitalId;
  final String hospitalName;
  final String status;
  final String? responseReason;
  final String? informationRequest;
  final String? assignmentStatus;
  final String? assignedAmbulance;
  final bool demoTracking;
  final double? ambulanceLatitude;
  final double? ambulanceLongitude;
  final double? distanceToIncidentKm;
  final DateTime? assignmentCreatedAt;
  final DateTime? ambulanceLocationUpdatedAt;
}

class SmsDeliveryStatus {
  const SmsDeliveryStatus({
    required this.provider,
    required this.status,
    this.lastErrorCode,
    this.submittedAt,
    this.deliveredAt,
  });

  final String provider;
  final String status;
  final String? lastErrorCode;
  final DateTime? submittedAt;
  final DateTime? deliveredAt;
}

class IncidentStatusSnapshot {
  const IncidentStatusSnapshot({
    required this.id,
    required this.status,
    required this.verificationStatus,
    this.autoEscalatedAt,
    this.hospitalRequests = const [],
    this.selectedHospitalId,
    this.ambulanceId,
    this.ambulanceStatus,
    this.coordinationError,
    this.incidentLatitude,
    this.incidentLongitude,
    this.smsDeliveries = const [],
    this.smsDeliveryError,
  });

  final int id;
  final String status;
  final String verificationStatus;
  final DateTime? autoEscalatedAt;
  final List<HospitalRequestStatus> hospitalRequests;
  final int? selectedHospitalId;
  final int? ambulanceId;
  final String? ambulanceStatus;
  final String? coordinationError;
  final double? incidentLatitude;
  final double? incidentLongitude;
  final List<SmsDeliveryStatus> smsDeliveries;
  final String? smsDeliveryError;

  IncidentStatusSnapshot copyWith({
    String? coordinationError,
    double? incidentLatitude,
    double? incidentLongitude,
    List<SmsDeliveryStatus>? smsDeliveries,
    String? smsDeliveryError,
  }) =>
      IncidentStatusSnapshot(
        id: id,
        status: status,
        verificationStatus: verificationStatus,
        autoEscalatedAt: autoEscalatedAt,
        hospitalRequests: hospitalRequests,
        selectedHospitalId: selectedHospitalId,
        ambulanceId: ambulanceId,
        ambulanceStatus: ambulanceStatus,
        coordinationError: coordinationError ?? this.coordinationError,
        incidentLatitude: incidentLatitude ?? this.incidentLatitude,
        incidentLongitude: incidentLongitude ?? this.incidentLongitude,
        smsDeliveries: smsDeliveries ?? this.smsDeliveries,
        smsDeliveryError: smsDeliveryError ?? this.smsDeliveryError,
      );
}
