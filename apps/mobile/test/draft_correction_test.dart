import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'fakes.dart';
import 'intake_ui_test.dart' show controllerFor, pumpApp;

void main() {
  testWidgets(
      'Edit Details validates, cancels safely and updates the same draft before confirmation',
      (tester) async {
    final api = FakeApi(
        startHandler: (_) => session(
            status: 'AWAITING_CONFIRM',
            message: 'Review your report.',
            card: {'scrubbed_summary': 'Water leak at Ward 2'}),
        replyHandler: (_) => session(
            status: 'AWAITING_CONFIRM',
            message: 'The corrected draft is ready.',
            card: {'scrubbed_summary': 'Water leak at Ward 4'}));
    final controller = controllerFor(api);
    await pumpApp(tester, controller);
    await controller.sendText('Water leak at Ward 2');
    await tester.pumpAndSettle();
    final originalDraft = controller.draftId;
    await tester.ensureVisible(find.byKey(const Key('edit-details')));
    await tester.tap(find.byKey(const Key('edit-details')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('draft-correction-field')), findsOneWidget);
    await tester.tap(find.byKey(const Key('save-draft-correction')));
    await tester.pumpAndSettle();
    expect(find.text('Describe at least one correction.'), findsOneWidget);
    expect(api.replyCalls, 0);
    await tester.tap(find.byIcon(Icons.close).last);
    await tester.pumpAndSettle();
    expect(controller.draftId, originalDraft);
    expect(api.confirmCalls, 0);
    await tester.ensureVisible(find.byKey(const Key('edit-details')));
    await tester.tap(find.byKey(const Key('edit-details')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('draft-correction-field')),
        'The location should be Ward 4, not Ward 2.');
    await tester.tap(find.byKey(const Key('save-draft-correction')));
    await tester.pumpAndSettle();
    expect(api.lastText, 'The location should be Ward 4, not Ward 2.');
    expect(api.startCalls, 1);
    expect(api.replyCalls, 1);
    expect(api.confirmCalls, 0);
    expect(controller.draftId, originalDraft);
    expect(
        controller.session!.draftCard.scrubbedSummary, 'Water leak at Ward 4');
    expect(find.byKey(const Key('review-card')), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
