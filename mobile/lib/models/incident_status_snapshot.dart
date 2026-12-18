class HospitalRequestStatus {
  const HospitalRequestStatus({
    required this.hospitalId,
    required this.hospitalName,
    required this.status,
    this.responseReason,
    this.informationRequest,
  });

  final int hospitalId;
  final String hospitalName;
  final String status;
  final String? responseReason;
  final String? informationRequest;
}

class IncidentStatusSnapshot {
  const IncidentStatusSnapshot({
    required this.id,
    required this.status,
    required this.verificationStatus,
    this.hospitalRequests = const [],
    this.selectedHospitalId,
    this.ambulanceId,
    this.ambulanceStatus,
    this.coordinationError,
  });

  final int id;
  final String status;
  final String verificationStatus;
  final List<HospitalRequestStatus> hospitalRequests;
  final int? selectedHospitalId;
  final int? ambulanceId;
  final String? ambulanceStatus;
  final String? coordinationError;
}
