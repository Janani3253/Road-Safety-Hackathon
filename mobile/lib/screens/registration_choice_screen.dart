import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../widgets/pulse_mark.dart';
import 'auth_screen.dart';
import 'hospital_registration_screen.dart';

class RegistrationChoiceScreen extends StatelessWidget {
  const RegistrationChoiceScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Get started')),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(24),
            children: [
              const PulseMark(size: 44),
              const SizedBox(height: 24),
              Text(
                'Welcome to RescuePulse-AI',
                style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                      color: RescueColors.text,
                      fontWeight: FontWeight.w700,
                    ),
              ),
              const SizedBox(height: 8),
              const Text(
                'How would you like to register?',
                style: TextStyle(color: RescueColors.secondaryText),
              ),
              const SizedBox(height: 24),
              _ChoiceCard(
                icon: Icons.person_outline_rounded,
                title: 'Register as User',
                detail: 'Create a personal response-center account.',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => const AuthScreen(initialRegistering: true),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              _ChoiceCard(
                icon: Icons.local_hospital_outlined,
                title: 'Register as Hospital',
                detail:
                    'Submit a hospital application for administrator review.',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => const HospitalRegistrationScreen(),
                  ),
                ),
              ),
              const SizedBox(height: 20),
              OutlinedButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(builder: (_) => const AuthScreen()),
                ),
                child: const Text('Already have an account? Sign in'),
              ),
              const SizedBox(height: 14),
              const Text(
                'Hospital access is not available until an administrator '
                'verifies and approves the application.',
                textAlign: TextAlign.center,
                style: TextStyle(
                  color: RescueColors.secondaryText,
                  fontSize: 12,
                  height: 1.5,
                ),
              ),
            ],
          ),
        ),
      );
}

class _ChoiceCard extends StatelessWidget {
  const _ChoiceCard({
    required this.icon,
    required this.title,
    required this.detail,
    required this.onTap,
  });

  final IconData icon;
  final String title;
  final String detail;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Card(
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Row(
              children: [
                Icon(icon, size: 28, color: RescueColors.green),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(
                          color: RescueColors.text,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        detail,
                        style: const TextStyle(
                          color: RescueColors.secondaryText,
                          fontSize: 12,
                        ),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.arrow_forward_ios_rounded, size: 16),
              ],
            ),
          ),
        ),
      );
}
