class HospitalMonitoringSummary {
  const HospitalMonitoringSummary({
    required this.totalIncidents,
    required this.unassignedIncidents,
    required this.assignedToMe,
    required this.assignedToOthers,
    required this.ambulancesDispatched,
    required this.resolvedIncidents,
  });

  final int totalIncidents;
  final int unassignedIncidents;
  final int assignedToMe;
  final int assignedToOthers;
  final int ambulancesDispatched;
  final int resolvedIncidents;

  factory HospitalMonitoringSummary.fromJson(Map<String, dynamic> json) =>
      HospitalMonitoringSummary(
        totalIncidents: json['total_incidents'] as int? ?? 0,
        unassignedIncidents: json['unassigned_incidents'] as int? ?? 0,
        assignedToMe: json['assigned_to_me'] as int? ?? 0,
        assignedToOthers: json['assigned_to_others'] as int? ?? 0,
        ambulancesDispatched: json['ambulances_dispatched'] as int? ?? 0,
        resolvedIncidents: json['resolved_incidents'] as int? ?? 0,
      );
}

class IncidentReporterDetails {
  const IncidentReporterDetails({
    required this.fullName,
    this.phoneNumber,
    required this.email,
    this.emergencyContactName,
    this.emergencyContactRelationship,
    this.emergencyContactPhone,
  });

  final String fullName;
  final String? phoneNumber;
  final String email;
  final String? emergencyContactName;
  final String? emergencyContactRelationship;
  final String? emergencyContactPhone;

  factory IncidentReporterDetails.fromJson(Map<String, dynamic> json) =>
      IncidentReporterDetails(
        fullName: json['full_name'] as String? ?? 'Unknown',
        phoneNumber: json['phone_number'] as String?,
        email: json['email'] as String? ?? '',
        emergencyContactName: json['emergency_contact_name'] as String?,
        emergencyContactRelationship:
            json['emergency_contact_relationship'] as String?,
        emergencyContactPhone: json['emergency_contact_phone'] as String?,
      );
}

class SharedHospitalIncident {
  const SharedHospitalIncident({
    required this.id,
    required this.status,
    required this.verificationStatus,
    required this.severity,
    this.locationDescription,
    this.latitude,
    this.longitude,
    this.accidentType,
    required this.victimCount,
    required this.detectionSource,
    required this.reportedAt,
    this.distanceKm,
    required this.assignmentStatus,
    this.assignedHospitalId,
    this.assignedHospitalName,
    this.assignedAt,
    this.responseStage,
    this.responseStageUpdatedAt,
    this.reporter,
  });

  final int id;
  final String status;
  final String verificationStatus;
  final String severity;
  final String? locationDescription;
  final double? latitude;
  final double? longitude;
  final String? accidentType;
  final int victimCount;
  final String detectionSource;
  final DateTime reportedAt;
  final double? distanceKm;
  final String assignmentStatus; // unassigned | assigned_to_me | assigned_to_other
  final int? assignedHospitalId;
  final String? assignedHospitalName;
  final DateTime? assignedAt;
  final String? responseStage;
  final DateTime? responseStageUpdatedAt;
  final IncidentReporterDetails? reporter;

  String get displayLocation {
    final desc = locationDescription?.trim();
    if (desc != null && desc.isNotEmpty) return desc;
    if (latitude != null && longitude != null) {
      return '${latitude!.toStringAsFixed(5)}, ${longitude!.toStringAsFixed(5)}';
    }
    return 'Location not recorded';
  }

  bool get isResolved => responseStage == 'resolved' || status == 'completed';

  String get displayAssignment {
    if (assignmentStatus == 'unassigned') return 'UNASSIGNED';
    final name = assignedHospitalName ?? 'Hospital';
    if (isResolved) return 'Resolved - $name';
    return 'Assigned - $name';
  }

  factory SharedHospitalIncident.fromJson(Map<String, dynamic> json) =>
      SharedHospitalIncident(
        id: json['id'] as int,
        status: json['status'] as String? ?? 'unknown',
        verificationStatus: json['verification_status'] as String? ?? 'pending',
        severity: json['severity'] as String? ?? 'medium',
        locationDescription: json['location_description'] as String?,
        latitude: (json['latitude'] as num?)?.toDouble(),
        longitude: (json['longitude'] as num?)?.toDouble(),
        accidentType: json['accident_type'] as String?,
        victimCount: json['victim_count'] as int? ?? 0,
        detectionSource: json['detection_source'] as String? ?? 'mobile_sensor',
        reportedAt: DateTime.tryParse(json['reported_at'] as String? ?? '') ??
            DateTime.now(),
        distanceKm: (json['distance_km'] as num?)?.toDouble(),
        assignmentStatus: json['assignment_status'] as String? ?? 'unassigned',
        assignedHospitalId: json['assigned_hospital_id'] as int?,
        assignedHospitalName: json['assigned_hospital_name'] as String?,
        assignedAt: json['assigned_at'] is String
            ? DateTime.tryParse(json['assigned_at'] as String)
            : null,
        responseStage: json['response_stage'] as String?,
        responseStageUpdatedAt: json['response_stage_updated_at'] is String
            ? DateTime.tryParse(json['response_stage_updated_at'] as String)
            : null,
        reporter: json['reporter'] is Map<String, dynamic>
            ? IncidentReporterDetails.fromJson(
                json['reporter'] as Map<String, dynamic>,
              )
            : null,
      );
}

class HospitalMonitoringOverview {
  const HospitalMonitoringOverview({
    required this.hospitalId,
    required this.hospitalName,
    required this.summary,
    required this.incidents,
  });

  final int hospitalId;
  final String hospitalName;
  final HospitalMonitoringSummary summary;
  final List<SharedHospitalIncident> incidents;

  factory HospitalMonitoringOverview.fromJson(Map<String, dynamic> json) =>
      HospitalMonitoringOverview(
        hospitalId: json['hospital_id'] as int,
        hospitalName: json['hospital_name'] as String? ?? 'Hospital',
        summary: HospitalMonitoringSummary.fromJson(
          json['summary'] as Map<String, dynamic>,
        ),
        incidents: ((json['incidents'] as List<dynamic>?) ?? const [])
            .whereType<Map<String, dynamic>>()
            .map(SharedHospitalIncident.fromJson)
            .toList(growable: false),
      );
}

const hospitalResponseStageLabels = <String, String>{
  'accepted': 'Accepted',
  'ambulance_dispatched': 'Ambulance Dispatched',
  'reached_scene': 'Ambulance Reached Accident Location',
  'patient_picked_up': 'Patient Picked Up',
  'reached_hospital': 'Patient Reached Hospital',
  'treatment_in_progress': 'Treatment in Progress',
  'resolved': 'Resolved',
};
