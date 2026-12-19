import '../core/config.dart';

Uri apiUri(String path) {
  final baseUri = Uri.parse(AppConfig.apiBaseUrl);
  final normalizedPath = path.startsWith('/') ? path.substring(1) : path;
  return baseUri.resolve(normalizedPath);
}

Uri incidentCreateUri() => apiUri('/api/v1/incidents');
