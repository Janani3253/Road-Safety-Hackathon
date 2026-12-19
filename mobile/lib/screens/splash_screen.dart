import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../services/api_service.dart';
import '../services/auth_service.dart';
import '../widgets/pulse_mark.dart';
import 'auth_screen.dart';
import 'home_screen.dart';
import 'hospital_monitoring_screen.dart';
import 'registration_choice_screen.dart';

class SplashScreen extends StatefulWidget {
  const SplashScreen({
    this.authService,
    this.authenticatedHomeBuilder,
    super.key,
  });

  final AuthService? authService;
  final WidgetBuilder? authenticatedHomeBuilder;

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> {
  late final AuthService _authService;
  late final bool _ownsAuthService;
  String? _restoreError;
  bool _checkingSession = true;

  @override
  void initState() {
    super.initState();
    _ownsAuthService = widget.authService == null;
    _authService = widget.authService ?? AuthService();
    _restoreSession();
  }

  Future<void> _restoreSession() async {
    try {
      final savedToken = await _authService.readToken();
      if (savedToken == null) {
        if (!mounted) return;
        Navigator.of(context).pushReplacement(
          MaterialPageRoute<void>(
            builder: (_) => const RegistrationChoiceScreen(),
          ),
        );
        return;
      }
      if (await _authService.validateSession(savedToken)) {
        final role = await _authService.fetchUserRole(savedToken);
        if (!mounted) return;
        Navigator.of(context).pushReplacement(
          MaterialPageRoute<void>(
            builder: widget.authenticatedHomeBuilder ??
                (_) => role == 'hospital'
                    ? HospitalMonitoringScreen(accessToken: savedToken)
                    : HomeScreen(
                        apiService: ApiService(accessToken: savedToken),
                      ),
          ),
        );
        return;
      }
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute<void>(builder: (_) => const AuthScreen()),
      );
    } on Exception catch (_) {
      if (!mounted) return;
      setState(() {
        _checkingSession = false;
        _restoreError =
            'Could not validate the saved session. Check your connection and retry.';
      });
    }
  }

  @override
  void dispose() {
    if (_ownsAuthService) _authService.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const PulseMark(size: 66),
            const SizedBox(height: 17),
            Text(
              'RescuePulse',
              style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                    color: RescueColors.text,
                    fontWeight: FontWeight.w700,
                    letterSpacing: -0.5,
                  ),
            ),
            const SizedBox(height: 5),
            Text(
              'AI  ·  EMERGENCY RESPONSE',
              style: Theme.of(context).textTheme.labelSmall?.copyWith(
                    color: RescueColors.secondaryText,
                    letterSpacing: 1.7,
                  ),
            ),
            if (!_checkingSession && _restoreError != null) ...[
              const SizedBox(height: 18),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 28),
                child: Text(
                  _restoreError!,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    color: RescueColors.amber,
                    fontSize: 12,
                  ),
                ),
              ),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: () {
                  setState(() {
                    _checkingSession = true;
                    _restoreError = null;
                  });
                  _restoreSession();
                },
                child: Text('Retry session check'),
              ),
              TextButton(
                onPressed: () => Navigator.of(context).pushReplacement(
                  MaterialPageRoute<void>(builder: (_) => const AuthScreen()),
                ),
                child: const Text('Continue to sign in'),
              ),
            ] else ...[
              const SizedBox(height: 18),
              const SizedBox(
                width: 22,
                height: 22,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
