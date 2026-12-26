import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:nivaran_mobile/api/api_client.dart';
import 'package:nivaran_mobile/state/intake_controller.dart';

import 'fakes.dart';
import 'intake_ui_test.dart';

void main() {
  testWidgets('email sign-in displays owned cases and active disputes', (tester) async {
    final api = ApiClient(
      baseUrl: 'https://example.test',
      httpClient: MockClient((request) async {
        final body = switch (request.url.path) {
          '/api/citizen/login' => {'token': 'citizen-test-token', 'email': 'citizen@example.test'},
          '/api/citizen/grievances' => {
            'grievances': [
              {'grievance_id': 'GRV-2026-000001', 'status': 'DISPUTED', 'scrubbed_summary': 'Leaking pipe'},
              {'grievance_id': 'GRV-2026-000002', 'status': 'CLOSED', 'scrubbed_summary': 'Fixed streetlight'},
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
    final controller = IntakeController(api: api, speech: FakeSpeech(), receipts: memoryStore());
    await pumpApp(tester, controller);
    expect(find.text('Filing anonymously'), findsOneWidget);
    controller.selectTab(2);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).at(0), 'citizen@example.test');
    await tester.enterText(find.byType(TextField).at(1), 'Example123');
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(find.text('Open disputes'), findsOneWidget);
    expect(find.text('Leaking pipe'), findsOneWidget);
    expect(find.text('Fixed streetlight'), findsOneWidget);
    expect(controller.ownedCaseIds, {'GRV-2026-000001', 'GRV-2026-000002'});
    controller.selectTab(0);
    await tester.pumpAndSettle();
    await tester.tap(find.byType(SwitchListTile));
    expect(controller.isAnonymousReport, isTrue);
  });

  testWidgets('welcome screen renders hero without Live Mode', (tester) async {
    final controller = controllerFor(FakeApi());
    await pumpApp(tester, controller);
    expect(find.text('How can I help with your area today?'), findsOneWidget);
    expect(find.byKey(const Key('live-button')), findsNothing);
    expect(find.byKey(const Key('mic-button')), findsOneWidget);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
  });
}
