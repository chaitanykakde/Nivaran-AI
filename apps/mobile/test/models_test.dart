import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/api/models.dart';

void main() {
  group('DraftSessionResponse', () {
    test('parses a NEEDS_INFO response with missing taluka', () {
      final json = {
        'draft_id': 'draft_123',
        'status': 'NEEDS_INFO',
        'loop_round': 1,
        'stream_token': 'tok_abc',
        'draft_card': {
          'category_id': 'C001',
          'category_label': 'Roads — Potholes',
          'urgency': 'HIGH',
          'privacy_mode': 'ANONYMOUS',
        },
        'questions': ['Which taluka is this in?'],
        'missing_required_fields': ['broad_location_taluka'],
        'expires_at': '2026-12-24T10:00:00Z',
      };

      final resp = DraftSessionResponse.fromJson(json);

      expect(resp.draftId, 'draft_123');
      expect(resp.status, DraftStatus.needsInfo);
      expect(resp.streamToken, 'tok_abc');
      expect(resp.needsTaluka, isTrue);
      expect(resp.questions.single, contains('taluka'));
      expect(resp.draftCard.categoryId, 'C001');
      expect(resp.expiresAt, isNotNull);
    });

    test('tolerates missing optional fields', () {
      final resp = DraftSessionResponse.fromJson({
        'draft_id': 'd',
        'status': 'AWAITING_CONFIRM',
      });
      expect(resp.status, DraftStatus.awaitingConfirm);
      expect(resp.questions, isEmpty);
      expect(resp.streamToken, isNull);
      expect(resp.needsTaluka, isFalse);
    });
  });

  group('ConfirmCommitResponse', () {
    test('parses a committed grievance', () {
      final resp = ConfirmCommitResponse.fromJson({
        'grievance_id': 'GRV-2026-000104',
        'status': 'SUBMITTED',
        'receipt_token': 'rcpt_xyz',
        'submitted_at': '2026-12-24T09:30:00Z',
      });
      expect(resp.grievanceId, 'GRV-2026-000104');
      expect(resp.receiptToken, 'rcpt_xyz');
      expect(resp.submittedAt, isNotNull);
    });
  });

  group('GrievanceStatus', () {
    test('parses a lookup response', () {
      final g = GrievanceStatus.fromJson({
        'grievance_id': 'GRV-2026-000104',
        'status': 'IN_REVIEW',
        'category_label': 'Water Supply — Pipeline leakage',
        'priority': 'MEDIUM',
      });
      expect(g.status, 'IN_REVIEW');
      expect(g.priority, 'MEDIUM');
    });
  });
}
