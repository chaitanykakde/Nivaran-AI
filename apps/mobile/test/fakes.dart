import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:nivaran_mobile/api/api_client.dart';
import 'package:nivaran_mobile/api/models.dart';
import 'package:nivaran_mobile/location/location_capture.dart';
import 'package:nivaran_mobile/media/image_capture.dart';
import 'package:nivaran_mobile/speech/speech_capture.dart';
import 'package:nivaran_mobile/state/receipt_store.dart';

class FakeApi implements NivaranApi {
  FakeApi({
    this.startHandler,
    this.replyHandler,
    this.confirmHandler,
    this.statusHandler,
    this.locationHandler,
    this.uploadHandler,
    this.deleteAttachmentHandler,
    this.finishAttachmentsHandler,
    this.editHandler,
    this.locationReviewHandler,
    this.talukas = const ['Nanded', 'Degloor'],
  });

  String? lastLanguage;
  int startCalls = 0;
  int replyCalls = 0;
  int confirmCalls = 0;
  int locationCalls = 0;
  int uploadCalls = 0;
  int deleteAttachmentCalls = 0;
  int finishAttachmentsCalls = 0;
  int editCalls = 0;
  int locationReviewCalls = 0;
  Map<String, dynamic>? lastEdit;
  String? lastText;
  DraftSessionResponse Function(String text)? startHandler;
  DraftSessionResponse Function(String text)? replyHandler;
  ConfirmCommitResponse Function()? confirmHandler;
  GrievanceStatus Function(String id)? statusHandler;
  DraftSessionResponse Function(double lat, double lng)? locationHandler;
  DraftSessionResponse Function(Map<String, dynamic> changes)? editHandler;
  DraftSessionResponse Function()? locationReviewHandler;
  List<String> talukas;
  List<String>? streamChunks;
  Duration streamGap = Duration.zero;
  DraftSessionResponse Function(
      Uint8List bytes, String filename, String mimeType)? uploadHandler;
  DraftSessionResponse Function(String attachmentId)? deleteAttachmentHandler;
  DraftSessionResponse Function()? finishAttachmentsHandler;
  ApiException? nextError;

  @override
  String get baseUrl => 'https://example.test';

  @override
  String newMessageId() => 'msg-1';

  @override
  void close() {}

  @override
  Future<DraftSessionResponse> startSession({
    required String text,
    required String languageCode,
    bool privacyRequested = false,
  }) async {
    lastLanguage = languageCode;
    startCalls++;
    lastText = text;
    if (nextError != null) throw nextError!;
    return startHandler?.call(text) ??
        session(
          status: 'NEEDS_INFO',
          message: 'Which taluka is this in?',
        );
  }

  @override
  Future<DraftSessionResponse> reply({
    required String draftId,
    required String streamToken,
    required String text,
  }) async {
    replyCalls++;
    lastText = text;
    if (nextError != null) throw nextError!;
    return replyHandler?.call(text) ??
        session(status: 'AWAITING_CONFIRM', message: 'Please review.');
  }

  @override
  Future<DraftSessionResponse> streamChat({
    required String text,
    required String languageCode,
    bool privacyRequested = false,
    String? draftId,
    String? streamToken,
    void Function(String text)? onDelta,
    void Function(String stage)? onProgress,
  }) async {
    onProgress?.call('reading');
    final resp = draftId == null || streamToken == null
        ? await startSession(
            text: text,
            languageCode: languageCode,
            privacyRequested: privacyRequested,
          )
        : await reply(draftId: draftId, streamToken: streamToken, text: text);
    final replyText = resp.agentText;
    final chunks = streamChunks ??
        (replyText.isEmpty ? const <String>[] : <String>[replyText]);
    for (final chunk in chunks) {
      if (chunk.isEmpty) continue;
      onDelta?.call(chunk);
      if (streamGap > Duration.zero) await Future<void>.delayed(streamGap);
    }
    return resp;
  }

  @override
  Future<ConfirmCommitResponse> confirm({
    required String draftId,
    required String streamToken,
  }) async {
    confirmCalls++;
    return confirmHandler?.call() ??
        ConfirmCommitResponse.fromJson({
          'grievance_id': 'GRV-2026-000171',
          'status': 'SUBMITTED',
          'receipt_token': 'rcpt-1',
          'submitted_at': '2026-12-26T00:00:00Z',
        });
  }

  @override
  Future<DraftSessionResponse> shareLocation({
    required String draftId,
    required String streamToken,
    required double latitude,
    required double longitude,
    double? accuracyMeters,
  }) async {
    locationCalls++;
    return locationHandler?.call(latitude, longitude) ??
        session(status: 'NEEDS_INFO', message: 'Location received.');
  }

  @override
  Future<DraftSessionResponse> editDraft({
    required String draftId,
    required String streamToken,
    required Map<String, dynamic> changes,
  }) async {
    editCalls++;
    lastEdit = Map<String, dynamic>.from(changes);
    if (nextError != null) throw nextError!;
    return editHandler?.call(changes) ??
        session(status: 'AWAITING_CONFIRM', message: 'Please review.');
  }

  @override
  Future<DraftSessionResponse> requestLocationReview({
    required String draftId,
    required String streamToken,
  }) async {
    locationReviewCalls++;
    if (nextError != null) throw nextError!;
    return locationReviewHandler?.call() ??
        session(
          status: 'AWAITING_CONFIRM',
          message: 'An officer will confirm the location.',
          needsLocationTriage: true,
        );
  }

  @override
  Future<List<String>> getTalukas() async => List<String>.from(talukas);

  @override
  Future<DraftSessionResponse> uploadAttachment({
    required String draftId,
    required String streamToken,
    required Uint8List bytes,
    required String filename,
    required String mimeType,
  }) async {
    uploadCalls++;
    return uploadHandler?.call(bytes, filename, mimeType) ??
        session(status: 'NEEDS_INFO', message: 'Photo attached.');
  }

  @override
  Future<DraftSessionResponse> skipAttachments({
    required String draftId,
    required String streamToken,
  }) async {
    return session(status: 'AWAITING_CONFIRM', message: 'Please review.');
  }

  @override
  Future<DraftSessionResponse> finishAttachments({
    required String draftId,
    required String streamToken,
  }) async {
    finishAttachmentsCalls++;
    return finishAttachmentsHandler?.call() ??
        session(status: 'AWAITING_CONFIRM', message: 'Please review.');
  }

  @override
  Future<DraftSessionResponse> deleteAttachment({
    required String draftId,
    required String streamToken,
    required String attachmentId,
  }) async {
    deleteAttachmentCalls++;
    return deleteAttachmentHandler?.call(attachmentId) ??
        session(status: 'NEEDS_INFO', message: 'Photo removed.');
  }

  @override
  String attachmentUrl(String previewPath, {String? streamToken}) =>
      previewPath;

  @override
  Future<GrievanceStatus> getGrievance(String grievanceId) async {
    return statusHandler?.call(grievanceId) ??
        GrievanceStatus.fromJson({
          'grievance_id': normalizeGrievanceId(grievanceId),
          'status': 'IN_REVIEW',
          'category_label': 'Water Supply — Pipeline leakage',
          'responsible_department_id': 'D002',
        });
  }

  @override
  Future<void> sendFeedback({
    required String grievanceId,
    required String decision,
    required String receiptToken,
    String? note,
  }) async {}

  @override
  Future<Map<String, String>> getDepartments() async =>
      {'D002': 'Water Supply'};

  @override
  Future<SpeechTranscript> transcribe(Uint8List audio,
      {String contentType = 'audio/wav', String? languageHint}) async {
    return const SpeechTranscript(transcript: 'typed from stt', language: 'mr');
  }

  @override
  Future<Uint8List> synthesize(String text, String language) async {
    synthesized.add('$language|$text');
    if (speechGap > Duration.zero) await Future<void>.delayed(speechGap);
    if (speechFails) throw ApiException('Speech playback failed (502).');
    return Uint8List.fromList(utf8.encode(text));
  }

  /// Every Deepgram request, as `language|text`.
  final List<String> synthesized = [];
  bool speechFails = false;
  Duration speechGap = Duration.zero;

  @override
  Uri liveSpeechUri({String? languageHint}) =>
      Uri.parse('wss://example.test/api/speech/stt/live');
}

DraftSessionResponse session({
  required String status,
  required String message,
  String draftId = 'draft-1',
  String? streamToken = 'tok-1',
  Map<String, dynamic>? card,
  bool needsLocationTriage = false,
  bool isCompound = false,
  String? intent,
  String? privacyMode,
  List<Map<String, dynamic>> uiActions = const [],
  List<Map<String, dynamic>> attachments = const [],
  List<String> missingRequiredFields = const [],
  String? googleAddressSuggestion,
  String detectedLanguage = 'en',
}) {
  return DraftSessionResponse.fromJson({
    'draft_id': draftId,
    'status': status,
    'loop_round': 1,
    'stream_token': streamToken,
    'citizen_message': message,
    'questions': [message],
    'missing_required_fields': missingRequiredFields,
    if (googleAddressSuggestion != null)
      'google_address_suggestion': googleAddressSuggestion,
    'needs_location_triage': needsLocationTriage,
    'is_compound': isCompound,
    'intent': intent ?? 'NEW_GRIEVANCE',
    'privacy_mode': privacyMode,
    'detected_language': detectedLanguage,
    'ui_actions': uiActions,
    'attachments': attachments,
    'draft_card': card ??
        {
          'category_id': 'C003',
          'category_label': 'Water Supply — Pipeline leakage',
          'responsible_department_id': 'D002',
          'broad_location_taluka': 'Nanded',
          'broad_location_locality': 'Shivaji Chowk',
          'urgency': 'HIGH',
          'privacy_mode': privacyMode ?? 'ANONYMOUS',
        },
  });
}

class FakeLocationCapture implements LocationCapture {
  FakeLocationCapture({this.result, this.error});

  LocationCaptureResult? result;
  LocationCaptureException? error;

  @override
  Future<void> openSettings() async {}

  @override
  Future<void> openLocationSettings() async {}

  @override
  Future<LocationCaptureResult> capture({bool highAccuracy = false}) async {
    if (error != null) throw error!;
    return result ??
        const LocationCaptureResult(
          latitude: 19.1538,
          longitude: 77.3210,
          accuracyMeters: 12,
        );
  }
}

class FakeImageCapture implements ImageCapture {
  FakeImageCapture({this.galleryPhotos = const [], this.cameraPhoto});

  List<PickedPhoto> galleryPhotos;
  PickedPhoto? cameraPhoto;

  @override
  Future<List<PickedPhoto>> pickGallery({required int maxCount}) async {
    return galleryPhotos.take(maxCount).toList();
  }

  @override
  Future<PickedPhoto?> pickCamera() async => cameraPhoto;
}

class FakeSpeech implements SpeechCapture {
  FakeSpeech(
      {this.transcript = 'Shivaji Chowk जवळ पाण्याची पाइपलाइन फुटली आहे'});

  final String transcript;
  bool listening = false;
  Completer<void>? opening;
  int startCalls = 0;
  int stopCalls = 0;
  void Function(String partial, String? language)? _onPartial;

  @override
  bool get isListening => listening;

  @override
  Future<bool> ensureReady() async => true;

  @override
  Future<void> start({
    required void Function(String partial, String? language) onPartial,
    required void Function(double level) onLevel,
    String? languageHint,
  }) async {
    startCalls++;
    await opening?.future;
    listening = true;
    _onPartial = onPartial;
    onPartial(transcript, 'mr');
    onLevel(0.4);
  }

  @override
  Future<SpeechCaptureResult> stop() async {
    stopCalls++;
    listening = false;
    return SpeechCaptureResult(transcript: transcript, language: 'mr');
  }

  @override
  Future<void> cancel() async {
    listening = false;
  }

  @override
  Future<void> dispose() async {}

  void emitPartial(String text) => _onPartial?.call(text, 'mr');
}

class FakeTts implements TtsPlayer {
  int speakCalls = 0;
  int clipCalls = 0;
  int phoneCalls = 0;
  bool phoneFails = false;
  String? lastText;
  String? lastLanguage;
  final List<String> spoken = [];
  final List<String> prepared = [];
  Duration delay = Duration.zero;

  @override
  Future<void> prepare(String language) async {
    prepared.add(language);
  }

  @override
  Future<void> speak(Uint8List mpegBytes) async {
    speakCalls++;
    clipCalls++;
    // The fake API returns the sentence itself as the clip bytes.
    lastText = utf8.decode(mpegBytes);
    spoken.add(lastText!);
    if (delay > Duration.zero) await Future<void>.delayed(delay);
  }

  @override
  Future<void> speakText(String text, String language) async {
    if (phoneFails) throw StateError('No woman voice');
    speakCalls++;
    phoneCalls++;
    lastText = text;
    lastLanguage = language;
    spoken.add(text);
    if (delay > Duration.zero) await Future<void>.delayed(delay);
  }

  @override
  Future<void> stop() async {}

  @override
  Future<void> dispose() async {}
}

ReceiptStore memoryStore() => MemoryReceiptStore();
