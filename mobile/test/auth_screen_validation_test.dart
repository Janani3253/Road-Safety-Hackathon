import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/screens/auth_screen.dart';

void main() {
  testWidgets(
      'registration rejects oversized passwords and invalid emergency phones',
      (tester) async {
    await tester.pumpWidget(const MaterialApp(home: AuthScreen()));
    await tester.tap(find.text('First time here? Create an account'));
    await tester.pumpAndSettle();

    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), 'Alex Example');
    await tester.enterText(fields.at(1), '+14155552671');
    await tester.enterText(fields.at(2), 'alex@example.com');
    await tester.enterText(
      fields.at(3),
      'StrongPass1!${List.filled(64, 'x').join()}',
    );
    await tester.enterText(fields.at(4), 'Casey Example');
    await tester.enterText(fields.at(5), '555');

    await tester.ensureVisible(find.text('Register and sign in'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Register and sign in'));
    await tester.pumpAndSettle();

    expect(find.textContaining('72 UTF-8 bytes'), findsOneWidget);
    expect(find.textContaining('international format'), findsOneWidget);
  });
}
