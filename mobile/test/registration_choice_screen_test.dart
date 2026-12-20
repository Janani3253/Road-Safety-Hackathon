import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/screens/registration_choice_screen.dart';

void main() {
  testWidgets('registration choice opens the hospital pending-review form',
      (tester) async {
    await tester.pumpWidget(
      const MaterialApp(home: RegistrationChoiceScreen()),
    );

    expect(find.text('Register as User'), findsOneWidget);
    expect(find.text('Register as Hospital'), findsOneWidget);

    await tester.tap(find.text('Register as Hospital'));
    await tester.pumpAndSettle();

    expect(find.text('Hospital registration'), findsOneWidget);
    expect(find.text('Apply for hospital access'), findsOneWidget);
    expect(find.text('Hospital name'), findsOneWidget);
  });
}
