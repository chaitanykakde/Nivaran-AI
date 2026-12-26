import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/api/models.dart';
import 'package:nivaran_mobile/main.dart';
import 'package:nivaran_mobile/state/intake_controller.dart';

import 'fakes.dart';

IntakeController controllerFor(FakeApi api, {FakeSpeech? speech}) {
  return IntakeController(
    api: api,
    speech: speech ?? FakeSpeech(),
    receipts: memoryStore(),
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

    // Sending needs Stop first; a second tap on Send must do nothing now.
    await tester.tap(find.byKey(const Key('send-button')), warnIfMissed: false);
    await tester.pump();
    expect(api.startCalls, 0);
    expect(controller.dictating, isTrue);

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
    expect(api.lastLanguage, 'mr', reason: 'the language heard, not the screen language');
  });

  testWidgets('dictation is added after typed text and can be discarded', (tester) async {
    final api = FakeApi();
    final controller = controllerFor(api, speech: FakeSpeech(transcript: 'पाणी येत नाही'));
    await pumpApp(tester, controller);
    controller.setComposer('Ward 4:');
    await controller.startDictation();
    expect(controller.composerText, 'Ward 4: पाणी येत नाही');
    await controller.cancelDictation();
    expect(controller.composerText, 'Ward 4:');
    await controller.startDictation();
    await controller.stopDictation();
    expect(controller.composerText, 'Ward 4: पाणी येत नाही');
    expect(api.startCalls, 0);
  });

  testWidgets('tracking page shows stages, times and the reason', (tester) async {
    final api = FakeApi()
      ..statusHandler = (id) => GrievanceStatus.fromJson({
            'grievance_id': id,
            'status': 'WAITING_ON_DEPT',
            'category_label': 'Pipeline leakage',
            'responsible_department_id': 'D002',
            'current_stage': 'inspection',
            'handled_by': 'AI',
            'department_reason_code': 'CATEGORY',
            'stages': [
              {'key': 'submitted', 'state': 'done', 'at': '2026-12-26T09:00:00'},
              {
                'key': 'inspection',
                'state': 'current',
                'at': '2026-12-26T14:45:00',
                'detail': 'in_progress',
              },
              {'key': 'closed', 'state': 'pending'},
            ],
          });
    await pumpApp(tester, controllerFor(api));
    await tester.tap(find.byKey(const Key('tab-track')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('composer-field')), findsNothing);
    await tester.enterText(find.byKey(const Key('track-field')), '#GRV-2026-000280');
    await tester.tap(find.byKey(const Key('track-lookup')));
    await tester.pumpAndSettle();
    expect(find.text('Site inspection'), findsNWidgets(2));
    expect(find.textContaining('In progress · since 26 Dec 2026, 2:45 PM'), findsOneWidget);
    expect(find.byKey(const Key('stage-closed-pending')), findsOneWidget);
    await tester.scrollUntilVisible(find.textContaining('AI agent is handling it'), 200,
        scrollable: find.byType(Scrollable).last);
    expect(find.textContaining('responsible for this type of complaint: Pipeline leakage'), findsOneWidget);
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

  testWidgets('Listening is shown only once the microphone is open', (tester) async {
    final speech = FakeSpeech()..opening = Completer<void>();
    final controller = controllerFor(FakeApi(), speech: speech);
    await pumpApp(tester, controller);
    await tester.tap(find.byKey(const Key('mic-button')));
    await tester.pump();
    expect(find.textContaining('Opening the microphone'), findsOneWidget);
    expect(find.byKey(const Key('stop-dictating')), findsNothing);
    speech.opening!.complete();
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 50));
    expect(find.byKey(const Key('stop-dictating')), findsOneWidget);
    await controller.cancelDictation();
    await tester.pump();
  });
}
