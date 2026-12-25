import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_officer_web/main.dart';

void main() {
  testWidgets('officer web login screen renders', (tester) async {
    await tester.pumpWidget(const OfficerApp());
    expect(find.text('Officer / Admin sign in'), findsOneWidget);
  });
}
