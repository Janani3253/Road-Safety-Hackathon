import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:rescuelpulse_ai/models/victim_assessment_input.dart';
import 'package:rescuelpulse_ai/screens/victim_assessment_screen.dart';

void main() {
  testWidgets('shows derived unknown count and submits observations',
      (tester) async {
    tester.view.physicalSize = const Size(900, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    VictimAssessmentInput? submitted;
    await tester.pumpWidget(
      MaterialApp(
        home: VictimAssessmentScreen(
          incidentId: 27,
          onSubmit: (assessment) async {
            submitted = assessment;
          },
        ),
      ),
    );

    await tester.enterText(find.byType(TextFormField).at(0), '3');
    await tester.enterText(find.byType(TextFormField).at(1), '1');
    await tester.enterText(find.byType(TextFormField).at(2), '1');
    await tester.pump();

    expect(find.text('Unknown or not yet assessed: 1'), findsOneWidget);

    await tester.ensureVisible(find.text('Save assessment'));
    await tester.tap(find.text('Save assessment'));
    await tester.pumpAndSettle();

    expect(submitted?.totalVictimCount, 3);
    expect(submitted?.consciousVictimCount, 1);
    expect(submitted?.unconsciousVictimCount, 1);
    expect(submitted?.unknownVictimCount, 1);
  });

  testWidgets('rejects conscious and unconscious counts above total',
      (tester) async {
    tester.view.physicalSize = const Size(900, 1800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    var submitCount = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: VictimAssessmentScreen(
          incidentId: 27,
          onSubmit: (_) async {
            submitCount++;
          },
        ),
      ),
    );

    await tester.enterText(find.byType(TextFormField).at(0), '1');
    await tester.enterText(find.byType(TextFormField).at(1), '2');
    await tester.ensureVisible(find.text('Save assessment'));
    await tester.tap(find.text('Save assessment'));
    await tester.pumpAndSettle();

    expect(find.text('Known counts cannot exceed the total.'), findsWidgets);
    expect(submitCount, 0);
  });
}
