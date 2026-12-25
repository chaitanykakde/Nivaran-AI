import 'dart:typed_data';

import 'package:nivaran_mobile/api/api_client.dart';
import 'package:nivaran_mobile/api/models.dart';
import 'package:nivaran_mobile/speech/speech_capture.dart';
import 'package:nivaran_mobile/state/receipt_store.dart';

class FakeApi implements NivaranApi {
  FakeApi({this.startHandler, this.replyHandler, this.confirmHandler, this.statusHandler});

  int startCalls = 0;
  int replyCalls = 0;
  int confirmCalls = 0;
  String? lastText;
  DraftSessionResponse Function(String text)? startHandler;
  DraftSessionResponse Function(String text)? replyHandler;
  ConfirmCommitResponse Function()? confirmHandler;
  GrievanceStatus Function(String id)? statusHandler;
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
  Future<Map<String, String>> getDepartments() async => {'D002': 'Water Supply'};

  @override
  Future<SpeechTranscript> transcribe(Uint8List audio, {String contentType = 'audio/wav'}) async {
    return const SpeechTranscript(transcript: 'typed from stt', language: 'mr');
  }

  @override
  Future<Uint8List> synthesize(String text, String language) async => Uint8List(0);

  @override
  Uri liveSpeechUri() => Uri.parse('wss://example.test/api/speech/stt/live');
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
}) {
  return DraftSessionResponse.fromJson({
    'draft_id': draftId,
    'status': status,
    'loop_round': 1,
    'stream_token': streamToken,
    'citizen_message': message,
    'questions': [message],
    'missing_required_fields': [],
    'needs_location_triage': needsLocationTriage,
    'is_compound': isCompound,
    'intent': intent ?? 'NEW_GRIEVANCE',
    'privacy_mode': privacyMode,
    'detected_language': 'mr',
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

class FakeSpeech implements SpeechCapture {
  FakeSpeech({this.transcript = 'Shivaji Chowk जवळ पाण्याची पाइपलाइन फुटली आहे'});

  final String transcript;
  bool listening = false;
  int startCalls = 0;
  int stopCalls = 0;
  void Function(String partial, String language)? _onPartial;

  @override
  bool get isListening => listening;

  @override
  Future<bool> ensureReady() async => true;

  @override
  Future<void> start({
    required void Function(String partial, String language) onPartial,
    required void Function(double level) onLevel,
    void Function()? onUtteranceEnd,
  }) async {
    startCalls++;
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
  @override
  Future<void> speak(Uint8List mpegBytes) async {}

  @override
  Future<void> stop() async {}

  @override
  Future<void> dispose() async {}
}

ReceiptStore memoryStore() => MemoryReceiptStore();
