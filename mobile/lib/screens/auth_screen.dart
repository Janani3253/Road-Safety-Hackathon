import 'dart:convert';

import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../services/api_service.dart';
import '../services/auth_service.dart';
import 'home_screen.dart';
import 'hospital_monitoring_screen.dart';
import 'registration_choice_screen.dart';
import '../widgets/pulse_mark.dart';

class AuthScreen extends StatefulWidget {
  const AuthScreen({this.initialRegistering = false, super.key});

  final bool initialRegistering;

  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  final _formKey = GlobalKey<FormState>();
  final _fullName = TextEditingController();
  final _phone = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _emergencyName = TextEditingController();
  final _emergencyRelationship = TextEditingController();
  final _emergencyPhone = TextEditingController();
  final _auth = AuthService();
  bool _loading = false;
  late bool _registering = widget.initialRegistering;
  bool _emergencyContactConsent = false;
  String? _error;

  @override
  void dispose() {
    _fullName.dispose();
    _phone.dispose();
    _email.dispose();
    _password.dispose();
    _emergencyName.dispose();
    _emergencyRelationship.dispose();
    _emergencyPhone.dispose();
    _auth.close();
    super.dispose();
  }

  Future<void> _login() async {
    if (_registering && !_formKey.currentState!.validate()) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      if (_registering) {
        await _auth.register(
          fullName: _fullName.text.trim(),
          phoneNumber: _phone.text.trim(),
          email: _email.text.trim(),
          password: _password.text,
          emergencyContactName: _emergencyName.text.trim(),
          emergencyContactRelationship: _emergencyRelationship.text.trim(),
          emergencyContactPhone: _emergencyPhone.text.trim(),
          emergencyContactConsent: _emergencyContactConsent,
        );
      }
      final result = await _auth.login(_email.text.trim(), _password.text);
      final role = await _auth.fetchUserRole(result.accessToken);
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute<void>(
          builder: (_) => role == 'hospital'
              ? HospitalMonitoringScreen(accessToken: result.accessToken)
              : HomeScreen(
                  apiService: ApiService(accessToken: result.accessToken),
                ),
        ),
      );
    } on Exception catch (error) {
      if (!mounted) return;
      setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(22, 24, 22, 32),
          children: [
            const Row(
              children: [
                PulseMark(size: 38),
                SizedBox(width: 11),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'RescuePulse AI',
                      style: TextStyle(
                        color: RescueColors.text,
                        fontWeight: FontWeight.w800,
                        fontSize: 16,
                      ),
                    ),
                    Text(
                      'SECURE RESPONSE CENTER',
                      style: TextStyle(
                        color: RescueColors.secondaryText,
                        fontSize: 9,
                        letterSpacing: 1.1,
                      ),
                    ),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 32),
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: RescueColors.white,
                border: Border.all(color: RescueColors.border),
                borderRadius: BorderRadius.circular(20),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x0B0F172A),
                    blurRadius: 22,
                    offset: Offset(0, 8),
                  ),
                ],
              ),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      _registering ? 'Create your account' : 'Authorized login',
                      style:
                          Theme.of(context).textTheme.headlineSmall?.copyWith(
                                color: RescueColors.text,
                                fontWeight: FontWeight.w800,
                              ),
                    ),
                    const SizedBox(height: 7),
                    Text(
                      _registering
                          ? 'Add your details to set up a secure response profile.'
                          : 'Sign in to continue to your response center.',
                      style: const TextStyle(
                        color: RescueColors.secondaryText,
                        height: 1.5,
                      ),
                    ),
                    if (_registering) ...[
                      const SizedBox(height: 20),
                      TextFormField(
                        controller: _fullName,
                        textCapitalization: TextCapitalization.words,
                        decoration: const InputDecoration(
                          labelText: 'Full name',
                          prefixIcon: Icon(Icons.person_outline_rounded),
                        ),
                        validator: _requiredValidator,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _phone,
                        keyboardType: TextInputType.phone,
                        decoration: const InputDecoration(
                          labelText: 'Phone number',
                          hintText: '+14155552671',
                          prefixIcon: Icon(Icons.phone_outlined),
                        ),
                        validator: _phoneValidator,
                      ),
                    ],
                    const SizedBox(height: 18),
                    TextFormField(
                      controller: _email,
                      keyboardType: TextInputType.emailAddress,
                      decoration: const InputDecoration(
                        labelText: 'Email',
                        prefixIcon: Icon(Icons.email_outlined),
                      ),
                      validator: _emailValidator,
                    ),
                    const SizedBox(height: 12),
                    TextFormField(
                      controller: _password,
                      obscureText: true,
                      decoration: const InputDecoration(
                        labelText: 'Password',
                        prefixIcon: Icon(Icons.lock_outline_rounded),
                      ),
                      validator: _passwordValidator,
                    ),
                    if (_registering) ...[
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _emergencyName,
                        textCapitalization: TextCapitalization.words,
                        decoration: const InputDecoration(
                          labelText: 'Emergency contact name',
                          prefixIcon: Icon(Icons.support_agent_rounded),
                        ),
                        validator: _requiredValidator,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _emergencyRelationship,
                        textCapitalization: TextCapitalization.words,
                        decoration: const InputDecoration(
                          labelText: 'Emergency contact relationship',
                          hintText: 'Parent, Spouse, Friend',
                          prefixIcon: Icon(Icons.people_outline_rounded),
                        ),
                        validator: _requiredValidator,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _emergencyPhone,
                        keyboardType: TextInputType.phone,
                        decoration: const InputDecoration(
                          labelText: 'Emergency contact phone',
                          hintText: '+14155552671',
                          prefixIcon: Icon(Icons.call_outlined),
                        ),
                        validator: _phoneValidator,
                      ),
                      const SizedBox(height: 8),
                      Material(
                        color: Colors.transparent,
                        child: CheckboxListTile(
                          contentPadding: EdgeInsets.zero,
                          value: _emergencyContactConsent,
                          onChanged: (value) => setState(
                            () => _emergencyContactConsent = value ?? false,
                          ),
                          controlAffinity: ListTileControlAffinity.leading,
                          title: const Text(
                            'I consent to emergency notifications being sent to '
                            'this contact when an incident is confirmed.',
                            style: TextStyle(
                              color: RescueColors.text,
                              fontSize: 12,
                              height: 1.4,
                            ),
                          ),
                          subtitle: const Text(
                            'Leave unchecked to opt out. This prototype does '
                            'not currently send SMS messages.',
                            style: TextStyle(
                              color: RescueColors.secondaryText,
                              fontSize: 10,
                            ),
                          ),
                        ),
                      ),
                    ],
                    if (_error != null) ...[
                      const SizedBox(height: 14),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: RescueColors.dangerBackground,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Text(
                          _error!,
                          style: const TextStyle(color: RescueColors.red),
                        ),
                      ),
                    ],
                    const SizedBox(height: 18),
                    SizedBox(
                      height: 54,
                      child: FilledButton(
                        onPressed: _loading ? null : _login,
                        child: Text(
                          _loading
                              ? (_registering
                                  ? 'Creating account…'
                                  : 'Signing in…')
                              : (_registering
                                  ? 'Register and sign in'
                                  : 'Sign in'),
                        ),
                      ),
                    ),
                    const SizedBox(height: 8),
                    TextButton(
                      onPressed: _loading
                          ? null
                          : () => setState(() {
                                _registering = !_registering;
                                _error = null;
                              }),
                      child: Text(
                        _registering
                            ? 'Already registered? Sign in'
                            : 'First time here? Create an account',
                      ),
                    ),
                    TextButton(
                      onPressed: _loading
                          ? null
                          : () => Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) =>
                                      const RegistrationChoiceScreen(),
                                ),
                              ),
                      child: const Text('Register as User or Hospital'),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 18),
            const Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.verified_user_outlined,
                    size: 15, color: RescueColors.safeText),
                SizedBox(width: 6),
                Text(
                  'Your account supports secure response coordination',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  String? _requiredValidator(String? value) =>
      value == null || value.trim().length < 2 ? 'Required' : null;

  String? _phoneValidator(String? value) {
    if (value == null ||
        !RegExp(r'^\+[1-9]\d{7,14}$').hasMatch(
          value.trim().replaceAll(RegExp(r'[ -]'), ''),
        )) {
      return 'Use international format, e.g. +14155552671';
    }
    return null;
  }

  String? _emailValidator(String? value) {
    if (value == null ||
        !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(value.trim())) {
      return 'Enter a valid email address';
    }
    return null;
  }

  String? _passwordValidator(String? value) {
    if (!_registering) {
      return value == null || value.isEmpty ? 'Required' : null;
    }
    if (value == null ||
        value.length < 12 ||
        utf8.encode(value).length > 72 ||
        !RegExp(r'[A-Z]').hasMatch(value) ||
        !RegExp(r'[a-z]').hasMatch(value) ||
        !RegExp(r'[0-9]').hasMatch(value) ||
        !RegExp(r'[^A-Za-z0-9]').hasMatch(value)) {
      return 'Use 12–72 UTF-8 bytes with uppercase, lowercase, number, and symbol';
    }
    return null;
  }
}
