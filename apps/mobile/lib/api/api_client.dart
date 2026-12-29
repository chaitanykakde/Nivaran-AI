/// HTTP client for live intake, speech, and public grievance APIs.
///
/// Audio is posted only to `/api/speech/stt` (or streamed to `/stt/live`) and is
/// never stored by this app. Intake still sends transcript text only.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../config.dart';
import '../state/citizen_session_store.dart';
import 'models.dart';

class ApiException implements Exception {
  ApiException(this.message, {this.statusCode, this.body});

  final String message;
  final int? statusCode;
  final Object? body;

  bool get isRateLimited => statusCode == 429;
  bool get isConflict => statusCode == 409;

  @override
  String toString() => 'ApiException($statusCode): $message';
}

abstract class NivaranApi {
  String get baseUrl;
  String newMessageId();
  Future<DraftSessionResponse> startSession({
    required String text,
    required String languageCode,
    bool privacyRequested = false,
  });
  Future<DraftSessionResponse> reply({
    required String draftId,
    required String streamToken,
    required String text,
  });
  Future<DraftSessionResponse> streamChat({
    required String text,
    required String languageCode,
    bool privacyRequested = false,
    String? draftId,
    String? streamToken,
    void Function(String text)? onDelta,
    void Function(String stage)? onProgress,
  });
  Future<ConfirmCommitResponse> confirm({
    required String draftId,
    required String streamToken,
  });
  Future<DraftSessionResponse> shareLocation({
    required String draftId,
    required String streamToken,
    required double latitude,
    required double longitude,
    double? accuracyMeters,
  });
  Future<DraftSessionResponse> editDraft({
    required String draftId,
    required String streamToken,
    required Map<String, dynamic> changes,
  });
  Future<DraftSessionResponse> requestLocationReview({
    required String draftId,
    required String streamToken,
  });
  Future<List<String>> getTalukas();
  Future<DraftSessionResponse> uploadAttachment({
    required String draftId,
    required String streamToken,
    required Uint8List bytes,
    required String filename,
    required String mimeType,
  });
  Future<DraftSessionResponse> skipAttachments({
    required String draftId,
    required String streamToken,
  });
  Future<DraftSessionResponse> finishAttachments({
    required String draftId,
    required String streamToken,
  });
  Future<DraftSessionResponse> deleteAttachment({
    required String draftId,
    required String streamToken,
    required String attachmentId,
  });
  String attachmentUrl(String previewPath, {String? streamToken});
  Future<GrievanceStatus> getGrievance(String grievanceId);
  Future<void> sendFeedback({
    required String grievanceId,
    required String decision,
    required String receiptToken,
    String? note,
  });
  Future<Map<String, String>> getDepartments();
  Future<SpeechTranscript> transcribe(Uint8List audio,
      {String contentType = 'audio/wav', String? languageHint});
  Future<Uint8List> synthesize(String text, String language);
  Uri liveSpeechUri({String? languageHint});
  void close();
}

class ApiClient implements NivaranApi {
  ApiClient({http.Client? httpClient, String? baseUrl})
      : _http = httpClient ?? http.Client(),
        _baseUrl =
            (baseUrl ?? AppConfig.apiBaseUrl).replaceAll(RegExp(r'/+$'), '');

  final http.Client _http;
  final String _baseUrl;
  String? citizenToken;
  bool anonymousReport = false;

  Map<String, String> get citizenHeaders => {
        if (citizenToken case final token?) 'Authorization': 'Bearer $token',
      };

  Future<CitizenSession> signIn(String email, String password,
      {required bool create}) async {
    final credentials = {'email': email, 'password': password};
    if (create) await _postJson('/api/citizen/signup', credentials);
    final response = await _postJson('/api/citizen/login', credentials);
    citizenToken = response['token'] as String;
    anonymousReport = false;
    return CitizenSession(
      token: citizenToken!,
      email: response['email'] as String,
      expiresAt: DateTime.tryParse(response['expires_at']?.toString() ?? ''),
    );
  }

  /// Confirms a saved login token and returns the account email.
  Future<String> currentEmail() async {
    final response = await _getJson('/api/citizen/me', authenticated: true);
    return response['email'] as String;
  }

  Future<void> verifyEmail(String token) async {
    await _postJson('/api/citizen/verify-email/confirm', {'token': token});
  }

  Future<void> requestVerification() async {
    await _postJson('/api/citizen/verify-email/request', {},
        authenticated: true);
  }

  Future<List<Map<String, dynamic>>> myCases() async {
    final response =
        await _getJson('/api/citizen/grievances', authenticated: true);
    return (response['grievances'] as List).cast<Map<String, dynamic>>();
  }

  Future<void> claimCase(String grievanceId, String receiptToken) async {
    await _postJson(
        '/api/citizen/grievances/${normalizeGrievanceId(grievanceId)}/claim',
        {'receipt_token': receiptToken},
        authenticated: true);
  }

  final Uuid _uuid = const Uuid();

  @override
  String get baseUrl => _baseUrl;

  @override
  String newMessageId() => _uuid.v4();

  @override
  void close() => _http.close();

  @override
  Future<DraftSessionResponse> startSession({
    required String text,
    required String languageCode,
    bool privacyRequested = false,
  }) async {
    final json = await _postJson(
        '/api/intake/session/start',
        {
          'channel': AppConfig.channel,
          'message_id': newMessageId(),
          'text': text,
          'transcript_source': AppConfig.transcriptSource,
          'language_code': languageCode,
          'privacy_requested': privacyRequested,
        },
        authenticated: !anonymousReport);
    return DraftSessionResponse.fromJson(json);
  }

  @override
  Future<DraftSessionResponse> reply({
    required String draftId,
    required String streamToken,
    required String text,
  }) async {
    final json = await _postJson(
      '/api/intake/session/$draftId/reply',
      {'message_id': newMessageId(), 'text': text},
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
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
    final messageId = newMessageId();
    final body = draftId == null
        ? <String, dynamic>{
            'channel': AppConfig.channel,
            'message_id': messageId,
            'text': text,
            'transcript_source': AppConfig.transcriptSource,
            'language_code': languageCode,
            'privacy_requested': privacyRequested,
          }
        : <String, dynamic>{
            'draft_id': draftId,
            'message_id': messageId,
            'text': text,
          };
    try {
      final request = http.Request(
        'POST',
        _uri(
          '/api/intake/chat/stream',
          streamToken == null ? null : {'stream_token': streamToken},
        ),
      );
      request.headers.addAll({
        'Content-Type': 'application/json',
        'Accept': 'text/event-stream',
        if (draftId == null && !anonymousReport) ...citizenHeaders,
      });
      request.body = jsonEncode(body);
      final streamed =
          await _http.send(request).timeout(AppConfig.requestTimeout);
      final contentType = streamed.headers['content-type'] ?? '';
      if (streamed.statusCode < 200 ||
          streamed.statusCode >= 300 ||
          !contentType.contains('text/event-stream')) {
        throw ApiException('Intake streaming is unavailable');
      }
      var buffer = '';
      await for (final piece in streamed.stream
          .transform(utf8.decoder)
          .timeout(AppConfig.requestTimeout)) {
        buffer += piece;
        var boundary = RegExp(r'\r?\n\r?\n').firstMatch(buffer);
        while (boundary != null) {
          final frame = buffer.substring(0, boundary.start);
          buffer = buffer.substring(boundary.end);
          final event = _sseEvent(frame);
          if (event != null) {
            final name = event.$1;
            final data = event.$2;
            if (name == 'error') {
              throw ApiException(
                data['detail']?.toString() ??
                    'The intake stream could not finish',
                statusCode: data['status_code'] is int
                    ? data['status_code'] as int
                    : null,
              );
            }
            if (name == 'progress') {
              final stage = data['stage']?.toString();
              if (stage != null && stage.isNotEmpty) onProgress?.call(stage);
            }
            if (name == 'delta') {
              final chunk = data['text']?.toString() ?? '';
              if (chunk.isNotEmpty) onDelta?.call(chunk);
            }
            if (name == 'done') {
              return DraftSessionResponse.fromJson(data);
            }
          }
          boundary = RegExp(r'\r?\n\r?\n').firstMatch(buffer);
        }
      }
      throw ApiException('The intake stream ended early');
    } on ApiException catch (error) {
      // A rejected turn is final. A broken stream falls back to the finished reply.
      if (error.statusCode != null) rethrow;
    } catch (_) {
      // The website falls back to the finished reply when the stream drops.
    }
    final json = await _postJson(
      '/api/intake/chat',
      body,
      query: streamToken == null ? null : {'stream_token': streamToken},
      authenticated: draftId == null && !anonymousReport,
    );
    return DraftSessionResponse.fromJson(json);
  }

  (String, Map<String, dynamic>)? _sseEvent(String frame) {
    String? name;
    final data = <String>[];
    for (final line in frame.split(RegExp(r'\r?\n'))) {
      if (line.startsWith('event:')) name = line.substring(6).trim();
      if (line.startsWith('data:')) data.add(line.substring(5).trimLeft());
    }
    if (name == null || data.isEmpty) return null;
    final decoded = jsonDecode(data.join('\n'));
    if (decoded is! Map<String, dynamic>) return null;
    return (name, decoded);
  }

  @override
  Future<ConfirmCommitResponse> confirm({
    required String draftId,
    required String streamToken,
  }) async {
    final json = await _postJson(
      '/api/intake/session/$draftId/confirm',
      const <String, dynamic>{},
      query: {'stream_token': streamToken},
    );
    return ConfirmCommitResponse.fromJson(json);
  }

  @override
  Future<DraftSessionResponse> shareLocation({
    required String draftId,
    required String streamToken,
    required double latitude,
    required double longitude,
    double? accuracyMeters,
  }) async {
    final json = await _postJson(
      '/api/intake/session/$draftId/location',
      {
        'latitude': latitude,
        'longitude': longitude,
        if (accuracyMeters != null) 'accuracy_meters': accuracyMeters,
      },
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
  }

  @override
  Future<DraftSessionResponse> editDraft({
    required String draftId,
    required String streamToken,
    required Map<String, dynamic> changes,
  }) async {
    final json = await _patchJson(
      '/api/intake/session/$draftId/edit',
      changes,
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
  }

  @override
  Future<DraftSessionResponse> requestLocationReview({
    required String draftId,
    required String streamToken,
  }) async {
    final json = await _postJson(
      '/api/intake/session/$draftId/location-review',
      const <String, dynamic>{},
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
  }

  @override
  Future<List<String>> getTalukas() async {
    final json = await _getJson('/api/reference/talukas');
    final raw = json['talukas'];
    final names = <String>[];
    if (raw is List) {
      for (final item in raw) {
        if (item is String && item.trim().isNotEmpty) {
          names.add(item.trim());
        } else if (item is Map && item['taluka_name'] is String) {
          final name = (item['taluka_name'] as String).trim();
          if (name.isNotEmpty) names.add(name);
        }
      }
    }
    return names;
  }

  @override
  Future<DraftSessionResponse> uploadAttachment({
    required String draftId,
    required String streamToken,
    required Uint8List bytes,
    required String filename,
    required String mimeType,
  }) async {
    try {
      final request = http.MultipartRequest(
        'POST',
        _uri('/api/intake/session/$draftId/attachments',
            {'stream_token': streamToken}),
      );
      request.files.add(
        http.MultipartFile.fromBytes('file', bytes, filename: filename),
      );
      final streamed = await request.send().timeout(AppConfig.requestTimeout);
      final response = await http.Response.fromStream(streamed);
      return DraftSessionResponse.fromJson(_decode(response));
    } on TimeoutException {
      throw ApiException(
          'The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not upload that photo. Please try again.');
    }
  }

  @override
  Future<DraftSessionResponse> skipAttachments({
    required String draftId,
    required String streamToken,
  }) async {
    final json = await _postJson(
      '/api/intake/session/$draftId/attachments/skip',
      const <String, dynamic>{},
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
  }

  @override
  Future<DraftSessionResponse> finishAttachments({
    required String draftId,
    required String streamToken,
  }) async {
    final json = await _postJson(
      '/api/intake/session/$draftId/attachments/done',
      const <String, dynamic>{},
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
  }

  @override
  Future<DraftSessionResponse> deleteAttachment({
    required String draftId,
    required String streamToken,
    required String attachmentId,
  }) async {
    try {
      final response = await _http.delete(
        _uri(
          '/api/intake/session/$draftId/attachments/$attachmentId',
          {'stream_token': streamToken},
        ),
        headers: const {'Accept': 'application/json'},
      ).timeout(AppConfig.requestTimeout);
      return DraftSessionResponse.fromJson(_decode(response));
    } on TimeoutException {
      throw ApiException(
          'The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not remove that photo. Please try again.');
    }
  }

  @override
  String attachmentUrl(String previewPath, {String? streamToken}) {
    final path = previewPath.startsWith('http') ? previewPath : previewPath;
    if (previewPath.startsWith('http')) return previewPath;
    final uri =
        _uri(path, streamToken == null ? null : {'stream_token': streamToken});
    return uri.toString();
  }

  @override
  Future<GrievanceStatus> getGrievance(String grievanceId) async {
    final json =
        await _getJson('/api/grievances/${normalizeGrievanceId(grievanceId)}');
    return GrievanceStatus.fromJson(json);
  }

  @override
  Future<void> sendFeedback({
    required String grievanceId,
    required String decision,
    required String receiptToken,
    String? note,
  }) async {
    await _postJson(
        '/api/grievances/${normalizeGrievanceId(grievanceId)}/feedback',
        {
          'decision': decision,
          if (receiptToken.isNotEmpty) 'receipt_token': receiptToken,
          if (note != null && note.isNotEmpty) 'note': note,
        },
        authenticated: true);
  }

  @override
  Future<Map<String, String>> getDepartments() async {
    final json = await _getJson('/api/reference/departments');
    final raw = json['departments'];
    final out = <String, String>{};
    if (raw is List) {
      for (final item in raw) {
        if (item is Map<String, dynamic>) {
          final id = item['department_id']?.toString();
          final name = item['department_name']?.toString();
          if (id != null && name != null) out[id] = name;
        }
      }
    }
    return out;
  }

  @override
  Future<SpeechTranscript> transcribe(
    Uint8List audio, {
    String contentType = 'audio/wav',
    String? languageHint,
  }) async {
    try {
      final response = await _http
          .post(
            _uri('/api/speech/stt',
                {if (languageHint != null) 'language_hint': languageHint}),
            headers: {
              'Accept': 'application/json',
              'Content-Type': contentType,
            },
            body: audio,
          )
          .timeout(AppConfig.speechTimeout);
      final json = _decode(response);
      return SpeechTranscript.fromJson(json);
    } on TimeoutException {
      throw ApiException('Speech transcription timed out.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not reach the speech service.');
    }
  }

  @override
  Future<Uint8List> synthesize(String text, String language) async {
    try {
      final response = await _http
          .post(
            _uri('/api/speech/tts'),
            headers: const {
              'Accept': 'audio/mpeg',
              'Content-Type': 'application/json',
            },
            body: jsonEncode({'text': text, 'language': language}),
          )
          .timeout(AppConfig.speechTimeout);
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw ApiException(
          'Speech playback failed (${response.statusCode}).',
          statusCode: response.statusCode,
        );
      }
      return response.bodyBytes;
    } on TimeoutException {
      throw ApiException('Speech playback timed out.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not reach the speech service.');
    }
  }

  @override
  Uri liveSpeechUri({String? languageHint}) {
    final base = Uri.parse(_baseUrl);
    final scheme = base.scheme == 'https' ? 'wss' : 'ws';
    return base.replace(
      scheme: scheme,
      path: '${base.path}/api/speech/stt/live',
      queryParameters: {
        ...base.queryParameters,
        if (languageHint != null) 'language_hint': languageHint
      },
    );
  }

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = Uri.parse(_baseUrl);
    return base.replace(
      path: '${base.path}$path',
      queryParameters: {...base.queryParameters, if (query != null) ...query},
    );
  }

  Future<Map<String, dynamic>> _postJson(
    String path,
    Map<String, dynamic> body, {
    Map<String, String>? query,
    bool authenticated = false,
  }) async {
    try {
      final response = await _http
          .post(
            _uri(path, query),
            headers: {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
              if (authenticated) ...citizenHeaders,
            },
            body: jsonEncode(body),
          )
          .timeout(AppConfig.requestTimeout);
      return _decode(response);
    } on TimeoutException {
      throw ApiException(
          'The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not reach the server. Please try again.');
    }
  }

  Future<Map<String, dynamic>> _patchJson(
    String path,
    Map<String, dynamic> body, {
    Map<String, String>? query,
  }) async {
    try {
      final response = await _http
          .patch(
            _uri(path, query),
            headers: const {
              'Content-Type': 'application/json',
              'Accept': 'application/json',
            },
            body: jsonEncode(body),
          )
          .timeout(AppConfig.requestTimeout);
      return _decode(response);
    } on TimeoutException {
      throw ApiException(
          'The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not reach the server. Please try again.');
    }
  }

  Future<Map<String, dynamic>> _getJson(String path,
      {bool authenticated = false}) async {
    try {
      final response = await _http.get(_uri(path), headers: {
        'Accept': 'application/json',
        if (authenticated) ...citizenHeaders,
      }).timeout(AppConfig.requestTimeout);
      return _decode(response);
    } on TimeoutException {
      throw ApiException(
          'The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (_) {
      throw ApiException('Could not reach the server. Please try again.');
    }
  }

  Map<String, dynamic> _decode(http.Response response) {
    final status = response.statusCode;
    if (status == 429) {
      throw ApiException(
        _errorMessage(response.body) ??
            'Too many requests. Please wait a moment and try again.',
        statusCode: 429,
        body: response.body,
      );
    }
    if (status < 200 || status >= 300) {
      throw ApiException(
        _errorMessage(response.body) ?? 'Request failed ($status).',
        statusCode: status,
        body: response.body,
      );
    }
    if (response.body.isEmpty) return <String, dynamic>{};
    final decoded = jsonDecode(response.body);
    if (decoded is Map<String, dynamic>) return decoded;
    return <String, dynamic>{'data': decoded};
  }

  String? _errorMessage(String body) {
    if (body.isEmpty) return null;
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map<String, dynamic>) {
        final detail = decoded['detail'];
        if (detail is String) return detail;
        if (detail is List && detail.isNotEmpty) {
          final first = detail.first;
          if (first is Map && first['msg'] is String) {
            return first['msg'] as String;
          }
        }
      }
    } catch (_) {}
    return null;
  }
}
