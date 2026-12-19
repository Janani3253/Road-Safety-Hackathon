import 'dart:convert';

enum DetectionRecordStatus {
  detected,
  pending,
  cancelled,
  confirmed,
  unanswered,
  expired,
  submissionFailed,
}

class DetectionHistoryRecord {
  const DetectionHistoryRecord({
    required this.id,
    required this.detectedAt,
    required this.confidence,
    required this.summary,
    required this.status,
    this.incidentId,
    this.backendStatus,
    this.verificationStatus,
    this.autoEscalatedAt,
    this.lastSyncedAt,
  });

  final String id;
  final DateTime detectedAt;
  final double confidence;
  final String summary;
  final DetectionRecordStatus status;
  final int? incidentId;
  final String? backendStatus;
  final String? verificationStatus;
  final DateTime? autoEscalatedAt;
  final DateTime? lastSyncedAt;

  DetectionHistoryRecord copyWith({
    DetectionRecordStatus? status,
    int? incidentId,
    String? backendStatus,
    String? verificationStatus,
    DateTime? autoEscalatedAt,
    DateTime? lastSyncedAt,
  }) =>
      DetectionHistoryRecord(
        id: id,
        detectedAt: detectedAt,
        confidence: confidence,
        summary: summary,
        status: status ?? this.status,
        incidentId: incidentId ?? this.incidentId,
        backendStatus: backendStatus ?? this.backendStatus,
        verificationStatus: verificationStatus ?? this.verificationStatus,
        autoEscalatedAt: autoEscalatedAt ?? this.autoEscalatedAt,
        lastSyncedAt: lastSyncedAt ?? this.lastSyncedAt,
      );

  Map<String, Object?> toJson() => {
        'id': id,
        'detectedAt': detectedAt.toUtc().toIso8601String(),
        'confidence': confidence,
        'summary': summary,
        'status': status.name,
        'incidentId': incidentId,
        'backendStatus': backendStatus,
        'verificationStatus': verificationStatus,
        'autoEscalatedAt': autoEscalatedAt?.toUtc().toIso8601String(),
        'lastSyncedAt': lastSyncedAt?.toUtc().toIso8601String(),
      };

  factory DetectionHistoryRecord.fromJson(Map<String, dynamic> json) =>
      DetectionHistoryRecord(
        id: json['id'] as String,
        detectedAt: DateTime.parse(json['detectedAt'] as String),
        confidence: (json['confidence'] as num).toDouble(),
        summary: json['summary'] as String,
        status: DetectionRecordStatus.values.firstWhere(
          (value) => value.name == json['status'],
          orElse: () => DetectionRecordStatus.detected,
        ),
        incidentId: json['incidentId'] as int?,
        backendStatus: json['backendStatus'] as String?,
        verificationStatus: json['verificationStatus'] as String?,
        autoEscalatedAt: json['autoEscalatedAt'] is String
            ? DateTime.tryParse(json['autoEscalatedAt'] as String)
            : null,
        lastSyncedAt: json['lastSyncedAt'] is String
            ? DateTime.tryParse(json['lastSyncedAt'] as String)
            : null,
      );

  String encode() => jsonEncode(toJson());
}
