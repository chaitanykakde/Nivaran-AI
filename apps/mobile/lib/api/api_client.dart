/// HTTP client for the Nivaran AI intake / grievance API.
///
/// Privacy note: this client only ever transmits recognized transcript text and
/// structured metadata. Raw microphone audio is never recorded, persisted, or
/// uploaded by the app.
library;

import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../config.dart';
import 'models.dart';

/// Raised for any non-2xx API response (or transport failure). [isRateLimited]
/// is true for HTTP 429 so the UI can show a friendly "please wait" message.
class ApiException implements Exception {
  ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  bool get isRateLimited => statusCode == 429;

  @override
  String toString() => 'ApiException($statusCode): $message';
}

class ApiClient {
  ApiClient({http.Client? httpClient, String? baseUrl})
      : _http = httpClient ?? http.Client(),
        _baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  final http.Client _http;
  final String _baseUrl;
  final Uuid _uuid = const Uuid();

  String newMessageId() => _uuid.v4();

  void close() => _http.close();

  // --- Intake session -----------------------------------------------------

  /// `POST /api/intake/session/start`
  Future<DraftSessionResponse> startSession({
    required String text,
    required String languageCode,
    bool privacyRequested = false,
  }) async {
    final body = <String, dynamic>{
      'channel': AppConfig.channel,
      'message_id': newMessageId(),
      'text': text,
      'transcript_source': AppConfig.transcriptSource,
      'language_code': languageCode,
      'privacy_requested': privacyRequested,
    };
    final json = await _postJson('/api/intake/session/start', body);
    return DraftSessionResponse.fromJson(json);
  }

  /// `POST /api/intake/session/{draft_id}/reply?stream_token=...`
  Future<DraftSessionResponse> reply({
    required String draftId,
    required String streamToken,
    required String text,
  }) async {
    final body = <String, dynamic>{
      'message_id': newMessageId(),
      'text': text,
    };
    final json = await _postJson(
      '/api/intake/session/$draftId/reply',
      body,
      query: {'stream_token': streamToken},
    );
    return DraftSessionResponse.fromJson(json);
  }

  /// `POST /api/intake/session/{draft_id}/confirm?stream_token=...`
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

  // --- Grievance lookup + feedback ---------------------------------------

  /// `GET /api/grievances/{grievance_id}`
  Future<GrievanceStatus> getGrievance(String grievanceId) async {
    final json = await _getJson('/api/grievances/$grievanceId');
    return GrievanceStatus.fromJson(json);
  }

  /// `POST /api/grievances/{grievance_id}/feedback?is_authenticated=false`
  Future<void> sendFeedback({
    required String grievanceId,
    required String decision, // "CONFIRM" | "DISPUTE"
    required String receiptToken,
    String? note,
  }) async {
    final body = <String, dynamic>{
      'decision': decision,
      'receipt_token': receiptToken,
      if (note != null && note.isNotEmpty) 'note': note,
    };
    await _postJson(
      '/api/grievances/$grievanceId/feedback',
      body,
      query: {'is_authenticated': 'false'},
    );
  }

  // --- Reference data -----------------------------------------------------

  /// `GET /api/reference/talukas`
  Future<List<String>> getTalukas() async {
    final json = await _getJson('/api/reference/talukas');
    final raw = json['talukas'];
    if (raw is List) {
      return raw.map((e) => e.toString()).toList();
    }
    return const [];
  }

  /// `GET /api/reference/categories`
  Future<List<CategoryRef>> getCategories() async {
    final json = await _getJson('/api/reference/categories');
    final raw = json['categories'];
    if (raw is List) {
      return raw
          .whereType<Map<String, dynamic>>()
          .map(CategoryRef.fromJson)
          .toList();
    }
    return const [];
  }

  // --- Low-level helpers --------------------------------------------------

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
  }) async {
    try {
      final response = await _http
          .post(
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
      throw ApiException('The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (e) {
      throw ApiException('Could not reach the server. Please try again.');
    }
  }

  Future<Map<String, dynamic>> _getJson(String path,
      [Map<String, String>? query]) async {
    try {
      final response = await _http
          .get(_uri(path, query), headers: const {'Accept': 'application/json'})
          .timeout(AppConfig.requestTimeout);
      return _decode(response);
    } on TimeoutException {
      throw ApiException('The request timed out. Please check your connection.');
    } on ApiException {
      rethrow;
    } catch (e) {
      throw ApiException('Could not reach the server. Please try again.');
    }
  }

  Map<String, dynamic> _decode(http.Response response) {
    final status = response.statusCode;
    if (status == 429) {
      throw ApiException(
        'Too many requests. Please wait a moment and try again.',
        statusCode: 429,
      );
    }
    if (status < 200 || status >= 300) {
      throw ApiException(
        _errorMessage(response.body) ?? 'Request failed ($status).',
        statusCode: status,
      );
    }
    if (response.body.isEmpty) return <String, dynamic>{};
    final decoded = jsonDecode(response.body);
    if (decoded is Map<String, dynamic>) return decoded;
    return <String, dynamic>{'data': decoded};
  }

  /// Best-effort extraction of a human-readable message from a FastAPI error.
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
        if (decoded['message'] is String) return decoded['message'] as String;
      }
    } catch (_) {
      // Non-JSON body; fall through.
    }
    return null;
  }
}
