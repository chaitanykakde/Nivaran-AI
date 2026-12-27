import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/widgets/landing/lazy_asset_image.dart';

void main() {
  testWidgets(
      'defers offscreen asset, preserves layout, and retains loaded image on return scroll',
      (tester) async {
    final scroll = ScrollController();
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                controller: scroll,
                child: const Column(children: [
                  SizedBox(height: 1600),
                  SizedBox(
                      width: 400,
                      height: 240,
                      child: LazyAssetImage('assets/impact-drain.jpg'))
                ])))));
    await tester.pumpAndSettle();
    expect(find.byType(Image), findsNothing);
    final before = tester.getSize(find.byType(LazyAssetImage));
    scroll.jumpTo(1400);
    await tester.pumpAndSettle();
    expect(find.byType(Image), findsOneWidget);
    expect(tester.getSize(find.byType(LazyAssetImage)), before);
    final loaded = tester.element(find.byType(Image));
    scroll.jumpTo(0);
    await tester.pumpAndSettle();
    expect(tester.element(find.byType(Image)), same(loaded));
    await tester.pumpWidget(const SizedBox());
    scroll.dispose();
    expect(tester.takeException(), isNull);
  });

  testWidgets('rechecks visibility when the viewport expands', (tester) async {
    tester.view.physicalSize = const Size(600, 600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    await tester.pumpWidget(const MaterialApp(
        home: Scaffold(
            body: SingleChildScrollView(
                child: Column(children: [
      SizedBox(height: 1000),
      SizedBox(
          width: 400,
          height: 240,
          child: LazyAssetImage('assets/impact-road.jpg'))
    ])))));
    await tester.pumpAndSettle();
    expect(find.byType(Image), findsNothing);
    tester.view.physicalSize = const Size(600, 1300);
    await tester.pumpAndSettle();
    expect(find.byType(Image), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
