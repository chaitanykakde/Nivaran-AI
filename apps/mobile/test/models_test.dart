import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:nivaran_mobile/api/models.dart';
import 'package:nivaran_mobile/speech/wav.dart';

void main() {
  test('parses goal-agent confirmation fields', () {
    final resp = DraftSessionResponse.fromJson({
      'draft_id': 'd1',
      'status': 'AWAITING_CONFIRM',
      'needs_location_triage': true,
      'is_compound': true,
      'intent': 'NEW_GRIEVANCE',
      'privacy_mode': 'MASKED_RELAY',
      'citizen_message': 'Please review.',
      'draft_card': {
        'category_id': 'C017',
        'anon_relay_token': 'ANON-1',
        'secondary_category_ids': ['C026'],
        'is_compound': true,
      },
    });
    expect(resp.showConfirmCard, isTrue);
    expect(resp.showPrivacyShield, isTrue);
    expect(resp.needsLocationTriage, isTrue);
    expect(resp.draftCard.secondaryCategoryIds, ['C026']);
  });

  test('resolution feedback hides the confirmation card', () {
    final resp = DraftSessionResponse.fromJson({
      'draft_id': 'd1',
      'status': 'AWAITING_CONFIRM',
      'intent': 'RESOLUTION_FEEDBACK',
      'citizen_message': 'Thanks, noted.',
    });
    expect(resp.showConfirmCard, isFalse);
  });

  test('parses a transient Google address suggestion', () {
    final resp = DraftSessionResponse.fromJson({
      'draft_id': 'd1',
      'status': 'NEEDS_INFO',
      'google_address_suggestion': 'Test Road, Nanded, Maharashtra',
      'missing_required_fields': ['location_spot'],
      'ui_actions': [
        {'type': 'REQUEST_LOCATION', 'allow_manual': true},
      ],
      'draft_card': {
        'broad_location_taluka': 'Nanded',
        'address_from_gps': false,
      },
    });
    expect(resp.googleAddressSuggestion, 'Test Road, Nanded, Maharashtra');
    expect(resp.draftCard.address, isNull);
    expect(resp.shouldConfirmLocationDetails, isTrue);
  });

  test('normalizes public grievance ids', () {
    expect(normalizeGrievanceId('#GRV-2026-000171'), 'GRV-2026-000171');
    expect(normalizeGrievanceId('2026-000171'), 'GRV-2026-000171');
  });

  test('wav wrapper writes a RIFF header', () {
    final wav = wrapPcm16Wav(Uint8List.fromList([0, 0, 1, 0]));
    expect(String.fromCharCodes(wav.sublist(0, 4)), 'RIFF');
    expect(String.fromCharCodes(wav.sublist(8, 12)), 'WAVE');
  });
}
