class ApiHealth {
  const ApiHealth({required this.status});

  final String status;

  factory ApiHealth.fromJson(Map<String, dynamic> json) {
    return ApiHealth(status: json['status'] as String);
  }
}
