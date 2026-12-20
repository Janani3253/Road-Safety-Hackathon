import 'dart:convert';

import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../services/auth_service.dart';
import '../services/location_service.dart';

class HospitalRegistrationScreen extends StatefulWidget {
  const HospitalRegistrationScreen({
    this.authService,
    this.locationService,
    super.key,
  });

  final AuthService? authService;
  final LocationService? locationService;

  @override
  State<HospitalRegistrationScreen> createState() =>
      _HospitalRegistrationScreenState();
}

class _HospitalRegistrationScreenState
    extends State<HospitalRegistrationScreen> {
  final _formKey = GlobalKey<FormState>();
  final _hospitalName = TextEditingController();
  final _license = TextEditingController();
  final _address = TextEditingController();
  final _city = TextEditingController();
  final _state = TextEditingController();
  final _postalCode = TextEditingController();
  final _phone = TextEditingController();
  final _emergencyPhone = TextEditingController();
  final _administrator = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _confirmPassword = TextEditingController();
  final _latitude = TextEditingController();
  final _longitude = TextEditingController();
  final _facilities = TextEditingController();
  final _ambulanceCount = TextEditingController(text: '0');
  late final AuthService _auth = widget.authService ?? AuthService();
  late final LocationService _location =
      widget.locationService ?? LocationService();
  late final bool _ownsAuthService = widget.authService == null;
  String? _readiness;
  String? _error;
  bool _busy = false;

  @override
  void dispose() {
    for (final controller in [
      _hospitalName,
      _license,
      _address,
      _city,
      _state,
      _postalCode,
      _phone,
      _emergencyPhone,
      _administrator,
      _email,
      _password,
      _confirmPassword,
      _latitude,
      _longitude,
      _facilities,
      _ambulanceCount,
    ]) {
      controller.dispose();
    }
    if (_ownsAuthService) _auth.close();
    super.dispose();
  }

  Future<void> _useDeviceLocation() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final fix = await _location.requestCurrentFix();
      _latitude.text = fix.latitude.toStringAsFixed(7);
      _longitude.text = fix.longitude.toStringAsFixed(7);
    } on Exception catch (error) {
      _error = 'Could not retrieve a GPS location: $error';
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final latitude = _latitude.text.trim();
      final longitude = _longitude.text.trim();
      final payload = <String, Object?>{
        'hospital_name': _hospitalName.text.trim(),
        'registration_license_id':
            _license.text.trim().isEmpty ? null : _license.text.trim(),
        'address': _address.text.trim(),
        'city': _city.text.trim(),
        'state': _state.text.trim(),
        'postal_code': _postalCode.text.trim(),
        'phone': _phone.text.trim(),
        'emergency_department_phone': _emergencyPhone.text.trim(),
        'administrator_name': _administrator.text.trim(),
        'email': _email.text.trim(),
        'password': _password.text,
        'latitude': latitude.isEmpty ? null : double.parse(latitude),
        'longitude': longitude.isEmpty ? null : double.parse(longitude),
        'facilities': _facilities.text
            .split(',')
            .map((item) => item.trim())
            .where((item) => item.isNotEmpty)
            .toSet()
            .toList(),
        'reported_ambulance_count': int.parse(_ambulanceCount.text.trim()),
        'emergency_department_status': _readiness,
      };
      final applicationId =
          await _auth.submitHospitalApplication(details: payload);
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute<void>(
          builder: (_) => HospitalApplicationPendingScreen(
            applicationId: applicationId,
          ),
        ),
      );
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Hospital registration')),
        body: SafeArea(
          child: Form(
            key: _formKey,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 28),
              children: [
                Text(
                  'Apply for hospital access',
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                        color: RescueColors.text,
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 7),
                const Text(
                  'An administrator must verify your organization before an '
                  'account can access any incident or hospital request.',
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 20),
                _sectionTitle('Hospital details'),
                _field(
                  _hospitalName,
                  'Hospital name',
                  validator: (value) =>
                      _validateText(value, minLength: 2, maxLength: 180),
                ),
                _field(_license, 'Registration / license ID (if applicable)',
                    required: false,
                    validator: (value) => _validateOptionalText(
                          value,
                          maxLength: 100,
                        )),
                _field(
                  _address,
                  'Street address',
                  validator: (value) =>
                      _validateText(value, minLength: 3, maxLength: 500),
                ),
                Row(
                  children: [
                    Expanded(
                      child: _field(
                        _city,
                        'City',
                        validator: (value) =>
                            _validateText(value, minLength: 2, maxLength: 100),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _field(
                        _state,
                        'State / region',
                        validator: (value) =>
                            _validateText(value, minLength: 2, maxLength: 100),
                      ),
                    ),
                  ],
                ),
                _field(
                  _postalCode,
                  'PIN / postal code',
                  validator: (value) =>
                      _validateText(value, minLength: 2, maxLength: 20),
                ),
                _field(
                  _phone,
                  'Hospital contact phone',
                  hint: '+14155552670',
                  keyboardType: TextInputType.phone,
                  validator: _validatePhone,
                ),
                _field(
                  _emergencyPhone,
                  'Emergency department phone',
                  hint: '+14155552671',
                  keyboardType: TextInputType.phone,
                  validator: _validatePhone,
                ),
                _sectionTitle('Authorized administrator'),
                _field(
                  _administrator,
                  'Administrator full name',
                  validator: (value) =>
                      _validateText(value, minLength: 2, maxLength: 150),
                ),
                _field(
                  _email,
                  'Email',
                  keyboardType: TextInputType.emailAddress,
                  validator: _validateEmail,
                ),
                _field(_password, 'Password',
                    obscure: true, validator: _validatePassword),
                _field(
                  _confirmPassword,
                  'Confirm password',
                  obscure: true,
                  validator: (value) =>
                      value != _password.text ? 'Passwords do not match' : null,
                ),
                _sectionTitle('Location and reported capabilities'),
                OutlinedButton.icon(
                  onPressed: _busy ? null : _useDeviceLocation,
                  icon: const Icon(Icons.my_location_rounded),
                  label: const Text('Use this device GPS location'),
                ),
                Row(
                  children: [
                    Expanded(
                      child: _field(
                        _latitude,
                        'Latitude (optional)',
                        required: false,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                          signed: true,
                        ),
                        validator: _validateLatitude,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _field(
                        _longitude,
                        'Longitude (optional)',
                        required: false,
                        keyboardType: const TextInputType.numberWithOptions(
                          decimal: true,
                          signed: true,
                        ),
                        validator: _validateLongitude,
                      ),
                    ),
                  ],
                ),
                _field(
                  _facilities,
                  'Available facilities (comma separated)',
                  required: false,
                  validator: _validateFacilities,
                ),
                _field(
                  _ambulanceCount,
                  'Ambulance count (self-reported)',
                  keyboardType: TextInputType.number,
                  validator: (value) {
                    final count = int.tryParse(value ?? '');
                    return count == null || count < 0 || count > 10000
                        ? 'Enter a whole number from 0 to 10000'
                        : null;
                  },
                ),
                DropdownButtonFormField<String>(
                  initialValue: _readiness,
                  decoration: const InputDecoration(
                    labelText: 'Emergency department readiness (self-reported)',
                  ),
                  items: const [
                    DropdownMenuItem(value: 'ready', child: Text('Ready')),
                    DropdownMenuItem(value: 'limited', child: Text('Limited')),
                    DropdownMenuItem(
                      value: 'unavailable',
                      child: Text('Unavailable'),
                    ),
                  ],
                  onChanged: (value) => setState(() => _readiness = value),
                ),
                const SizedBox(height: 8),
                const Text(
                  'Readiness, facilities, location, and ambulance counts are '
                  'applicant-provided and are not treated as verified live '
                  'capacity. No ambulance will be dispatched by this form.',
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 11,
                    height: 1.5,
                  ),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!,
                      style: const TextStyle(color: RescueColors.red)),
                ],
                const SizedBox(height: 18),
                SizedBox(
                  height: 52,
                  child: FilledButton(
                    onPressed: _busy ? null : _submit,
                    child: Text(
                      _busy ? 'Submitting…' : 'Submit for verification',
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );

  Widget _sectionTitle(String title) => Padding(
        padding: const EdgeInsets.only(top: 18, bottom: 8),
        child: Text(
          title,
          style: const TextStyle(
            color: RescueColors.text,
            fontSize: 15,
            fontWeight: FontWeight.w700,
          ),
        ),
      );

  Widget _field(
    TextEditingController controller,
    String label, {
    bool required = true,
    bool obscure = false,
    String? hint,
    TextInputType? keyboardType,
    String? Function(String?)? validator,
  }) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 11),
        child: TextFormField(
          controller: controller,
          obscureText: obscure,
          keyboardType: keyboardType,
          decoration: InputDecoration(labelText: label, hintText: hint),
          validator: validator ??
              (value) => required && (value == null || value.trim().isEmpty)
                  ? 'Required'
                  : null,
        ),
      );

  String? _validatePassword(String? value) {
    if (value == null ||
        value.runes.length < 12 ||
        value.runes.length > 128 ||
        utf8.encode(value).length > 72 ||
        !RegExp(r'[A-Z]').hasMatch(value) ||
        !RegExp(r'[a-z]').hasMatch(value) ||
        !RegExp(r'[0-9]').hasMatch(value) ||
        !RegExp(r'[^A-Za-z0-9]').hasMatch(value)) {
      return 'Use 12–128 characters (maximum 72 UTF-8 bytes) with '
          'upper/lowercase, number, and symbol';
    }
    return null;
  }

  String? _validateText(
    String? value, {
    required int minLength,
    required int maxLength,
  }) {
    final normalized = (value ?? '').trim();
    final length = normalized.runes.length;
    if (length < minLength) return 'Enter at least $minLength characters';
    if (length > maxLength) return 'Use no more than $maxLength characters';
    return null;
  }

  String? _validateOptionalText(String? value, {required int maxLength}) {
    final normalized = (value ?? '').trim();
    if (normalized.isEmpty) return null;
    return normalized.runes.length > maxLength
        ? 'Use no more than $maxLength characters'
        : null;
  }

  String? _validateEmail(String? value) {
    final email = (value ?? '').trim();
    if (email.runes.length > 255 ||
        !RegExp(
          r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
          r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
          r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$",
        ).hasMatch(email)) {
      return 'Enter a valid email address (maximum 255 characters)';
    }
    return null;
  }

  String? _validateFacilities(String? value) {
    final facilities = (value ?? '')
        .split(',')
        .map((item) => item.trim())
        .where((item) => item.isNotEmpty)
        .toList();
    if (facilities.length > 50) return 'Enter no more than 50 facilities';
    if (facilities.any((item) => item.runes.length > 80)) {
      return 'Each facility must be 80 characters or fewer';
    }
    return null;
  }

  String? _validateLatitude(String? value) {
    if (value == null || value.isEmpty) {
      return _longitude.text.isNotEmpty ? 'Enter both coordinates' : null;
    }
    return _validateCoordinate(value,
        minimum: -90, maximum: 90, label: 'Latitude');
  }

  String? _validateLongitude(String? value) {
    if (value == null || value.isEmpty) {
      return _latitude.text.isNotEmpty ? 'Enter both coordinates' : null;
    }
    if (_latitude.text.isEmpty) return 'Enter both coordinates';
    return _validateCoordinate(
      value,
      minimum: -180,
      maximum: 180,
      label: 'Longitude',
    );
  }

  String? _validateCoordinate(
    String value, {
    required double minimum,
    required double maximum,
    required String label,
  }) {
    final match =
        RegExp(r'^([+-]?)(\d+)(?:\.(\d+))?$').firstMatch(value.trim());
    final fraction = match?.group(3) ?? '';
    final integerDigits =
        (match?.group(2) ?? '').replaceFirst(RegExp(r'^0+'), '').length;
    final coordinate = double.tryParse(value);
    if (match == null ||
        fraction.length > 7 ||
        integerDigits + fraction.length > 10 ||
        coordinate == null ||
        coordinate < minimum ||
        coordinate > maximum) {
      return '$label must be between $minimum and $maximum with up to 7 '
          'decimal places';
    }
    return null;
  }

  String? _validatePhone(String? value) {
    final normalized = (value ?? '').replaceAll(RegExp(r'[ -]'), '');
    return RegExp(r'^\+[1-9]\d{7,14}$').hasMatch(normalized)
        ? null
        : 'Use international format, for example +14155552670';
  }
}

class HospitalApplicationPendingScreen extends StatelessWidget {
  const HospitalApplicationPendingScreen({
    required this.applicationId,
    super.key,
  });

  final int applicationId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Application submitted')),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(
                  Icons.hourglass_top_rounded,
                  size: 52,
                  color: RescueColors.amber,
                ),
                const SizedBox(height: 16),
                Text(
                  'Pending administrator verification',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                        color: RescueColors.text,
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 10),
                Text(
                  'Application #$applicationId was received. Hospital access '
                  'is not active until an administrator completes verification.',
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    color: RescueColors.secondaryText,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 16),
                const Text(
                  'Do not use this prototype as an emergency dispatch or '
                  'hospital capacity system.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: RescueColors.red, fontSize: 12),
                ),
              ],
            ),
          ),
        ),
      );
}
