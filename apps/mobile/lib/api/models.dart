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
    this.address,
    this.addressFromGps = false,
    this.nearbyLandmark,
    this.latitude,
    this.longitude,
    this.locationSource,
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
  final String? address;
  final bool addressFromGps;
  final String? nearbyLandmark;
  final double? latitude;
  final double? longitude;
  final String? locationSource;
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
      address: json['address'] as String?,
      addressFromGps: json['address_from_gps'] as bool? ?? false,
      nearbyLandmark: json['nearby_landmark'] as String?,
      latitude: (json['latitude'] as num?)?.toDouble(),
      longitude: (json['longitude'] as num?)?.toDouble(),
      locationSource: json['location_source'] as String?,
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

/// Policy definitions are server-owned; native clients transport answers as JSON.
class PolicyFieldDefinition {
  const PolicyFieldDefinition({
    required this.fieldId,
    required this.prompt,
    required this.type,
    this.constraint = '',
  });

  final String fieldId;
  final String prompt;
  final String type;
  final String constraint;

  factory PolicyFieldDefinition.fromJson(Map<String, dynamic> json) =>
      PolicyFieldDefinition(
        fieldId: json['field_id'] as String,
        prompt: json['prompt'] as String,
        type: json['type'] as String,
        constraint: json['constraint'] as String? ?? '',
      );
}

class PolicyFieldError {
  const PolicyFieldError({required this.fieldId, required this.code});

  final String fieldId;
  final String code;

  factory PolicyFieldError.fromJson(Map<String, dynamic> json) =>
      PolicyFieldError(
        fieldId: json['field_id'] as String,
        code: json['code'] as String,
      );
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
    this.uiActions = const [],
    this.attachments = const [],
    this.googleAddressSuggestion,
    this.policyVersion,
    this.fieldDefinitions = const [],
    this.policyAnswers = const {},
    this.fieldErrors = const [],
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
  final List<Map<String, dynamic>> uiActions;
  final List<DraftAttachment> attachments;
  final String? policyVersion;
  final List<PolicyFieldDefinition> fieldDefinitions;
  final Map<String, dynamic> policyAnswers;
  final List<PolicyFieldError> fieldErrors;

  /// Transient Google Maps street address. Display only; never stored.
  final String? googleAddressSuggestion;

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
      uiActions: _mapList(json['ui_actions']),
      attachments: _attachmentList(json['attachments']),
      googleAddressSuggestion: json['google_address_suggestion'] as String?,
      policyVersion: json['policy_version'] as String?,
      fieldDefinitions: _mapList(json['field_definitions'])
          .map(PolicyFieldDefinition.fromJson).toList(),
      policyAnswers: Map<String, dynamic>.from(
        json['policy_answers'] as Map? ?? const {},
      ),
      fieldErrors: _mapList(json['field_errors'])
          .map(PolicyFieldError.fromJson).toList(),
    );
  }

  bool get wantsLocation =>
      uiActions.any((action) => action['type'] == 'REQUEST_LOCATION');

  bool get wantsImages =>
      uiActions.any((action) => action['type'] == 'REQUEST_IMAGES');

  bool get missingExactPlace =>
      missingRequiredFields.contains('location_spot') ||
      missingRequiredFields.contains('broad_location_locality');

  bool get allowsManualLocation {
    for (final action in uiActions) {
      if (action['type'] == 'REQUEST_LOCATION') {
        return action['allow_manual'] != false;
      }
    }
    return false;
  }

  /// After a GPS pin, the citizen still has to confirm an address or landmark.
  bool get shouldConfirmLocationDetails =>
      wantsLocation &&
      allowsManualLocation &&
      (draftCard.broadLocationTaluka ?? '').trim().isNotEmpty &&
      missingExactPlace;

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
      'OUT_OF_JURISDICTION',
      'OUT_OF_SCOPE',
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
    this.policyVersion,
  });

  final String grievanceId;
  final String status;
  final String receiptToken;
  final DateTime? submittedAt;
  final String? privacyMode;
  final String? citizenMessage;
  final String? policyVersion;

  factory ConfirmCommitResponse.fromJson(Map<String, dynamic> json) {
    return ConfirmCommitResponse(
      grievanceId: json['grievance_id'] as String? ?? '',
      status: json['status'] as String? ?? 'SUBMITTED',
      receiptToken: json['receipt_token'] as String? ?? '',
      submittedAt: _parseDate(json['submitted_at']),
      privacyMode: json['privacy_mode'] as String?,
      citizenMessage: json['citizen_message'] as String?,
      policyVersion: json['policy_version'] as String?,
    );
  }

  String get displayId {
    final id = grievanceId.startsWith('#') ? grievanceId.substring(1) : grievanceId;
    return '#$id';
  }
}

class ResolutionPhoto {
  const ResolutionPhoto({
    required this.id,
    required this.previewUrl,
    required this.mimeType,
    required this.sizeBytes,
    this.caption,
    this.uploadedAt,
  });

  final String id;
  final String previewUrl;
  final String mimeType;
  final int sizeBytes;
  final String? caption;
  final DateTime? uploadedAt;

  factory ResolutionPhoto.fromJson(Map<String, dynamic> json) {
    return ResolutionPhoto(
      id: json['id'] as String? ?? '',
      previewUrl: json['preview_url'] as String? ?? '',
      mimeType: json['mime_type'] as String? ?? 'image/png',
      sizeBytes: (json['size_bytes'] as num?)?.toInt() ?? 0,
      caption: json['caption'] as String?,
      uploadedAt: _parseDate(json['uploaded_at']),
    );
  }
}

/// One step of a case, as shown to the citizen and the department alike.
class CaseStage {
  const CaseStage({required this.key, required this.state, this.at, this.dueAt, this.detail});

  final String key;

  /// done | current | pending
  final String state;
  final DateTime? at;
  final DateTime? dueAt;
  final String? detail;

  factory CaseStage.fromJson(Map<String, dynamic> json) => CaseStage(
        key: json['key'] as String? ?? '',
        state: json['state'] as String? ?? 'pending',
        at: _parseDate(json['at']),
        dueAt: _parseDate(json['due_at']),
        detail: json['detail'] as String?,
      );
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
    this.resolutionText,
    this.disputeCount = 0,
    this.proofPhotoRequired = false,
    this.routingLane,
    this.solverPath,
    this.incidentCode,
    this.resolutionPhotos = const [],
    this.currentStage,
    this.stages = const [],
    this.expectedBy,
    this.lastUpdateAt,
    this.handledBy,
    this.handlingReasonCode,
    this.departmentReasonCode,
    this.policyVersion,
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
  final String? resolutionText;
  final int disputeCount;
  final bool proofPhotoRequired;
  final String? routingLane;
  final String? solverPath;
  final String? incidentCode;
  final List<ResolutionPhoto> resolutionPhotos;
  final String? currentStage;
  final List<CaseStage> stages;
  final DateTime? expectedBy;
  final DateTime? lastUpdateAt;
  final String? handledBy;
  final String? handlingReasonCode;
  final String? departmentReasonCode;
  final String? policyVersion;

  factory GrievanceStatus.fromJson(Map<String, dynamic> json) {
    final rawPhotos = json['resolution_photos'];
    final photos = <ResolutionPhoto>[];
    if (rawPhotos is List) {
      for (final item in rawPhotos) {
        if (item is Map<String, dynamic>) {
          photos.add(ResolutionPhoto.fromJson(item));
        } else if (item is Map) {
          photos.add(ResolutionPhoto.fromJson(Map<String, dynamic>.from(item)));
        }
      }
    }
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
      resolutionText: json['resolution_text'] as String?,
      disputeCount: (json['dispute_count'] as num?)?.toInt() ?? 0,
      proofPhotoRequired: json['proof_photo_required'] as bool? ?? false,
      routingLane: json['routing_lane'] as String?,
      solverPath: json['solver_path'] as String?,
      incidentCode: json['incident_code'] as String?,
      resolutionPhotos: photos,
      currentStage: json['current_stage'] as String?,
      stages: [
        for (final item in (json['stages'] as List? ?? const []))
          CaseStage.fromJson(Map<String, dynamic>.from(item as Map)),
      ],
      expectedBy: _parseDate(json['expected_by']),
      lastUpdateAt: _parseDate(json['last_update_at']),
      handledBy: json['handled_by'] as String?,
      handlingReasonCode: json['handling_reason_code'] as String?,
      departmentReasonCode: json['department_reason_code'] as String?,
      policyVersion: json['policy_version'] as String?,
    );
  }

  bool get canDispute => disputeCount == 0 || resolutionPhotos.isEmpty;

  bool get canFeedback =>
      (status == 'CLOSED' && canDispute) ||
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

class DraftAttachment {
  const DraftAttachment({
    required this.id,
    required this.previewUrl,
    this.mimeType,
  });

  final String id;
  final String previewUrl;
  final String? mimeType;

  factory DraftAttachment.fromJson(Map<String, dynamic> json) {
    return DraftAttachment(
      id: json['id'] as String? ?? '',
      previewUrl: json['preview_url'] as String? ?? '',
      mimeType: json['mime_type'] as String?,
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

List<Map<String, dynamic>> _mapList(dynamic value) {
  if (value is! List) return const [];
  return value
      .whereType<Map>()
      .map((item) => Map<String, dynamic>.from(item))
      .toList();
}

List<DraftAttachment> _attachmentList(dynamic value) {
  if (value is! List) return const [];
  return value
      .whereType<Map>()
      .map((item) => DraftAttachment.fromJson(Map<String, dynamic>.from(item)))
      .toList();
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
  if (RegExp(r'^\d{1,6}$').hasMatch(id)) {
    return 'GRV-${DateTime.now().year}-${id.padLeft(6, '0')}';
  }
  return id;
}

String departmentLabel(String? id, [Map<String, String>? live]) {
  if (id == null || id.isEmpty) return '—';
  final name = live?[id] ?? AppConfig.departmentNames[id];
  if (name == null) return id;
  return '$id $name';
}
