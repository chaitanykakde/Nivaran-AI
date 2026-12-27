import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/widgets/landing/loading_skeleton.dart';

void main() {
  testWidgets(
      'skeleton respects reduced motion and keeps the reserved image size',
      (tester) async {
    await tester.pumpWidget(const MaterialApp(
        home: MediaQuery(
            data: MediaQueryData(disableAnimations: true),
            child: SizedBox(
                width: 400,
                height: 240,
                child: LoadingSkeleton(animate: true)))));
    await tester.pump();
    expect(tester.binding.transientCallbackCount, 0);
    expect(find.byIcon(Icons.image_outlined), findsOneWidget);
    final before = tester.getSize(find.byType(LoadingSkeleton));
    await tester.pump(const Duration(seconds: 2));
    expect(tester.getSize(find.byType(LoadingSkeleton)), before);
    expect(tester.takeException(), isNull);
  });
  testWidgets('short image skeleton fits a narrow banner without overflow',
      (tester) async {
    await tester.pumpWidget(const MaterialApp(
        home: Center(
            child:
                SizedBox(width: 236, height: 63, child: LoadingSkeleton()))));
    await tester.pump();
    expect(tester.takeException(), isNull);
  });
  testWidgets('shimmer settles instead of leaving a permanent ticker',
      (tester) async {
    await tester.pumpWidget(const MaterialApp(
        home: Center(
            child: SizedBox(
                width: 400,
                height: 240,
                child: LoadingSkeleton(animate: true)))));
    await tester.pump(const Duration(milliseconds: 300));
    expect(tester.binding.transientCallbackCount, greaterThan(0));
    await tester.pump(const Duration(seconds: 3));
    expect(tester.binding.transientCallbackCount, 0);
    expect(tester.takeException(), isNull);
  });
}
