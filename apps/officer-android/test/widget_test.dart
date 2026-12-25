import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_officer/main.dart';

void main() {
  testWidgets('officer login screen renders', (tester) async {
    await tester.pumpWidget(const OfficerApp());
    expect(find.text('Officer sign in'), findsOneWidget);
    expect(find.text('Sign in'), findsOneWidget);
  });
}
