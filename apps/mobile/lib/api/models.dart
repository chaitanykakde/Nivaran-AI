/// Typed models for the live Nivaran intake, speech, and public track APIs.
library;

import '../config.dart';

enum DraftStatus {
  draft,
  needsInfo,
  awaitingConfirm,
  submitted,
  expired,
  unknown;

  static DraftStatus fromApi(String? raw) {
    switch (raw) {
      case 'DRAFT':
        return DraftStatus.draft;
      case 'NEEDS_INFO':
        return DraftStatus.needsInfo;
      case 'AWAITING_CONFIRM':
        return DraftStatus.awaitingConfirm;
      case 'SUBMITTED':
        return DraftStatus.submitted;
      case 'EXPIRED':
        return DraftStatus.expired;
      default:
        return DraftStatus.unknown;
    }
  }
}

class DraftCard {
  const DraftCard({
    this.categoryId,
    this.categoryLabel,
    this.responsibleDepartmentId,
    this.broadLocationTaluka,
    this.broadLocationLocality,
    this.urgency,
    this.privacyMode,
    this.anonRelayToken,
    this.scrubbedSummary,
    this.detectedLanguage,
    this.isCompound = false,
    this.secondaryCategoryIds = const [],
  });

  final String? categoryId;
  final String? categoryLabel;
  final String? responsibleDepartmentId;
  final String? broadLocationTaluka;
  final String? broadLocationLocality;
  final String? urgency;
  final String? privacyMode;
  final String? anonRelayToken;
  final String? scrubbedSummary;
  final String? detectedLanguage;
  final bool isCompound;
  final List<String> secondaryCategoryIds;

  factory DraftCard.fromJson(Map<String, dynamic> json) {
    return DraftCard(
      categoryId: json['category_id'] as String?,
      categoryLabel: json['category_label'] as String?,
      responsibleDepartmentId: json['responsible_department_id'] as String?,
      broadLocationTaluka: json['broad_location_taluka'] as String?,
      broadLocationLocality: json['broad_location_locality'] as String?,
      urgency: json['urgency'] as String?,
      privacyMode: json['privacy_mode'] as String?,
      anonRelayToken: json['anon_relay_token'] as String?,
      scrubbedSummary: json['scrubbed_summary'] as String?,
      detectedLanguage: json['detected_language'] as String?,
      isCompound: json['is_compound'] as bool? ?? false,
      secondaryCategoryIds: _stringList(json['secondary_category_ids']),
    );
  }

  bool get isSensitiveCategory =>
      categoryId != null && AppConfig.sensitiveCategories.contains(categoryId);
}

class DraftSessionResponse {
  const DraftSessionResponse({
    required this.draftId,
    required this.status,
    required this.loopRound,
    required this.draftCard,
    required this.questions,
    required this.missingRequiredFields,
    this.streamToken,
    this.expiresAt,
    this.detectedLanguage,
    this.privacyMode,
    this.needsLocationTriage = false,
    this.isCompound = false,
    this.intent,
    this.citizenMessage,
    this.fallbackReason,
  });

  final String draftId;
  final DraftStatus status;
  final int loopRound;
  final String? streamToken;
  final DraftCard draftCard;
  final List<String> questions;
  final List<String> missingRequiredFields;
  final DateTime? expiresAt;
  final String? detectedLanguage;
  final String? privacyMode;
  final bool needsLocationTriage;
  final bool isCompound;
  final String? intent;
  final String? citizenMessage;
  final String? fallbackReason;

  factory DraftSessionResponse.fromJson(Map<String, dynamic> json) {
    return DraftSessionResponse(
      draftId: json['draft_id'] as String? ?? '',
      status: DraftStatus.fromApi(json['status'] as String?),
      loopRound: (json['loop_round'] as num?)?.toInt() ?? 0,
      streamToken: json['stream_token'] as String?,
      draftCard: json['draft_card'] is Map<String, dynamic>
          ? DraftCard.fromJson(json['draft_card'] as Map<String, dynamic>)
          : const DraftCard(),
      questions: _stringList(json['questions']),
      missingRequiredFields: _stringList(json['missing_required_fields']),
      expiresAt: _parseDate(json['expires_at']),
      detectedLanguage: json['detected_language'] as String?,
      privacyMode: json['privacy_mode'] as String?,
      needsLocationTriage: json['needs_location_triage'] as bool? ?? false,
      isCompound: json['is_compound'] as bool? ??
          (json['draft_card'] is Map &&
              (json['draft_card'] as Map)['is_compound'] == true),
      intent: json['intent'] as String?,
      citizenMessage: json['citizen_message'] as String?,
      fallbackReason: json['fallback_reason'] as String?,
    );
  }

  String get agentText {
    final msg = (citizenMessage ?? '').trim();
    if (msg.isNotEmpty) return msg;
    if (questions.isNotEmpty) return questions.join('\n');
    return '';
  }

  bool get isConversationalOnly {
    const skip = {
      'RESOLUTION_FEEDBACK',
      'STATUS_INQUIRY',
      'UNCLEAR_OR_NON_CIVIC',
      'OTHER',
    };
    return skip.contains(intent);
  }

  bool get showConfirmCard =>
      status == DraftStatus.awaitingConfirm && !isConversationalOnly;

  String? get effectivePrivacy => privacyMode ?? draftCard.privacyMode;

  bool get showPrivacyShield {
    final mode = effectivePrivacy;
    return mode == 'MASKED_RELAY' || draftCard.isSensitiveCategory;
  }

  String get languageBadge {
    final code = (detectedLanguage ?? draftCard.detectedLanguage ?? 'en').toLowerCase();
    if (code.startsWith('hi')) return 'HI';
    if (code.startsWith('mr')) return 'MR';
    return 'EN';
  }

  String capturedChip() {
    final parts = <String>[
      if ((draftCard.categoryLabel ?? '').isNotEmpty) draftCard.categoryLabel!,
      if ((draftCard.broadLocationLocality ?? '').isNotEmpty)
        draftCard.broadLocationLocality!,
      if ((draftCard.broadLocationTaluka ?? '').isNotEmpty)
        draftCard.broadLocationTaluka!,
    ];
    return parts.join(' • ');
  }
}

class ConfirmCommitResponse {
  const ConfirmCommitResponse({
    required this.grievanceId,
    required this.status,
    required this.receiptToken,
    this.submittedAt,
    this.privacyMode,
    this.citizenMessage,
  });

  final String grievanceId;
  final String status;
  final String receiptToken;
  final DateTime? submittedAt;
  final String? privacyMode;
  final String? citizenMessage;

  factory ConfirmCommitResponse.fromJson(Map<String, dynamic> json) {
    return ConfirmCommitResponse(
      grievanceId: json['grievance_id'] as String? ?? '',
      status: json['status'] as String? ?? 'SUBMITTED',
      receiptToken: json['receipt_token'] as String? ?? '',
      submittedAt: _parseDate(json['submitted_at']),
      privacyMode: json['privacy_mode'] as String?,
      citizenMessage: json['citizen_message'] as String?,
    );
  }

  String get displayId {
    final id = grievanceId.startsWith('#') ? grievanceId.substring(1) : grievanceId;
    return '#$id';
  }
}

class GrievanceStatus {
  const GrievanceStatus({
    required this.grievanceId,
    required this.status,
    this.categoryId,
    this.categoryLabel,
    this.responsibleDepartmentId,
    this.broadLocationTaluka,
    this.priority,
    this.scrubbedSummary,
    this.submittedAt,
  });

  final String grievanceId;
  final String status;
  final String? categoryId;
  final String? categoryLabel;
  final String? responsibleDepartmentId;
  final String? broadLocationTaluka;
  final String? priority;
  final String? scrubbedSummary;
  final DateTime? submittedAt;

  factory GrievanceStatus.fromJson(Map<String, dynamic> json) {
    return GrievanceStatus(
      grievanceId: json['grievance_id'] as String? ?? '',
      status: json['status'] as String? ?? 'SUBMITTED',
      categoryId: json['category_id'] as String?,
      categoryLabel: json['category_label'] as String?,
      responsibleDepartmentId: json['responsible_department_id'] as String?,
      broadLocationTaluka: json['broad_location_taluka'] as String?,
      priority: json['priority'] as String?,
      scrubbedSummary: json['scrubbed_summary'] as String?,
      submittedAt: _parseDate(json['submitted_at']),
    );
  }

  bool get canFeedback =>
      status == 'RESOLVED' ||
      status == 'RESOLVED_PENDING_ACK' ||
      status == 'PARTIALLY_RESOLVED';
}

class SpeechTranscript {
  const SpeechTranscript({required this.transcript, required this.language});

  final String transcript;
  final String language;

  factory SpeechTranscript.fromJson(Map<String, dynamic> json) {
    final lang = (json['language'] as String? ?? 'en').toLowerCase();
    return SpeechTranscript(
      transcript: (json['transcript'] as String? ?? '').trim(),
      language: (lang == 'hi' || lang == 'mr' || lang == 'en') ? lang : 'en',
    );
  }
}

class SavedReceipt {
  const SavedReceipt({
    required this.grievanceId,
    required this.receiptToken,
    this.categoryLabel,
    this.status = 'SUBMITTED',
    this.privacyMode,
    this.anonRelayToken,
  });

  final String grievanceId;
  final String receiptToken;
  final String? categoryLabel;
  final String status;
  final String? privacyMode;
  final String? anonRelayToken;

  Map<String, dynamic> toJson() => {
        'grievance_id': grievanceId,
        'receipt_token': receiptToken,
        'category_label': categoryLabel,
        'status': status,
        'privacy_mode': privacyMode,
        'anon_relay_token': anonRelayToken,
      };

  factory SavedReceipt.fromJson(Map<String, dynamic> json) {
    return SavedReceipt(
      grievanceId: json['grievance_id'] as String? ?? '',
      receiptToken: json['receipt_token'] as String? ?? '',
      categoryLabel: json['category_label'] as String?,
      status: json['status'] as String? ?? 'SUBMITTED',
      privacyMode: json['privacy_mode'] as String?,
      anonRelayToken: json['anon_relay_token'] as String?,
    );
  }
}

class ChatTurn {
  ChatTurn({
    required this.text,
    required this.fromUser,
    this.languageBadge,
    this.pending = false,
  });

  final String text;
  final bool fromUser;
  final String? languageBadge;
  final bool pending;
}

List<String> _stringList(dynamic value) {
  if (value is List) {
    return value.map((e) => e.toString()).toList();
  }
  return const [];
}

DateTime? _parseDate(dynamic value) {
  if (value is String && value.isNotEmpty) {
    return DateTime.tryParse(value);
  }
  return null;
}

String normalizeGrievanceId(String raw) {
  var id = raw.trim().toUpperCase();
  if (id.startsWith('#')) id = id.substring(1);
  if (id.startsWith('GRV')) return id;
  if (RegExp(r'^\d{4}-\d{6}$').hasMatch(id)) return 'GRV-$id';
  return id;
}

String departmentLabel(String? id, [Map<String, String>? live]) {
  if (id == null || id.isEmpty) return '—';
  final name = live?[id] ?? AppConfig.departmentNames[id];
  if (name == null) return id;
  return '$id $name';
}
