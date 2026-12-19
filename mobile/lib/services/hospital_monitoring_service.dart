import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../core/config.dart';
import '../models/hospital_monitoring.dart';
import '../utils/api_url.dart';

class HospitalMonitoringException implements Exception {
  const HospitalMonitoringException(this.message, this.statusCode);

  final String message;
  final int statusCode;

  @override
  String toString() => message;
}

class HospitalMonitoringService {
  HospitalMonitoringService({
    required this.accessToken,
    http.Client? client,
  }) : _client = client ?? http.Client();

  final String accessToken;
  final http.Client _client;

  Map<String, String> get _headers => {
        'content-type': 'application/json',
        'authorization': 'Bearer $accessToken',
      };

  Future<HospitalMonitoringOverview> fetchOverview() async {
    final uri = apiUri('/api/v1/hospitals/me/monitoring');
    final response = await _client
        .get(uri, headers: _headers)
        .timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) {
      throw HospitalMonitoringException(
        _extractDetail(response.body) ??
            'Could not load hospital monitoring (${response.statusCode})',
        response.statusCode,
      );
    }
    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    return HospitalMonitoringOverview.fromJson(payload);
  }

  Future<SharedHospitalIncident> acceptIncident(int incidentId) async {
    final uri = apiUri('/api/v1/hospitals/me/monitoring/$incidentId/accept');
    final response = await _client
        .post(uri, headers: _headers)
        .timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) {
      throw HospitalMonitoringException(
        _extractDetail(response.body) ??
            'Could not accept incident (${response.statusCode})',
        response.statusCode,
      );
    }
    return SharedHospitalIncident.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<SharedHospitalIncident> updateStage(
    int incidentId,
    String stage, {
    String? notes,
  }) async {
    final uri = apiUri('/api/v1/hospitals/me/monitoring/$incidentId/stage');
    final response = await _client
        .patch(
          uri,
          headers: _headers,
          body: jsonEncode({
            'stage': stage,
            if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
          }),
        )
        .timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) {
      throw HospitalMonitoringException(
        _extractDetail(response.body) ??
            'Could not update status (${response.statusCode})',
        response.statusCode,
      );
    }
    return SharedHospitalIncident.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<SharedHospitalIncident> releaseIncident(
    int incidentId,
    String reason,
  ) async {
    final uri = apiUri('/api/v1/hospitals/me/monitoring/$incidentId/release');
    final response = await _client
        .post(
          uri,
          headers: _headers,
          body: jsonEncode({'reason': reason.trim()}),
        )
        .timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) {
      throw HospitalMonitoringException(
        _extractDetail(response.body) ??
            'Could not release incident (${response.statusCode})',
        response.statusCode,
      );
    }
    return SharedHospitalIncident.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Uri get _webSocketUri {
    final base = Uri.parse(AppConfig.apiBaseUrl);
    final scheme = base.scheme == 'https' ? 'wss' : 'ws';
    return base.replace(scheme: scheme, path: '/api/v1/ws');
  }

  Future<WebSocket> connectWebSocket() => WebSocket.connect(
        _webSocketUri.toString(),
        protocols: ['bearer.$accessToken'],
      );

  static String? _extractDetail(String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map<String, dynamic> && decoded['detail'] is String) {
        return decoded['detail'] as String;
      }
    } on FormatException {
      return null;
    }
    return null;
  }

  void close() => _client.close();
}
