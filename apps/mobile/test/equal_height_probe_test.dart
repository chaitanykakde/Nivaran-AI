import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/screens/citizen_landing_page.dart';
import 'package:nivaran_mobile/theme.dart';

import 'fakes.dart';
import 'intake_ui_test.dart' show controllerFor;

void main() {
  testWidgets('journey cards at 1190', (tester) async {
    tester.view.physicalSize = const Size(1190, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    final controller = controllerFor(FakeApi());
    await tester.pumpWidget(MaterialApp(
        theme: AppTheme.light(useGoogleFonts: true),
        home: CitizenLandingPage(
            controller: controller,
            onSignIn: () {},
            onAnonymous: () {},
            onTrack: () {})));
    await tester.pumpAndSettle();
    for (var i = 0; i < 5; i++) {
      final size = tester.getSize(find.byKey(ValueKey('journey-card-$i')));
      // ignore: avoid_print
      print('card $i $size');
    }
    expect(tester.takeException(), isNull);
    controller.dispose();
  });
}
