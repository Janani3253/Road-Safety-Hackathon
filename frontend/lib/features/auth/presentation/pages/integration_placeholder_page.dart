import 'package:flutter/material.dart';

class IntegrationPlaceholderPage extends StatelessWidget {
  const IntegrationPlaceholderPage({super.key, required this.feature});

  final String feature;

  static const _titles = {
    'sos': 'SOS emergency reporting',
    'accident-detection': 'Accident detection',
    'emergency-contacts': 'Emergency contacts',
    'first-aid': 'First aid information',
    'anonymous-report': 'Anonymous incident reporting',
    'incident-status': 'Incident status tracking',
  };

  @override
  Widget build(BuildContext context) {
    final title = _titles[feature] ?? 'Emergency feature';
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(
                Icons.info_outline,
                size: 56,
                color: Color(0xFFB71C1C),
              ),
              const SizedBox(height: 16),
              Text(
                'Integration required',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 8),
              Text(
                '$title is not connected. No request has been sent. '
                'The backend contract needs to define this feature before it can be enabled.',
                textAlign: TextAlign.center,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
