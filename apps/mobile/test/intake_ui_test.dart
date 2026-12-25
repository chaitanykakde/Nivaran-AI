import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/main.dart';
import 'package:nivaran_mobile/state/intake_controller.dart';

import 'fakes.dart';

IntakeController controllerFor(FakeApi api, {FakeSpeech? speech}) {
  return IntakeController(
    api: api,
    speech: speech ?? FakeSpeech(),
    receipts: memoryStore(),
    tts: FakeTts(),
  );
}

Future<void> pumpApp(WidgetTester tester, IntakeController controller) async {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  await tester.pumpWidget(NivaranApp(controller: controller, useGoogleFonts: false));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('Mode 1 dictation stops without auto-sending and keeps text editable',
      (tester) async {
    final api = FakeApi();
    final speech = FakeSpeech();
    final controller = controllerFor(api, speech: speech);
    await pumpApp(tester, controller);

    await tester.tap(find.byKey(const Key('mic-button')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.byKey(const Key('dictation-strip')), findsOneWidget);
    expect(find.textContaining('Shivaji Chowk'), findsWidgets);

    await tester.tap(find.byKey(const Key('stop-dictating')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));

    expect(api.startCalls, 0);
    expect(controller.composerText, contains('Shivaji Chowk'));
    expect(find.byKey(const Key('composer-field')), findsOneWidget);
    expect(find.textContaining('Review or edit your text'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('composer-field')), 'Edited leak report near Nanded');
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('send-button')));
    await tester.tap(find.byKey(const Key('send-button')));
    await tester.pumpAndSettle();
    expect(api.startCalls, 1);
    expect(api.lastText, 'Edited leak report near Nanded');
  });

  testWidgets('confirmation card renders triage, compound, and privacy variants',
      (tester) async {
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'AWAITING_CONFIRM',
        message: 'Please review the draft.',
        needsLocationTriage: true,
        isCompound: true,
        privacyMode: 'MASKED_RELAY',
        card: {
          'category_id': 'C017',
          'category_label': 'Women safety',
          'responsible_department_id': 'D020',
          'broad_location_taluka': null,
          'broad_location_locality': 'Shivaji Chowk',
          'urgency': 'HIGH',
          'privacy_mode': 'MASKED_RELAY',
          'anon_relay_token': 'ANON-7492',
          'is_compound': true,
          'secondary_category_ids': ['C026'],
        },
      ),
    );
    final controller = controllerFor(api);
    await pumpApp(tester, controller);
    await tester.enterText(find.byKey(const Key('composer-field')), 'confidential report');
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('send-button')));
    await tester.tap(find.byKey(const Key('send-button')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('review-card')), findsOneWidget);
    expect(find.byKey(const Key('triage-badge')), findsOneWidget);
    expect(find.byKey(const Key('compound-badge')), findsOneWidget);
    expect(find.byKey(const Key('privacy-shield')), findsOneWidget);
    expect(find.textContaining('ANON-7492'), findsOneWidget);
  });

  testWidgets('RESOLUTION_FEEDBACK does not show a confirmation card', (tester) async {
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'NEEDS_INFO',
        message: 'Glad the water is restored. I will not file a new complaint.',
        intent: 'RESOLUTION_FEEDBACK',
      ),
    );
    final controller = controllerFor(api);
    await pumpApp(tester, controller);
    await tester.enterText(find.byKey(const Key('composer-field')), 'water restored');
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('send-button')));
    await tester.tap(find.byKey(const Key('send-button')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('review-card')), findsNothing);
    expect(find.textContaining('Glad the water is restored'), findsOneWidget);
  });

  testWidgets('Mode 2 switch to chat preserves draft_id and transcript', (tester) async {
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'NEEDS_INFO',
        message: 'Which landmark?',
      ),
    );
    final controller = controllerFor(api);
    await pumpApp(tester, controller);
    await controller.startLive();
    await tester.pump();
    expect(controller.liveMode, isTrue);
    await controller.sendText('pipeline leak at Shivaji Chowk', fromLive: true);
    await tester.pump();
    expect(controller.draftId, 'draft-1');
    await tester.tap(find.byKey(const Key('switch-to-chat')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(controller.liveMode, isFalse);
    expect(controller.draftId, 'draft-1');
    expect(find.textContaining('pipeline leak at Shivaji Chowk'), findsOneWidget);
    expect(find.textContaining('Which landmark?'), findsOneWidget);
  });

  testWidgets('receipt copy and Track #GRV lookup work', (tester) async {
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'AWAITING_CONFIRM',
        message: 'Please review.',
      ),
    );
    final controller = controllerFor(api);
    await pumpApp(tester, controller);
    await tester.enterText(
      find.byKey(const Key('composer-field')),
      'Water leak at Shivaji Chowk Nanded',
    );
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('send-button')));
    await tester.tap(find.byKey(const Key('send-button')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('confirm-submit')), findsOneWidget);
    await tester.tap(find.byKey(const Key('confirm-submit')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('receipt-card')), findsOneWidget);
    expect(find.text('#GRV-2026-000171'), findsOneWidget);

    await tester.ensureVisible(find.byKey(const Key('copy-receipt')));
    await tester.tap(find.byKey(const Key('copy-receipt')));
    await tester.pump();
    expect(find.byKey(const Key('copy-done')), findsOneWidget);

    await tester.tap(find.byKey(const Key('receipt-track')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('track-result')), findsOneWidget);
    expect(find.textContaining('IN_REVIEW'), findsWidgets);
  });
}
