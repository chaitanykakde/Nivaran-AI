import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_superadmin_web/main.dart';

void main() {
  testWidgets('superadmin login screen renders', (tester) async {
    await tester.pumpWidget(const SuperAdminApp());
    expect(find.text('Super Admin (read-only)'), findsOneWidget);
  });
}
