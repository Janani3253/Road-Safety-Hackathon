import 'package:flutter/material.dart';

import 'theme.dart';
import '../screens/splash_screen.dart';

class RescuePulseApp extends StatelessWidget {
  const RescuePulseApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'RescuePulse AI',
      debugShowCheckedModeBanner: false,
      theme: buildRescueTheme(),
      home: const SplashScreen(),
    );
  }
}
