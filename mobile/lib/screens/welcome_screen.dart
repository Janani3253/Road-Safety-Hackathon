import 'package:flutter/material.dart';

import '../core/theme.dart';
import '../widgets/pulse_mark.dart';
import 'registration_choice_screen.dart';

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(26, 22, 26, 24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  children: [
                    PulseMark(size: 36),
                    SizedBox(width: 11),
                    Expanded(
                      child: Text(
                        'RescuePulse AI',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 32),
                const _WelcomeIllustration(),
                const SizedBox(height: 34),
                Text(
                  'Help is closer\nthan ever.',
                  style: Theme.of(context).textTheme.displaySmall?.copyWith(
                        color: RescueColors.text,
                        height: 1.12,
                        fontSize: 38,
                        fontWeight: FontWeight.w700,
                        letterSpacing: -1.6,
                      ),
                ),
                const SizedBox(height: 15),
                const Text(
                  'A connected foundation for faster, coordinated emergency response.',
                  style: TextStyle(
                    color: RescueColors.secondaryText,
                    fontSize: 14,
                    height: 1.65,
                  ),
                ),
                const SizedBox(height: 25),
                const _PreviewTag(),
                const SizedBox(height: 32),
                SizedBox(
                  width: double.infinity,
                  height: 54,
                  child: FilledButton(
                    onPressed: () => Navigator.of(context).pushReplacement(
                      MaterialPageRoute<void>(
                        builder: (_) => const RegistrationChoiceScreen(),
                      ),
                    ),
                    child: const Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Flexible(
                          child: Text(
                            'Enter response center',
                            textAlign: TextAlign.center,
                          ),
                        ),
                        SizedBox(width: 9),
                        Icon(Icons.arrow_forward_rounded, size: 18),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 14),
                const Center(
                  child: Text(
                    'MOTION DETECTION PROTOTYPE  ·  PHASE 3',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      color: RescueColors.secondaryText,
                      fontSize: 9,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 1.35,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _WelcomeIllustration extends StatelessWidget {
  const _WelcomeIllustration();

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 184,
      width: double.infinity,
      decoration: BoxDecoration(
        border: Border.all(color: RescueColors.border),
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [RescueColors.safeBackground, Color(0xFFF0FDF4)],
        ),
      ),
      child: Stack(
        alignment: Alignment.center,
        children: [
          Container(
            width: 137,
            height: 137,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: const Color(0xFF86EFAC), width: 1),
            ),
          ),
          Container(
            width: 94,
            height: 94,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              border: Border.all(color: const Color(0xFF4ADE80), width: 1),
            ),
          ),
          Container(
            width: 54,
            height: 54,
            decoration: BoxDecoration(
              color: RescueColors.green.withValues(alpha: 0.1),
              shape: BoxShape.circle,
              border:
                  Border.all(color: RescueColors.green.withValues(alpha: 0.55)),
            ),
            child: const Icon(
              Icons.health_and_safety_rounded,
              color: RescueColors.green,
              size: 27,
            ),
          ),
          const Positioned(
            top: 27,
            right: 58,
            child: _SignalDot(color: Color(0xFF55D4A5)),
          ),
          const Positioned(
            bottom: 34,
            left: 67,
            child: _SignalDot(color: Color(0xFF2563EB)),
          ),
          const Positioned(
            right: 20,
            bottom: 19,
            child: Text(
              'CONNECTED RESPONSE',
              style: TextStyle(
                color: RescueColors.safeText,
                fontSize: 8,
                letterSpacing: 1.2,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _SignalDot extends StatelessWidget {
  const _SignalDot({required this.color});

  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        width: 9,
        height: 9,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: color,
          boxShadow: [
            BoxShadow(color: color.withValues(alpha: 0.35), blurRadius: 9)
          ],
        ),
      );
}

class _PreviewTag extends StatelessWidget {
  const _PreviewTag();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 8),
      decoration: BoxDecoration(
        color: RescueColors.safeBackground,
        border: Border.all(color: const Color(0xFFBBF7D0)),
        borderRadius: BorderRadius.circular(7),
      ),
      child: Row(
        children: [
          const Icon(Icons.info_outline_rounded,
              size: 14, color: RescueColors.safeText),
          const SizedBox(width: 7),
          const Expanded(
            child: Text(
              'Prototype detection · no automatic emergency calls',
              softWrap: true,
              style: TextStyle(color: RescueColors.safeText, fontSize: 10),
            ),
          ),
        ],
      ),
    );
  }
}
