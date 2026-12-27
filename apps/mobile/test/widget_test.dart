import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:nivaran_mobile/api/api_client.dart';
import 'package:nivaran_mobile/main.dart';
import 'package:nivaran_mobile/state/citizen_session_store.dart';
import 'package:nivaran_mobile/state/intake_controller.dart';

import 'fakes.dart';
import 'intake_ui_test.dart';

void main() {
  testWidgets('email sign-in displays owned cases and active disputes',
      (tester) async {
    final api = ApiClient(
      baseUrl: 'https://example.test',
      httpClient: MockClient((request) async {
        final body = switch (request.url.path) {
          '/api/citizen/login' => {
              'token': 'citizen-test-token',
              'email': 'citizen@example.test'
            },
          '/api/citizen/grievances' => {
              'grievances': [
                {
                  'grievance_id': 'GRV-2026-000001',
                  'status': 'DISPUTED',
                  'scrubbed_summary': 'Leaking pipe'
                },
                {
                  'grievance_id': 'GRV-2026-000002',
                  'status': 'CLOSED',
                  'scrubbed_summary': 'Fixed streetlight'
                },
              ],
            },
          _ => {'departments': {}},
        };
        if (request.url.path == '/api/citizen/grievances') {
          expect(request.headers['authorization'], 'Bearer citizen-test-token');
        }
        return http.Response(jsonEncode(body), 200);
      }),
    );
    final sessions = MemoryCitizenSessionStore();
    final controller = IntakeController(
        api: api,
        speech: FakeSpeech(),
        receipts: memoryStore(),
        sessions: sessions)
      ..setLanguage('en');
    await pumpApp(tester, controller);
    expect(find.byKey(const Key('citizen-landing')), findsNothing);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
    await tester.tap(find.byKey(const Key('tab-account')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('send-button')), findsNothing);
    expect(find.byKey(const Key('tab-complaint')), findsOneWidget);
    expect(find.byKey(const Key('tab-track')), findsOneWidget);
    expect(find.byKey(const Key('tab-account')), findsOneWidget);
    await tester.enterText(
        find.byType(TextField).at(0), 'citizen@example.test');
    await tester.enterText(find.byType(TextField).at(1), 'Example123');
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(find.text('Open disputes'), findsOneWidget);
    expect(find.text('Leaking pipe'), findsOneWidget);
    expect(find.text('Fixed streetlight'), findsOneWidget);
    expect(controller.ownedCaseIds, {'GRV-2026-000001', 'GRV-2026-000002'});
    expect((await sessions.load())?.token, 'citizen-test-token');
    controller.selectTab(0);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('anonymous-report-toggle')), findsNothing);
    await tester.tap(find.byKey(const Key('tab-account')));
    await tester.pumpAndSettle();
    expect(find.text('File anonymously'), findsOneWidget);
    await tester.tap(find.byKey(const Key('anonymous-report-toggle')));
    await tester.pumpAndSettle();
    expect(controller.isAnonymousReport, isTrue);
  });

  testWidgets('saved login stays signed in after the app starts again',
      (tester) async {
    final sessions = MemoryCitizenSessionStore();
    await sessions.save(const CitizenSession(
      token: 'citizen-test-token',
      email: 'citizen@example.test',
    ));
    final api = ApiClient(
      baseUrl: 'https://example.test',
      httpClient: MockClient((request) async {
        if (request.url.path == '/api/citizen/me') {
          expect(request.headers['authorization'], 'Bearer citizen-test-token');
          return http.Response(
              jsonEncode({
                'email': 'citizen@example.test',
                'is_verified': false,
              }),
              200);
        }
        if (request.url.path == '/api/citizen/grievances') {
          expect(request.headers['authorization'], 'Bearer citizen-test-token');
          return http.Response(jsonEncode({'grievances': []}), 200);
        }
        return http.Response('{"departments": {}}', 200);
      }),
    );
    final controller = IntakeController(
        api: api,
        speech: FakeSpeech(),
        receipts: memoryStore(),
        sessions: sessions)
      ..setLanguage('en');
    await pumpApp(tester, controller);
    expect(controller.isSignedIn, isTrue);
    expect(find.text('My cases'), findsOneWidget);
    await tester.tap(find.byKey(const Key('tab-account')));
    await tester.pumpAndSettle();
    expect(find.text('citizen@example.test'), findsOneWidget);
    expect(find.text('Sign in'), findsNothing);

    await tester.tap(find.widgetWithText(TextButton, 'Sign out'));
    await tester.pumpAndSettle();
    expect(controller.isSignedIn, isFalse);
    expect(await sessions.load(), isNull);
  });

  testWidgets('expired saved login asks the citizen to sign in again',
      (tester) async {
    final sessions = MemoryCitizenSessionStore();
    await sessions.save(CitizenSession(
      token: 'expired-token',
      email: 'citizen@example.test',
      expiresAt: DateTime.now().toUtc().subtract(const Duration(minutes: 1)),
    ));
    final api = ApiClient(
      baseUrl: 'https://example.test',
      httpClient:
          MockClient((_) async => http.Response('{"departments": {}}', 200)),
    );
    final controller = IntakeController(
        api: api,
        speech: FakeSpeech(),
        receipts: memoryStore(),
        sessions: sessions)
      ..setLanguage('en');
    await pumpApp(tester, controller);
    expect(controller.isSignedIn, isFalse);
    expect(await sessions.load(), isNull);
    expect(find.text('Sign in'), findsOneWidget);
  });

  testWidgets('mobile splash stays briefly and then opens the complaint page',
      (tester) async {
    final controller = controllerFor(FakeApi());
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    await tester.pumpWidget(NivaranApp(
        controller: controller, useGoogleFonts: false, showSplash: true));
    await tester.pump();
    expect(find.byKey(const Key('mobile-splash')), findsOneWidget);
    expect(find.text('Nivaran'), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 1200));
    expect(find.byKey(const Key('mobile-splash')), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 1800));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('mobile-splash')), findsNothing);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
  });

  testWidgets('phone app opens the complaint composer directly',
      (tester) async {
    final api = ApiClient(
      baseUrl: 'https://example.test',
      httpClient:
          MockClient((_) async => http.Response('{"departments": {}}', 200)),
    );
    final controller = IntakeController(
        api: api, speech: FakeSpeech(), receipts: memoryStore())
      ..setLanguage('en');
    await pumpApp(tester, controller);
    expect(find.byKey(const Key('citizen-landing')), findsNothing);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
  });

  testWidgets('Hindi is the default language', (tester) async {
    final api = ApiClient(
      baseUrl: 'https://example.test',
      httpClient:
          MockClient((_) async => http.Response('{"departments": {}}', 200)),
    );
    final controller = IntakeController(
        api: api, speech: FakeSpeech(), receipts: memoryStore());
    await pumpApp(tester, controller);
    expect(controller.languageCode, 'hi');
    expect(find.text('निवारण सहायक'), findsOneWidget);
    expect(find.text('शिकायत'), findsOneWidget);
  });

  testWidgets('welcome screen renders hero without Live Mode', (tester) async {
    final controller = controllerFor(FakeApi());
    await pumpApp(tester, controller);
    expect(find.text('Nivaran assistant'), findsOneWidget);
    expect(
        find.text(
            'Tell me what happened. I can file the complaint and help you track it.'),
        findsOneWidget);
    expect(find.byKey(const Key('live-button')), findsNothing);
    expect(find.byKey(const Key('mic-button')), findsOneWidget);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
  });
  testWidgets('About opens the website landing page', (tester) async {
    final controller = controllerFor(FakeApi());
    await pumpApp(tester, controller);
    expect(find.byKey(const Key('citizen-landing')), findsNothing);
    await tester.tap(find.byKey(const Key('open-navigation')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('sidebar-about')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('citizen-landing')), findsOneWidget);
    expect(find.byKey(const Key('landing-back')), findsOneWidget);
    await tester.tap(find.byKey(const Key('landing-back')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('citizen-landing')), findsNothing);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
  });

  testWidgets('navigation stays closed until requested on desktop',
      (tester) async {
    tester.view.physicalSize = const Size(1280, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    final controller = controllerFor(FakeApi());
    await tester
        .pumpWidget(NivaranApp(
            controller: controller, useGoogleFonts: false, showSplash: false));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('sidebar-track')), findsNothing);
    await tester.tap(find.byKey(const Key('open-navigation')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('sidebar-track')), findsOneWidget);
    await tester.tap(find.byIcon(Icons.close));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('sidebar-track')), findsNothing);
  });
}
