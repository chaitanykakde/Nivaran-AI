import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/location/location_capture.dart';
import 'package:nivaran_mobile/media/image_capture.dart';
import 'package:nivaran_mobile/screens/intake_shell.dart';
import 'package:nivaran_mobile/state/intake_controller.dart';
import 'package:provider/provider.dart';

import 'fakes.dart';

final _samplePng = Uint8List.fromList([
  0x89,
  0x50,
  0x4E,
  0x47,
  0x0D,
  0x0A,
  0x1A,
  0x0A,
  0x00,
  0x00,
  0x00,
  0x0D,
  0x49,
  0x48,
  0x44,
  0x52,
]);

Widget _wrap(IntakeController controller) {
  return ChangeNotifierProvider<IntakeController>.value(
    value: controller,
    child: const MaterialApp(home: IntakeShell()),
  );
}

void main() {
  testWidgets(
      'Share Current Location works and handles permission denial cleanly',
      (tester) async {
    final location = FakeLocationCapture(
      error:
          const LocationCaptureException(LocationCaptureError.permissionDenied),
    );
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'NEEDS_INFO',
        message: 'Are you at the spot right now?',
        uiActions: const [
          {'type': 'REQUEST_LOCATION', 'reason': 'need spot'},
        ],
      ),
      locationHandler: (lat, lng) => session(
        status: 'NEEDS_INFO',
        message: 'Location saved (Nanded). Would you like to attach photos?',
        uiActions: const [
          {'type': 'REQUEST_IMAGES', 'optional': true, 'max_files': 3},
        ],
      ),
    );
    final controller = IntakeController(
      api: api,
      speech: FakeSpeech(),
      receipts: memoryStore(),
      locationCapture: location,
      imageCapture: FakeImageCapture(),
    )..setLanguage('en');

    await tester.pumpWidget(_wrap(controller));
    await controller.sendText('water pipe leaking in nanded');
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('share-location')), findsOneWidget);

    // 1. Denied permission -> shows actionable status banner, stays usable
    await tester.tap(find.byKey(const Key('share-location')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('status-banner')), findsOneWidget);
    expect(api.locationCalls, 0);

    // 2. Permission granted -> posts GPS and advances to optional photo card
    location.error = null;
    await tester.tap(find.byKey(const Key('share-location')));
    await tester.pumpAndSettle();
    expect(api.locationCalls, 1);
    expect(find.byKey(const Key('image-action-card')), findsOneWidget);
  });

  testWidgets(
      'Multi-photo attach, remove, and Continue to Review work end-to-end',
      (tester) async {
    final attached = <Map<String, dynamic>>[];
    var nextId = 1;
    final images = FakeImageCapture(
      galleryPhotos: [
        PickedPhoto(
            bytes: _samplePng, filename: 'a.png', mimeType: 'image/png'),
        PickedPhoto(
            bytes: _samplePng, filename: 'b.png', mimeType: 'image/png'),
      ],
    );
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'NEEDS_INFO',
        message: 'Would you like to attach photos?',
        uiActions: const [
          {'type': 'REQUEST_IMAGES', 'optional': true, 'max_files': 3},
        ],
      ),
      uploadHandler: (_, __, ___) {
        final id = 'att-${nextId++}';
        attached.add({
          'id': id,
          'preview_url': '/api/attachments/$id',
          'mime_type': 'image/png'
        });
        return session(
          status: 'NEEDS_INFO',
          message: 'Would you like to attach photos?',
          uiActions: const [
            {'type': 'REQUEST_IMAGES', 'optional': true, 'max_files': 3},
          ],
          attachments: List<Map<String, dynamic>>.from(attached),
        );
      },
      deleteAttachmentHandler: (id) {
        attached.removeWhere((e) => e['id'] == id);
        return session(
          status: 'NEEDS_INFO',
          message: 'Would you like to attach photos?',
          uiActions: const [
            {'type': 'REQUEST_IMAGES', 'optional': true, 'max_files': 3},
          ],
          attachments: List<Map<String, dynamic>>.from(attached),
        );
      },
      finishAttachmentsHandler: () => session(
        status: 'AWAITING_CONFIRM',
        message: 'Everything is ready. Tap Confirm to submit.',
        attachments: List<Map<String, dynamic>>.from(attached),
      ),
    );
    final controller = IntakeController(
      api: api,
      speech: FakeSpeech(),
      receipts: memoryStore(),
      locationCapture: FakeLocationCapture(),
      imageCapture: images,
    )..setLanguage('en');

    await tester.pumpWidget(_wrap(controller));
    await controller.sendText('pipe leak at nanded bus stand');
    await tester.pumpAndSettle();

    // Attach 2 photos in a single pick
    await tester.tap(find.byKey(const Key('attach-photo')));
    await tester.pumpAndSettle();
    expect(api.uploadCalls, 2);
    expect(find.text('Attached Photos (2/3)'), findsOneWidget);
    expect(find.byKey(const Key('continue-review')), findsOneWidget);

    // Delete 1st photo
    await tester.tap(find.byKey(const Key('remove-photo-att-1')));
    await tester.pumpAndSettle();
    expect(api.deleteAttachmentCalls, 1);
    expect(find.text('Attached Photos (1/3)'), findsOneWidget);

    // Tap Continue to Review -> ConfirmCard renders
    await tester.tap(find.byKey(const Key('continue-review')));
    await tester.pumpAndSettle();
    expect(api.finishAttachmentsCalls, 1);
    expect(find.byKey(const Key('review-card')), findsOneWidget);
    expect(find.byKey(const Key('image-action-card')), findsNothing);
  });

  testWidgets(
      'OUT_OF_JURISDICTION and OUT_OF_SCOPE hide confirm and tool cards',
      (tester) async {
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'NEEDS_INFO',
        intent: 'OUT_OF_JURISDICTION',
        message:
            'Nivaran-AI only serves Nanded district. Please use Aaple Sarkar.',
        card: const {},
      ),
    );
    final controller = IntakeController(
      api: api,
      speech: FakeSpeech(),
      receipts: memoryStore(),
      locationCapture: FakeLocationCapture(),
      imageCapture: FakeImageCapture(),
    )..setLanguage('en');

    await tester.pumpWidget(_wrap(controller));
    await controller.sendText('pothole in pune');
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('review-card')), findsNothing);
    expect(find.byKey(const Key('share-location')), findsNothing);
    expect(find.byKey(const Key('image-action-card')), findsNothing);
  });

  testWidgets(
      'location and photo actions stay available while the agent is speaking',
      (tester) async {
    final tts = FakeTts()..delay = const Duration(seconds: 3);
    final images = FakeImageCapture(
      galleryPhotos: [
        PickedPhoto(
            bytes: _samplePng, filename: 'a.png', mimeType: 'image/png'),
      ],
    );
    final api = FakeApi(
      startHandler: (_) => session(
        status: 'NEEDS_INFO',
        message: 'Are you at the spot right now?',
        uiActions: const [
          {'type': 'REQUEST_LOCATION', 'reason': 'need spot'},
        ],
      ),
      locationHandler: (_, __) => session(
        status: 'NEEDS_INFO',
        message: 'Location saved. Would you like to attach photos?',
        uiActions: const [
          {'type': 'REQUEST_IMAGES', 'optional': true, 'max_files': 3},
        ],
      ),
      uploadHandler: (_, __, ___) => session(
        status: 'NEEDS_INFO',
        message: 'Location saved. Would you like to attach photos?',
        uiActions: const [
          {'type': 'REQUEST_IMAGES', 'optional': true, 'max_files': 3},
        ],
        attachments: const [
          {
            'id': 'att-1',
            'preview_url': '/api/attachments/att-1',
            'mime_type': 'image/png',
          },
        ],
      ),
    );
    final controller = IntakeController(
      api: api,
      speech: FakeSpeech(),
      receipts: memoryStore(),
      locationCapture: FakeLocationCapture(),
      imageCapture: images,
      tts: tts,
    )..setLanguage('en');

    await tester.pumpWidget(_wrap(controller));
    final asking = controller.sendText('pipe leak at nanded bus stand');
    await tester.pump();
    await tester.pump();
    expect(controller.agentSpeaking, isTrue);
    expect(controller.busy, isFalse);
    final locationButton =
        tester.widget<FilledButton>(find.byKey(const Key('share-location')));
    expect(locationButton.onPressed, isNotNull);

    await tester.tap(find.byKey(const Key('share-location')));
    await tester.pump();
    await tester.pump();
    expect(api.locationCalls, 1);
    expect(controller.agentSpeaking, isTrue);
    final photoButton =
        tester.widget<FilledButton>(find.byKey(const Key('attach-photo')));
    expect(photoButton.onPressed, isNotNull);

    await tester.tap(find.byKey(const Key('attach-photo')));
    await tester.pump();
    await tester.pump();
    expect(api.uploadCalls, 1);

    await tester.pump(const Duration(seconds: 3));
    await asking;
    await tester.pump(const Duration(seconds: 3));
  });
}
