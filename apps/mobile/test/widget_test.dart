import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fakes.dart';
import 'intake_ui_test.dart';

void main() {
  testWidgets('welcome screen renders hero without Live Mode', (tester) async {
    final controller = controllerFor(FakeApi());
    await pumpApp(tester, controller);
    expect(find.text('How can I help with your area today?'), findsOneWidget);
    expect(find.byKey(const Key('live-button')), findsNothing);
    expect(find.byKey(const Key('mic-button')), findsOneWidget);
    expect(find.byKey(const Key('send-button')), findsOneWidget);
  });
}
