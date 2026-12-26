import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_officer_web/api.dart';

void main() {
  test('server UTC times are shown in local time', () {
    final local = DateTime.utc(2026, 12, 29, 8, 5, 9).toLocal();
    final hh = local.hour.toString().padLeft(2, '0');
    final mm = local.minute.toString().padLeft(2, '0');
    expect(shortTime('2026-12-29T08:05:09.549255+00:00'), endsWith('$hh:$mm'));
    expect(shortTime(null), '—');
    expect(shortTime('soon'), 'soon');
  });
}
