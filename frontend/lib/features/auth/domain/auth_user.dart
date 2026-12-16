enum UserRole {
  publicUser('public_user'),
  emergencyOperator('emergency_operator'),
  ambulanceStaff('ambulance_staff'),
  hospitalStaff('hospital_staff');

  const UserRole(this.value);
  final String value;

  static UserRole? fromValue(String? value) {
    for (final role in values) {
      if (role.value == value) return role;
    }
    return null;
  }
}

class AuthUser {
  const AuthUser({
    required this.id,
    required this.fullName,
    required this.email,
    required this.role,
    this.phoneNumber = '',
  });

  final String id;
  final String fullName;
  final String email;
  final UserRole role;
  final String phoneNumber;

  Map<String, dynamic> toJson() => {
    'id': id,
    'fullName': fullName,
    'email': email,
    'role': role.value,
    'phoneNumber': phoneNumber,
  };

  factory AuthUser.fromJson(Map<String, dynamic> json) {
    final role = UserRole.fromValue(json['role'] as String?);
    if (role == null) {
      throw const FormatException('Unsupported or missing user role');
    }
    return AuthUser(
      id: json['id']?.toString() ?? '',
      fullName: json['fullName']?.toString() ?? json['name']?.toString() ?? '',
      email: json['email']?.toString() ?? '',
      role: role,
      phoneNumber:
          json['phoneNumber']?.toString() ?? json['phone']?.toString() ?? '',
    );
  }
}
