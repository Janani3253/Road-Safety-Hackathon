import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/screens/welcome_screen.dart';

void main() {
  testWidgets('welcome preview wraps without horizontal overflow', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      const MaterialApp(home: WelcomeScreen()),
    );

    expect(
      find.text('Prototype detection · no automatic emergency calls'),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });
}
