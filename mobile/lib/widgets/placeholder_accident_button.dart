import 'package:flutter/material.dart';

import '../core/theme.dart';

class PlaceholderAccidentButton extends StatelessWidget {
  const PlaceholderAccidentButton({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(17),
      decoration: BoxDecoration(
        color: RescueColors.white,
        border: Border.all(color: RescueColors.border),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        children: [
          Container(
            width: 48,
            height: 48,
            decoration: BoxDecoration(
              color: RescueColors.dangerBackground,
              borderRadius: BorderRadius.circular(14),
            ),
            child: const Icon(
              Icons.car_crash_outlined,
              color: RescueColors.red,
              size: 25,
            ),
          ),
          const SizedBox(height: 12),
          const Text(
            'Simulate an accident alert',
            style: TextStyle(
              color: RescueColors.text,
              fontSize: 14,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: 5),
          const Text(
            'Preview the interface response. This will not contact emergency services.',
            textAlign: TextAlign.center,
            style: TextStyle(
              color: RescueColors.secondaryText,
              fontSize: 10,
              height: 1.5,
            ),
          ),
          const SizedBox(height: 15),
          SizedBox(
            width: double.infinity,
            height: 45,
            child: FilledButton.icon(
              style: FilledButton.styleFrom(
                backgroundColor: RescueColors.red,
                foregroundColor: Colors.white,
              ),
              onPressed: () => _showPlaceholder(context),
              icon: const Icon(Icons.notifications_active_outlined, size: 17),
              label:
                  const Text('Preview alert', style: TextStyle(fontSize: 11)),
            ),
          ),
        ],
      ),
    );
  }

  void _showPlaceholder(BuildContext context) {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        icon: const Icon(
          Icons.info_outline_rounded,
          color: RescueColors.green,
          size: 30,
        ),
        title: const Text('Simulation only'),
        content: const Text(
          'This Phase 1 preview does not detect accidents or contact emergency services. No alert was sent.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Understood'),
          ),
        ],
      ),
    );
  }
}
