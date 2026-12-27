import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/screens/citizen_landing_page.dart';
import 'package:nivaran_mobile/theme.dart';
import 'package:nivaran_mobile/widgets/landing/civic_impact_sections.dart';
import 'package:nivaran_mobile/widgets/landing/impact_content.dart';

import 'fakes.dart';
import 'intake_ui_test.dart' show controllerFor;

Future<void> capture(WidgetTester tester, String name) async {
  if (!const bool.fromEnvironment('LANDING_SCREENSHOTS')) return;
  final boundary = tester.renderObject<RenderRepaintBoundary>(
      find.byKey(const Key('landing-preview')));
  await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: 1);
    final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
    await File('/private/tmp/$name.png')
        .writeAsBytes(bytes!.buffer.asUint8List());
    image.dispose();
  });
}

void main() {
  testWidgets(
      'comparison slider reveals the paired view with accessible controls',
      (tester) async {
    await tester.pumpWidget(MaterialApp(
        theme: AppTheme.light(useGoogleFonts: false),
        home: Scaffold(
            body: SizedBox(
                width: 500,
                child: BeforeAfterComparison(
                    story: civicStories.first, language: 'en')))));
    await tester.pumpAndSettle();
    final slider = find.byKey(const Key('compare-road'));
    expect(tester.widget<Slider>(slider).value, .5);
    final imageBounds =
        tester.getRect(find.byKey(const Key('compare-image-road')));
    expect(imageBounds.contains(tester.getCenter(slider)), isTrue);
    expect(imageBounds.contains(tester.getCenter(find.text('Drag to compare'))),
        isTrue);
    await tester.drag(slider, const Offset(100, 0));
    await tester.pumpAndSettle();
    expect(tester.widget<Slider>(slider).value, greaterThan(.5));
    expect(find.text('Before'), findsOneWidget);
    expect(find.text('After'), findsOneWidget);
    expect(find.text('Illustrative scenario'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  for (final (width, language) in [
    (390.0, 'en'),
    (1280.0, 'en'),
    (390.0, 'mr'),
    (320.0, 'hi')
  ]) {
    testWidgets(
        'landing comparisons, municipal attribution and entry actions at $width $language',
        (tester) async {
      tester.view.physicalSize = Size(width, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      final controller = controllerFor(FakeApi())..setLanguage(language);
      var signIns = 0;
      var anonymousEntries = 0;
      var trackingEntries = 0;
      await tester.pumpWidget(MaterialApp(
          theme: AppTheme.light(useGoogleFonts: false),
          home: RepaintBoundary(
              key: const Key('landing-preview'),
              child: CitizenLandingPage(
                  controller: controller,
                  onSignIn: () => signIns++,
                  onAnonymous: () => anonymousEntries++,
                  onTrack: () => trackingEntries++))));
      await tester.pumpAndSettle();
      await capture(tester, 'landing-${width.toInt()}-$language-top');
      expect(find.byType(BeforeAfterComparison), findsNWidgets(5));
      expect(find.text('ChatGPT'), findsOneWidget);
      expect(find.textContaining('Nivaran-AI'), findsNothing);
      expect(find.text('Nanded City Municipal Corporation'), findsOneWidget);
      expect(find.text(landingWords['illustration']!.inLanguage(language)),
          findsOneWidget);
      await tester.ensureVisible(find.byKey(const Key('citizen-sign-in')));
      await tester.tap(find.byKey(const Key('citizen-sign-in')));
      expect(signIns, 1);
      await tester.ensureVisible(find.byKey(const Key('continue-anonymously')));
      await tester.tap(find.byKey(const Key('continue-anonymously')));
      expect(anonymousEntries, 1);
      await tester.ensureVisible(find.byKey(const Key('track-grievance-cta')));
      await tester.tap(find.byKey(const Key('track-grievance-cta')));
      expect(trackingEntries, 1);
      expect(find.textContaining('Waghala'), findsNothing);
      await tester.ensureVisible(find.byKey(const ValueKey('impact-drain')));
      await tester.pumpAndSettle();
      await capture(tester, 'landing-${width.toInt()}-$language-drain');
      expect(tester.takeException(), isNull);
      controller.dispose();
    });
  }
}
