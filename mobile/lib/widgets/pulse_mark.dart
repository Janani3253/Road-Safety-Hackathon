import 'package:flutter/material.dart';

import '../core/theme.dart';

class PulseMark extends StatelessWidget {
  const PulseMark({super.key, required this.size});

  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(size * .29),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [RescueColors.green, Color(0xFF15803D)],
        ),
        boxShadow: [
          BoxShadow(
            color: RescueColors.green.withValues(alpha: .2),
            blurRadius: 14,
            offset: const Offset(0, 5),
          ),
        ],
      ),
      child: Icon(Icons.add_rounded, size: size * .72, color: Colors.white),
    );
  }
}
