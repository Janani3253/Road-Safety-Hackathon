import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/widgets/placeholder_accident_button.dart';

void main() {
  testWidgets('simulation button clearly states no emergency alert is sent',
      (tester) async {
    await tester.pumpWidget(
      const TestApp(child: PlaceholderAccidentButton()),
    );

    await tester.tap(find.text('Preview alert'));
    await tester.pumpAndSettle();

    expect(find.text('Simulation only'), findsOneWidget);
    expect(find.textContaining('No alert was sent.'), findsOneWidget);
  });
}

class TestApp extends StatelessWidget {
  const TestApp({required this.child, super.key});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      theme: ThemeData(useMaterial3: true),
      home: Scaffold(body: child),
    );
  }
}
