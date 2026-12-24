/// Typed, null-safe models mirroring the Nivaran AI intake API contract.
///
/// Only fields the client consumes are modelled; unknown fields are ignored on
/// decode so the app stays forward-compatible with server additions.
library;

/// Draft lifecycle status returned by the intake session endpoints.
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

/// The agent's current understanding of the grievance.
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
    );
  }

  /// True when the server forced a masked/anonymous relay (sensitive category
  /// or explicit privacy request), i.e. the citizen's identity is hidden.
  bool get isPrivate =>
      privacyMode == 'MASKED_RELAY' || privacyMode == 'ANONYMOUS';
}

/// Response of `/start`, `/reply` and `/edit`.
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
  });

  final String draftId;
  final DraftStatus status;
  final int loopRound;

  /// Returned ONLY by `/start`. Kept in memory for the life of the session and
  /// never persisted to disk.
  final String? streamToken;

  final DraftCard draftCard;
  final List<String> questions;
  final List<String> missingRequiredFields;
  final DateTime? expiresAt;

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
    );
  }

  bool get needsTaluka =>
      missingRequiredFields.contains('broad_location_taluka');
}

/// Response of `/confirm`.
class ConfirmCommitResponse {
  const ConfirmCommitResponse({
    required this.grievanceId,
    required this.status,
    required this.receiptToken,
    this.submittedAt,
  });

  final String grievanceId;
  final String status;

  /// Shown ONCE; required for guest Confirm/Dispute feedback.
  final String receiptToken;
  final DateTime? submittedAt;

  factory ConfirmCommitResponse.fromJson(Map<String, dynamic> json) {
    return ConfirmCommitResponse(
      grievanceId: json['grievance_id'] as String? ?? '',
      status: json['status'] as String? ?? 'SUBMITTED',
      receiptToken: json['receipt_token'] as String? ?? '',
      submittedAt: _parseDate(json['submitted_at']),
    );
  }
}

/// Response of `GET /api/grievances/{id}`.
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
}

/// A category reference entry from `GET /api/reference/categories`.
class CategoryRef {
  const CategoryRef({
    required this.categoryId,
    required this.label,
    required this.sensitive,
  });

  final String categoryId;
  final String label;
  final bool sensitive;

  factory CategoryRef.fromJson(Map<String, dynamic> json) {
    return CategoryRef(
      categoryId: json['category_id'] as String? ?? '',
      label: json['label'] as String? ?? '',
      sensitive: json['sensitive'] as bool? ?? false,
    );
  }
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
